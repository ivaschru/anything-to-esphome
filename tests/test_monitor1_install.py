"""Software fixtures for the complete CGS1 update and its guarded recovery."""
import asyncio
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import AsyncMock, patch

HA = importlib.util.find_spec("homeassistant")
if HA:
    from aioesphomeapi import BinarySensorInfo, BinarySensorState
    from custom_components.qingping_esphome import monitor1_install as m

MAC, NODE, PROJECT = "021122334455", "fixture", "ivaschru.qingping_monitor1_scd40"
KEY = base64.b64encode(bytes(range(32))).decode()
OLD_BOOT, NEW_BOOT = "1" * 8 + "-1111-1111-1111-" + "1" * 12, "2" * 8 + "-2222-2222-2222-" + "2" * 12
JOB, NEXT_JOB = "a" * 16, "b" * 16
STOCK_BOOT = "33333333-3333-3333-3333-333333333333"


def arm(marker):
    body = bytearray(53)
    body[:7] = b"\x7fELF\x01\x01\x01"
    body[16:24] = b"\x02\0\x28\0\x01\0\0\0"
    body[36:40] = (0x05000400).to_bytes(4, "little")
    body[40] = 52
    body[-1] = marker
    return bytes(body)


def bundle(version, offset):
    bodies = {kind: arm(offset + index) for index, kind in enumerate(m.FILES)}
    pins = {kind: {"size": len(value), "sha256": hashlib.sha256(value).hexdigest()}
            for kind, value in bodies.items()}
    return m.Bundle(version, pins, bodies, {"size": 3, "sha256": "e" * 64})


class Peer:
    def __init__(self):
        self.old, self.new = bundle("1", 1), bundle("2", 4)
        self.current, self.boot, self.mode = self.old, OLD_BOOT, "native"
        self.rows, self.receipt = {}, None
        self.gen, self.now = 0, 0
        self.enabled = True
        self.calls = []
        self.saved = {"1"}
        self.lost_ota, self.lost_save, self.fail_new = False, False, False
        self.foreign = False
        self.pm_ready = True
        self.capture_error = ""
        self.reset_error = False
        self.pending_inspects = 0
        self.display_refusals = 0
        self.display_reads = 0
        self.reset_done = False
        self.lost_reset = False
        self.display_before_save = 0
        self.update_inspection = False
        self.reboot_disconnects = []

    def factory(self, host, port, **kw):
        assert (host, port, kw["noise_psk"]) == ("192.168.1.20", 6053, KEY)
        stock = m.SERVICES - {m.NATIVE, m.RETURN}
        if not self.update_inspection:
            stock.discard(m.INSPECT_UPDATE)
        # Only the connection that sent the reboot can lose its final
        # disconnect reply. A new read connection should close normally.
        async def disconnect(*, force=False):
            if self.calls and self.calls[-1][0] == m.REBOOT:
                self.reboot_disconnects.append(force)
                if not force:
                    raise TimeoutError("reboot already closed the socket")

        return Obj(connect=AsyncMock(), disconnect=disconnect, device_info=AsyncMock(return_value=Obj(
            name=NODE, mac_address="00:00:00:00:00:00" if self.foreign else MAC,
            project_name=PROJECT, project_version=self.current.version)),
            subscribe_states=self.subscribe,
            list_entities_services=AsyncMock(return_value=([BinarySensorInfo(key=5, object_id="pm_control_available")],
                [Obj(name=name) for name in
                ([m.NATIVE, m.RETURN] if self.mode == "native" else stock)])),
            execute_service=self.execute)

    def subscribe(self, callback):
        # The switch and stale/missing sensor values must not authorize a
        # reset, even when both carry True. Only a fresh helper state does.
        callback(BinarySensorState(key=4, state=True))
        callback(BinarySensorState(key=5, state=True, missing_state=True))
        callback(BinarySensorState(key=5, state=False))
        if self.pm_ready:
            def publish():
                self.calls.append(("pm_ready", self.current.version))
                callback(BinarySensorState(key=5, state=True))
            asyncio.get_running_loop().call_soon(publish)

    def status(self):
        fresh = self.mode == "bridge" and not self.reset_done
        return {**({"last_session_reset_job": JOB} if self.reset_done else {}),
                "ok": bool(not fresh or self.rows), "phase": 7 if self.mode == "returned" else 0,
                "core_boot_job": "" if fresh else JOB, "board_capture_error": self.capture_error,
                "core_boot_state": 0 if fresh else 3, "core_reboot_requested": False,
                "core_boot_enabled": self.enabled, "native_acquired": self.mode == "returned",
                "core_return_mode_saved": self.mode == "returned",
                "core_release_autostart_supported": True, "hardware_trial_active": False,
                "hard_runtime_ms": 0, "job": JOB if self.mode == "returned" else
                next(iter(self.rows.values()))[0] if self.rows else "",
                "artifacts": [{"kind": name, **pin, "offset": self.rows.get(name, ("", 0, False))[1],
                               "verified": self.rows.get(name, ("", 0, False))[2]}
                              for name, pin in self.current.pair.items()],
                **({"staged_release_save": self.receipt} if self.receipt else {})}

    def audit(self):
        def row(pin):
            return {"regular_owned_image": True, "hash_verified": True, "bytes": pin["size"], "sha256": pin["sha256"]}
        return {"ok": True, "read_only": True, "truncated": False, "bridge": row(self.current.bridge),
                "block_bytes": 4096, "blocks_available": 100000, "inodes_free": 1000,
                "releases": [{"release": "-".join(bundle.pair[name]["sha256"] for name in m.KINDS),
                              **{role: row(bundle.pair[role + "-program"]) for role in ("native", "guardian")}}
                             for bundle in (self.old, self.new) if bundle.version in self.saved]}

    async def execute(self, service, data, **kwargs):
        name = service.name
        self.calls.append((name, self.current.version))
        if name == m.NATIVE:
            self.gen += 1
            body = {"boot_id": self.boot, "nonce": JOB if self.boot == OLD_BOOT else NEXT_JOB,
                    "native_sha256": self.current.pair[m.KINDS[0]]["sha256"],
                    "guardian_sha256": self.current.pair[m.KINDS[1]]["sha256"],
                    "guardian_generations": [self.gen, self.gen], "connected_guardians": True,
                    "panel_ready": True, "core_sensors_ready": True, "native_state": 1}
        elif name == m.RETURN:
            self.mode, self.enabled = "returned", False
            raise TimeoutError("fixture return acknowledgment lost")
        elif name == m.RESET:
            assert data["previous_job"] == JOB
            if self.lost_reset:
                raise TimeoutError("unknown response")
            if self.display_refusals:
                self.display_refusals -= 1
                self.capture_error = "display_handoff_refused"
                body = {"ok": False, "previous_job": JOB, "error": "fresh_fixed_stock_required",
                        "hardware_or_network_mutations": False, "programs_and_evidence_preserved": True}
            elif self.reset_error:
                self.capture_error = "stock_pm_unavailable"
                body = {"ok": False, "previous_job": JOB, "error": "fresh_fixed_stock_required"}
            else:
                self.mode = "bridge"
                self.reset_done = True
                body = {"ok": True, "previous_job": JOB, "programs_and_evidence_preserved": True}
        elif name in (m.INSPECT, m.INSPECT_UPDATE):
            body = {"ok": self.mode == "bridge", "read_only": True, "boot_id": self.boot,
                    "bridge_sha256": self.current.bridge["sha256"], "process_signals_exposed": False,
                    "network_mutations_exposed": False}
            if self.update_inspection and name == m.INSPECT:
                body = {"ok": False, "read_only": True, "error": "display_handoff_refused"}
            elif self.display_reads or (self.rows and self.display_before_save):
                if self.rows:
                    self.display_before_save -= 1
                else:
                    self.display_reads -= 1
                body = {"ok": False, "read_only": True, "error": "display_handoff_refused"}
            elif self.pending_inspects and self.current is self.new:
                self.pending_inspects -= 1
                body = {"ok": False, "read_only": True, "error": "stock_pm_unavailable"}
        elif name == m.AUDIT:
            body = self.audit()
        elif name == m.ENABLE:
            self.enabled = True
            body = {"ok": True, "enabled": True}
        elif name == m.REBOOT:
            assert self.enabled and data["expected_boot_id"] == self.boot
            if not self.fail_new or self.current is self.old:
                self.boot, self.mode = NEW_BOOT, "native"
            raise TimeoutError("fixture reboot acknowledgment lost")
        elif name == "full_runtime_begin":
            self.rows[data["kind"]] = (data["job"], 0, False)
            body = self.status()
        elif name == "full_runtime_chunk":
            kind = data["kind"]
            actual = bytes.fromhex(data["hex_data"])
            offset = self.rows[kind][1]
            assert offset == data["offset"] and actual == self.current.bodies[kind][offset:offset+1024]
            self.rows[kind] = (data["job"], offset + len(actual), False)
            body = self.status()
        elif name == "full_runtime_seal":
            job, offset, _ = self.rows[data["kind"]]
            self.rows[data["kind"]] = (job, offset, True)
            body = self.status()
        elif name == m.SAVE_SERVICE:
            assert data["expected_boot"] == self.boot and data["expected_bridge"] == self.current.bridge["sha256"]
            assert all(row[0] == data["job"] and row[2] for row in self.rows.values()) and len(self.rows) == 2
            self.saved.add(self.current.version)
            self.rows.clear()
            self.receipt = {"job": data["job"], "pair_saved": True, "uploads_released": True}
            if self.lost_save:
                raise TimeoutError("fixture save acknowledgment lost")
            body = {"ok": True}
        elif name == m.STATE:
            body = self.status()
        else:
            raise AssertionError(name)
        return Obj(success=True, response_data=json.dumps(body))

    async def ota(self, host, image, pin, key, progress):
        assert self.mode == "bridge" and key == KEY
        self.reset_done = False
        self.current = self.new if pin == self.new.bridge else self.old
        assert image == self.current.bodies["bridge-program"]
        self.calls.append(("ota", self.current.version))
        self.receipt = None
        self.enabled = False
        progress(1.0)
        if self.lost_ota:
            raise m.FirmwareError("ota_transfer_uncertain")

    async def sleep(self, seconds):
        self.now += seconds

    def device(self):
        return m.DeviceUpgrade("192.168.1.20", 6053, MAC, NODE, KEY, PROJECT,
            factory=self.factory, upload=self.ota, clock=lambda: self.now, sleep=self.sleep)


@unittest.skipUnless(HA, "Real HA SDK")
class Monitor1InstallTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_update_from_current_copy_only(self):
        """The actual HA button takes both hardware lines through receipt verification."""
        from homeassistant.components.update import UpdateEntityFeature
        from homeassistant.core import Context
        from custom_components.qingping_esphome import monitor1_template as t
        from custom_components.qingping_esphome.firmware_catalog import Asset, MONITOR1_SHARED
        from custom_components.qingping_esphome.monitor1_update import ConnectedMonitor, Monitor1FirmwareUpdate
        for line, version in MONITOR1_SHARED.items():
            project = "ivaschru.qingping_" + line.replace("-", "_")
            with self.subTest(line=line), tempfile.TemporaryDirectory() as scratch, patch(__name__ + ".PROJECT", project):
                peer, _, installer, _ = self.interrupted()
                peer.mode, peer.enabled, peer.capture_error = "native", True, ""
                peer.old = peer.current = bundle("3", 1)
                peer.saved = {"3"}
                installer.store.async_load.return_value = {}
                installer.hass.async_add_executor_job = asyncio.to_thread
                installer.root = Path(scratch).resolve()
                path = installer.root / MAC.lower()
                (path / "3").mkdir(parents=True)
                for directory in (path, path / "3"):
                    directory.chmod(0o700)
                profile = dict(model="CGS1", stock_version="4.1.8_0287", co2_type=t.PROFILES[line],
                               wlan_mac="00:11:22:33:44:55", api_mac="02:11:22:33:44:55", node_name=NODE,
                               friendly_name="Спальня", api_encryption_key=KEY)
                raw = json.dumps(profile).encode()
                report = dict(complete_build=True, stage="built_not_installed", hardware_contacted=False,
                              installed=False, profile_sha256=hashlib.sha256(raw).hexdigest(), artifacts=peer.old.pins,
                              runtime_release=dict(profile=line, public_version=3),
                              pm_helper=dict(sha256=peer.old.pm["sha256"], bytes=peer.old.pm["size"]))
                for file, body in {path/"profile.json": raw, path/"3/result.json": json.dumps(report).encode(),
                                   **{path/"3"/k: b for k, b in peer.old.bodies.items()}}.items():
                    file.write_bytes(body)
                    file.chmod(0o600)
                # A locally supplied integration test can exercise the exact
                # published images with the same synthetic device and key.
                public = self.shared_images(t, line, version)
                assets = tuple(Asset(role, len(public[role]), hashlib.sha256(public[role]).hexdigest())
                               for role in t.ROLES)
                release = m.Monitor1Release(version, "https://example.org/update", "a"*40, assets)
                monitor = ConnectedMonitor(line, "3")
                entity = Monitor1FirmwareUpdate(Obj(data={line: release}), MAC, monitor, installer)
                entity.hass = Obj(auth=Obj(async_get_user=AsyncMock(return_value=Obj(is_admin=True))))
                entity._context, entity._listening = Context(user_id="a"*32), True
                # The receiving peer must see the finished digests at every
                # stage, including the two native samples on a new boot.
                bodies = t.personalize(public, line, version, profile, peer.old.pm["sha256"])
                pins = {k: dict(size=len(v), sha256=hashlib.sha256(v).hexdigest()) for k, v in bodies.items()}
                peer.new = m.Bundle(str(version), pins, bodies, peer.old.pm)
                with patch.object(m, "encryption_available", return_value=True), \
                        patch.object(entity, "_esphome_entry", return_value=Obj()), \
                        patch.object(entity, "async_write_ha_state"), patch.object(entity, "_schedule_check"), \
                        patch.object(m, "fetch_asset", AsyncMock(side_effect=lambda _, a: public[a.url])) as fetch:
                    # A missing rollback copy must not create an
                    # un-installable badge in the HA updates list.
                    backup = path / "3/result.json"
                    backup.rename(path / "saved")
                    await entity._check_candidate()
                    self.assertFalse(entity.available)
                    (path / "saved").rename(backup)
                    await entity._check_candidate()
                    self.assertTrue(entity.available)
                    self.assertTrue(entity.supported_features & UpdateEntityFeature.INSTALL)
                    self.assertIn("Нажмите «Обновить»", await entity.async_release_notes())
                    fetch.assert_not_awaited()
                    self.assertFalse((path / str(version)).exists())
                    self.assertEqual(peer.calls, [])
                    bad = {**public, t.ROLES[-1]: public[t.ROLES[-1]] + b"x"}
                    with self.assertRaisesRegex(m.FirmwareError, "candidate_mismatch"):
                        m.load_plan(installer.root, MAC, monitor, release, NODE, KEY, bad)
                    self.assertFalse((path / str(version)).exists())
                    installer.store.async_save.assert_not_awaited()
                    await entity.async_install(None, False)
                    self.assertEqual(fetch.await_count, 3)
                    self.assertEqual(entity.installed_version, str(version))
                    self.assertIn("актуальная", entity.release_summary)
                    self.assertEqual(peer.calls.count(("ota", str(version))), 1)
                    self.assertEqual(peer.calls.count((m.NATIVE, str(version))), 2)
                    self.assertEqual(installer.store.async_save.await_args.args[0][MAC]["phase"], "verified")
                    self.assertEqual(m.load_plan(installer.root, MAC, monitor, release, NODE, KEY, public),
                                     (peer.old, peer.new))

    @staticmethod
    def shared_images(t, line, version):
        return {role: arm(1) + t.identity(line, version, role).encode().ljust(72, b"\0") + bytes(t.FIELDS.size)
                for role in t.ROLES}

    async def test_upgrade_consumes_mutations_once_and_checks_two_new_boot_samples(self):
        peer = Peer()
        peer.lost_save = peer.lost_ota = True
        phases = []
        async def consume(value):
            phases.append(value)
        await peer.device().run(peer.old, peer.new, consume, lambda _: None)
        self.assertEqual(phases, ["return_to_stock", "wait_stock_pm", "session_reset_requested", "replace_bridge", "save_pair", "enable_pair", "reboot"])
        self.assertEqual(peer.calls.count(("ota", "2")), 1)
        self.assertEqual(peer.calls.count((m.SAVE_SERVICE, "2")), 1)
        self.assertEqual(peer.calls.count((m.REBOOT, "2")), 1)
        self.assertEqual(peer.calls.count((m.NATIVE, "2")), 2)
        self.assertEqual(peer.saved, {"1", "2"})
        self.assertEqual(peer.reboot_disconnects, [True])
        self.assertIn((m.INSPECT, "1"), peer.calls)

    async def test_verified_inherited_display_uses_update_checks_through_final_save(self):
        peer = Peer()
        peer.update_inspection = True
        await peer.device().run(peer.old, peer.new, AsyncMock(), lambda _: None)
        self.assertIn((m.INSPECT_UPDATE, "1"), peer.calls)
        self.assertNotIn(m.INSPECT, [name for name, _ in peer.calls])
        # The last check runs after both seals, before saving inactive files.
        save = peer.calls.index((m.SAVE_SERVICE, "2"))
        self.assertEqual(peer.calls[save - 1], (m.INSPECT_UPDATE, "2"))
        self.assertEqual(peer.calls.count((m.REBOOT, "2")), 1)
        self.assertEqual(peer.calls.count((m.NATIVE, "2")), 2)

    async def test_update_inspection_refusal_never_downgrades_to_start(self):
        peer = Peer()
        peer.update_inspection = True
        peer.display_reads = m.DISPLAY_CHECKS
        with self.assertRaisesRegex(m.FirmwareError, m.DISPLAY_PENDING):
            await peer.device().run(peer.old, peer.new, AsyncMock(), lambda _: None)
        self.assertEqual(peer.calls.count((m.INSPECT_UPDATE, "1")), m.DISPLAY_CHECKS)
        self.assertNotIn((m.INSPECT, "1"), peer.calls)
        self.assertNotIn(("ota", "2"), peer.calls)

    async def test_waits_for_stock_control_and_polls_only_read_only_target_capture(self):
        peer = Peer()
        peer.pending_inspects = 2
        await peer.device().run(peer.old, peer.new, AsyncMock(), lambda _: None)
        self.assertLess(peer.calls.index(("pm_ready", "1")), peer.calls.index((m.RESET, "1")))
        self.assertEqual(peer.calls.count((m.RESET, "1")), 1)
        self.assertEqual(peer.calls.count(("ota", "2")), 1)
        self.assertEqual(peer.calls.count((m.SAVE_SERVICE, "2")), 1)
        self.assertEqual(peer.pending_inspects, 0)
        self.assertGreaterEqual(peer.now, 6)

    async def test_pm_timeout_stops_before_reset_and_explicit_refusal_is_not_replayed(self):
        for ready in (False, True):
            peer = Peer()
            peer.pm_ready = ready
            peer.reset_error = True
            consume = AsyncMock()
            with patch.object(m, "STOCK_TIMEOUT", 1 if ready else 0.01):
                with self.assertRaisesRegex(m.FirmwareError, "monitor1_update_pm_unavailable"):
                    await peer.device().run(peer.old, peer.new, consume, lambda _: None)
            self.assertEqual(consume.await_args.args, (m.WAIT_PM,))
            self.assertEqual(peer.calls.count((m.RESET, "1")), int(ready))
            self.assertNotIn(("ota", "2"), peer.calls)

    def interrupted(self):
        # Reproduce the old HA ledger format without an original job field.
        peer = Peer()
        peer.mode, peer.enabled, peer.capture_error = "returned", False, "stock_pm_unavailable"
        row = {"phase": "retire_original_session", "old_version": "1", "target_version": "2",
               "old_boot": OLD_BOOT, "old_pair": peer.old.pair, "target_pair": peer.new.pair,
               "old_bridge": peer.old.bridge["sha256"], "target_bridge": peer.new.bridge["sha256"]}
        installer = object.__new__(m.Monitor1Installer)
        installer.lock, installer.root = asyncio.Lock(), None
        installer._prior_releases = {}
        installer.store = Obj(async_load=AsyncMock(return_value={MAC: row}), async_save=AsyncMock())
        installer.hass = Obj(async_add_executor_job=AsyncMock(side_effect=[True, (peer.old, peer.new)]))
        installer.device = lambda *_: peer.device()
        runtime = Obj(services={1: Obj(name=m.STATE), 2: Obj(name=m.INSPECT)}, client=Obj(execute_service=peer.execute))
        return peer, row, installer, Obj(runtime_data=runtime)

    async def test_legacy_pm_refusal_is_read_only_until_an_admin_click_then_continues_once(self):
        for phase in (m.RETIRE, m.WAIT_PM):
            peer, row, installer, entry = self.interrupted()
            if phase == m.WAIT_PM:
                row.update(phase=phase, original_job=JOB)
                peer.capture_error = ""
            args = MAC, Obj(version="1"), Obj(public_version=2)
            with patch.object(m, "encryption_available", return_value=True):
                self.assertEqual(await installer.status(*args, lookup=lambda _: entry), (True, "1", None, args[2]))
                self.assertEqual(peer.calls, [(m.STATE, "1")])
                installer.store.async_save.assert_not_awaited()
                await installer.install(*args, entry, lambda _: None)
            self.assertNotIn((m.RETURN, "1"), peer.calls)
            self.assertEqual(peer.calls.count((m.RESET, "1")), 1)
            self.assertEqual(peer.calls.count(("ota", "2")), 1)
            self.assertEqual(installer.store.async_save.await_args.args[0][MAC]["phase"], "verified")

    async def test_display_refusal_on_0316_then_manual_resume_waits_for_fresh_checks(self):
        peer, row, installer, entry = self.interrupted()
        row["original_job"] = JOB
        peer.capture_error = "display_handoff_refused"
        peer.display_refusals = peer.display_reads = peer.display_before_save = 2
        args = MAC, Obj(version="1"), Obj(public_version=2)
        with patch.object(m, "encryption_available", return_value=True):
            self.assertEqual(await installer.status(*args, lookup=lambda _: entry), (True, "1", None, args[2]))
            self.assertEqual(peer.calls, [(m.STATE, "1")])
            installer.store.async_save.assert_not_awaited()
            await installer.install(*args, entry, lambda _: None)
        self.assertGreaterEqual(peer.now, 12)
        self.assertNotIn((m.RETURN, "1"), peer.calls)
        self.assertEqual(peer.calls.count((m.RESET, "1")), 3)
        self.assertEqual(peer.calls.count(("ota", "2")), 1)
        self.assertEqual(peer.calls.count((m.SAVE_SERVICE, "2")), 1)
        self.assertEqual(peer.display_before_save, 0)
        self.assertEqual(installer.store.async_save.await_args.args[0][MAC]["phase"], "verified")

    async def test_persistent_refusal_before_or_after_reset_stops_then_continues_only_on_click(self):
        for before_reset in (True, False):
            peer, row, installer, entry = self.interrupted()
            row["original_job"] = JOB
            peer.capture_error = m.DISPLAY_ERROR
            if before_reset:
                peer.display_refusals = m.DISPLAY_CHECKS
            else:
                peer.display_reads = m.DISPLAY_CHECKS
            args = MAC, Obj(version="1"), Obj(public_version=2)
            with patch.object(m, "encryption_available", return_value=True):
                self.assertEqual(await installer.status(*args, lookup=lambda _: entry), (True, "1", None, args[2]))
                reason = m.RESTART_MONITOR if before_reset else m.DISPLAY_PENDING
                with self.assertRaisesRegex(m.FirmwareError, reason):
                    await installer.install(*args, entry, lambda _: None)
                self.assertNotIn(("ota", "2"), peer.calls)
                saved = installer.store.async_save.await_args.args[0]
                self.assertEqual(saved[MAC]["phase"], m.WAIT_DISPLAY if before_reset else m.WAIT_CAPTURE)
                installer.store.async_load.return_value = saved
                installer.hass.async_add_executor_job.side_effect = [True, (peer.old, peer.new)]
                if before_reset:
                    # The actual v2 status stays RETURNED, even when a cached
                    # refusal is the only reason a previous run stopped.
                    self.assertEqual(await installer.status(*args, lookup=lambda _: entry),
                                     (False, "1", m.RESTART_MONITOR, args[2]))
                    calls = list(peer.calls)
                    self.assertFalse(await installer.reconcile(MAC, args[1], entry))
                    self.assertEqual(peer.calls, calls)
                    with self.assertRaisesRegex(m.FirmwareError, m.RESTART_MONITOR):
                        await installer.install(*args, entry, lambda _: None)
                    peer.mode, peer.boot, peer.capture_error = "bridge", STOCK_BOOT, ""
                peer.display_reads = 1
                installer.hass.async_add_executor_job.side_effect = [True, True, (peer.old, peer.new)]
                self.assertEqual(await installer.status(*args, lookup=lambda _: entry),
                                 (False, "1", m.DISPLAY_PENDING, args[2]))
                self.assertEqual(await installer.status(*args, lookup=lambda _: entry), (True, "1", None, args[2]))
                self.assertNotIn(("ota", "2"), peer.calls)
                await installer.install(*args, entry, lambda _: None)
                self.assertEqual(peer.calls.count((m.RESET, "1")), m.DISPLAY_CHECKS if before_reset else 1)
                self.assertEqual(peer.calls.count(("ota", "2")), 1)
                final = installer.store.async_save.await_args.args[0][MAC]
                self.assertEqual(final["phase"], "verified")
                self.assertEqual(final["old_boot"], STOCK_BOOT if before_reset else OLD_BOOT)

    async def test_new_stock_boot_must_be_idle_and_same_build_on_click(self):
        for change in ("same_boot", "boot_job", "booting", "busy", "wrong_pair", "incomplete",
                       "reboot", "staged", "foreign_receipt", "no_job", "lost_ack", "writer",
                       "wrong_bridge", "changed_after_hint", "changed_store"):
            peer, row, installer, entry = self.interrupted()
            peer.mode, peer.boot, peer.capture_error = "bridge", STOCK_BOOT, ""
            row.update(phase=m.WAIT_DISPLAY, original_job=JOB)
            status = peer.status()
            if change == "same_boot":
                peer.boot = OLD_BOOT
            elif change == "boot_job":
                status["core_boot_job"] = NEXT_JOB
            elif change == "booting":
                status["core_boot_state"] = 1
            elif change == "busy":
                status["hardware_trial_active"] = True
            elif change == "wrong_pair":
                status["artifacts"][0]["sha256"] = "0" * 64
            elif change == "incomplete":
                del status["core_boot_enabled"]
            elif change == "reboot":
                status["core_reboot_requested"] = True
            elif change == "staged":
                status["artifacts"][0]["offset"] = 1
            elif change == "foreign_receipt":
                status["last_session_reset_job"] = NEXT_JOB
            elif change == "no_job":
                del row["original_job"]
            elif change == "lost_ack":
                row["phase"] = m.RETIRING
            elif change == "writer":
                row["phase"] = "replace_bridge"
            elif change == "wrong_bridge":
                row["old_bridge"] = "f" * 64
            peer.status = lambda: status
            args = MAC, Obj(version="1"), Obj(public_version=2)
            with self.subTest(change=change), patch.object(m, "encryption_available", return_value=True):
                ready, pending, _, _ = await installer.status(*args, lookup=lambda _: entry)
                self.assertEqual((ready, pending), (change in ("changed_after_hint", "changed_store"), "1"))
                if change == "changed_after_hint":
                    peer.display_reads = 1
                if change == "changed_store":
                    peer.saved.clear()
                with self.assertRaises(m.FirmwareError):
                    await installer.install(*args, entry, lambda _: None)
                installer.store.async_save.assert_not_awaited()
                self.assertLessEqual({name for name, _ in peer.calls}, {m.STATE, m.INSPECT, m.AUDIT, "pm_ready"})

    async def test_stale_display_error_does_not_reopen_a_lost_reset(self):
        peer, row, installer, entry = self.interrupted()
        row["original_job"] = JOB
        peer.capture_error = m.DISPLAY_ERROR
        peer.lost_reset = True
        args = MAC, Obj(version="1"), Obj(public_version=2)
        with patch.object(m, "encryption_available", return_value=True):
            self.assertEqual(await installer.status(*args, lookup=lambda _: entry), (True, "1", None, args[2]))
            with self.assertRaises(m.FirmwareError):
                await installer.install(*args, entry, lambda _: None)
            saved = installer.store.async_save.await_args.args[0]
            self.assertEqual(saved[MAC]["phase"], m.RETIRING)
            installer.store.async_load.return_value = saved
            self.assertEqual(await installer.status(*args, lookup=lambda _: entry), (False, "1", None, args[2]))
            with self.assertRaises(m.FirmwareError):
                await installer.install(*args, entry, lambda _: None)
        self.assertEqual(peer.calls.count((m.RESET, "1")), 1)
        self.assertNotIn(("ota", "2"), peer.calls)

    async def test_no_resume_on_other_error_unknown_writer_changed_job_or_changed_bundle(self):
        for change in ("other", "unknown_ack", "writer", "different_job", "new_pair", "reset", "new_boot", "catalog"):
            peer, row, installer, entry = self.interrupted()
            if change == "other":
                peer.capture_error = "display_handoff_refused"
            elif change == "writer":
                row["phase"] = "replace_bridge"
            elif change == "different_job":
                row.update(phase=m.WAIT_PM, original_job=NEXT_JOB)
            elif change == "unknown_ack":
                row["original_job"] = JOB
            elif change == "new_pair":
                row["target_pair"] = peer.old.pair
            elif change == "reset":
                peer.mode = "bridge"
            elif change == "new_boot":
                peer.boot = NEW_BOOT
            elif change == "catalog":
                row["target_version"] = "3"
            args = MAC, Obj(version="1"), Obj(public_version=2)
            with self.subTest(change=change), patch.object(m, "encryption_available", return_value=True):
                # The button is only a hint. Changed files and the boot ID
                # are checked on click, before the first firmware transfer.
                ready, pending, _, _ = await installer.status(*args, lookup=lambda _: entry)
                self.assertEqual((ready, pending), (change in ("new_pair", "new_boot"), "1"))
                installer.hass.async_add_executor_job.side_effect = [(peer.old, peer.new)]
                with self.assertRaises(m.FirmwareError):
                    await installer.install(*args, entry, lambda _: None)
                self.assertNotIn(("ota", "2"), peer.calls)
                self.assertNotIn((m.RETURN, "1"), peer.calls)
                if change != "new_boot":
                    self.assertNotIn((m.RESET, "1"), peer.calls)

    async def test_rollback_after_failed_boot_uses_one_verified_old_bridge_transfer(self):
        peer = Peer()
        peer.fail_new = True
        device = peer.device()
        consume = AsyncMock()
        with self.assertRaises(m.FirmwareError):
            await device.run(peer.old, peer.new, consume, lambda _: None)
        await device.restore(peer.old, peer.new, consume)
        self.assertEqual([row for row in peer.calls if row[0] == "ota"], [("ota", "2"), ("ota", "1")])
        self.assertEqual(peer.mode, "native")
        self.assertEqual(peer.current, peer.old)
        self.assertEqual(peer.calls.count((m.REBOOT, "1")), 1)

    async def test_wrong_api_identity_consumes_no_attempt_or_writer(self):
        peer = Peer()
        peer.foreign = True
        consume = AsyncMock()
        with self.assertRaisesRegex(m.FirmwareError, "identity_changed"):
            await peer.device().run(peer.old, peer.new, consume, lambda _: None)
        consume.assert_not_awaited()
        self.assertEqual(peer.calls, [])

    def pending_reboot(self):
        peer, row, installer, entry = self.interrupted()
        peer.current, peer.mode, peer.boot = bundle("3", 7), "native", NEW_BOOT
        row.update(phase="reboot", old_version="2", target_version="3", target_pair=peer.current.pair)
        entry.runtime_data.services = {1: Obj(name=m.NATIVE)}
        return peer, row, installer, entry

    async def test_interrupted_verification_keeps_the_reboot_receipt_without_early_rollback(self):
        _, _, installer, entry = self.interrupted()
        peer = Peer()  # Begin a fresh installation from the running full UI.
        installer.store.async_load.return_value = {}
        installer.hass.async_add_executor_job.side_effect = [(peer.old, peer.new)]
        device = peer.device()
        device.verify_native = AsyncMock(side_effect=m.FirmwareError("monitor1_update_disconnect_unverified"))
        device.restore = AsyncMock()
        installer.device = lambda *_: device
        with patch.object(m, "encryption_available", return_value=True):
            with self.assertRaisesRegex(m.FirmwareError, "disconnect_unverified"):
                await installer.install(MAC, Obj(version="1"), Obj(public_version=2), entry, lambda _: None)
        device.restore.assert_not_awaited()
        self.assertEqual(installer.store.async_save.await_args.args[0][MAC]["phase"], "reboot")
        self.assertEqual(peer.calls.count((m.REBOOT, "2")), 1)
        self.assertNotIn(("ota", "1"), peer.calls)

    async def test_lost_receipt_is_automatic_even_after_a_new_catalog_or_without_builds(self):
        from homeassistant.components.update import UpdateEntityFeature
        from custom_components.qingping_esphome.monitor1_update import ConnectedMonitor, Monitor1FirmwareUpdate

        for profile, latest in (("monitor1-s8", 4), ("monitor1-scd40", 3), ("monitor1-s8", None)):
            peer, row, installer, entry = self.pending_reboot()
            monitor = ConnectedMonitor(profile, "3")
            release = m.Monitor1Release(latest, "https://example.org/kit", "a" * 40) if latest else None
            entry.unique_id, entry.data = MAC, {"noise_psk": KEY}
            entry.runtime_data.available = True
            entry.runtime_data.device_info = Obj(mac_address=MAC, project_version="3",
                project_name="ivaschru.qingping_" + profile.replace("-", "_"))
            installer.hass.config_entries = Obj(async_entries=lambda _: [entry])
            installer.hass.async_add_executor_job = AsyncMock(return_value=False)
            entity = Monitor1FirmwareUpdate(Obj(data={profile: release}), MAC, monitor, installer)
            entity.hass, entity._listening, entity._pending_version = installer.hass, True, "2"
            with patch.object(m.asyncio, "sleep", AsyncMock()), patch.object(entity, "async_write_ha_state"):
                await entity._check_candidate()
            self.assertEqual(entity.installed_version, "3")
            self.assertIsNone(entity._pending_version)
            self.assertFalse(entity.supported_features & UpdateEntityFeature.INSTALL)
            self.assertEqual(peer.calls, [(m.NATIVE, "3"), (m.NATIVE, "3")])
            installer.store.async_save.assert_awaited_once_with({MAC: {**row, "phase": "verified"}})

    async def test_automatic_receipt_refuses_unproven_boot_session_or_stale_entry(self):
        for change in ("old_boot", "wrong_hash", "warming", "stock", "stalled", "changed_job",
                       "new_entry", "changed_record", "busy", "no_reply"):
            peer, row, installer, entry = self.pending_reboot()
            if change == "old_boot":
                peer.boot = OLD_BOOT
            if change == "wrong_hash":
                row["target_pair"] = peer.old.pair
            if change == "stock":
                entry.runtime_data.services[2] = Obj(name=m.STATE)
            if change == "busy":
                await installer.lock.acquire()
            if change == "changed_record":
                installer.store.async_load.side_effect = [{MAC: row}, {MAC: {**row, "phase": "restored"}}]

            async def execute(*args, **kwargs):
                reply = await peer.execute(*args, **kwargs)
                if change == "no_reply":
                    raise TimeoutError
                body = json.loads(reply.response_data)
                if change == "warming":
                    body["panel_ready"] = False
                if change == "stalled":
                    body["guardian_generations"][1] = 1
                if change == "changed_job" and peer.gen > 1:
                    body["nonce"] = JOB
                reply.response_data = json.dumps(body)
                return reply

            entry.runtime_data.client.execute_service = execute
            def lookup(_):
                return Obj(runtime_data=entry.runtime_data) if change == "new_entry" else entry

            with self.subTest(change=change), patch.object(m.asyncio, "sleep", AsyncMock()):
                ready, version, reason, _ = await installer.status(MAC, Obj(version="3"), Obj(public_version=5),
                                                                     lookup=lookup)
                self.assertFalse(ready)
                self.assertEqual(version, "3")
                self.assertIn(reason, (m.WAIT_NATIVE, m.REVIEW))
                installer.store.async_save.assert_not_awaited()
                self.assertTrue(all(name == m.NATIVE for name, _ in peer.calls))

    async def test_reconcile_does_not_repeat_install_and_preserves_old_boot_boundary(self):
        peer = Peer()
        installer = object.__new__(m.Monitor1Installer)
        installer.lock = asyncio.Lock()
        row = {"phase": "reboot", "old_version": "1", "target_version": "2", "old_boot": OLD_BOOT,
               "old_pair": peer.old.pair, "target_pair": peer.new.pair}
        installer.store = Obj(async_load=AsyncMock(return_value={MAC: row}), async_save=AsyncMock())
        target = Obj(version="2")
        device = Obj(verify_native_pair=AsyncMock())
        with patch.object(installer, "device", return_value=device):
            self.assertTrue(await installer.reconcile(MAC, target, None))
            device.verify_native_pair.assert_awaited_once_with("2", peer.new.pair, OLD_BOOT, duration=15)
            self.assertEqual(installer.store.async_save.await_args.args[0][MAC]["phase"], "verified")
            self.assertTrue(await installer.reconcile(MAC, Obj(version="1"), None))
            self.assertEqual(installer.store.async_save.await_args.args[0][MAC]["phase"], "restored")

    def test_private_candidate_exact_source_profile_and_binary(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve() / "updates"
            path = root / MAC.lower()
            root.mkdir(mode=0o700)
            path.mkdir(mode=0o700)
            profile = json.dumps({"model": "CGS1", "stock_version": "4.1.8_0287", "co2_type": 3,
                "api_mac": MAC, "node_name": NODE, "api_encryption_key": KEY}).encode()
            def write(file, data):
                file.write_bytes(data)
                file.chmod(0o600)
            write(path / "profile.json", profile)
            for version, offset, commit in (("1", 1, "1" * 40), ("2", 4, "2" * 40)):
                value = bundle(version, offset)
                directory = path / version
                directory.mkdir(mode=0o700)
                for kind, image in value.bodies.items():
                    write(directory / kind, image)
                write(directory / "result.json", json.dumps({"complete_build": True, "stage": "built_not_installed",
                    "hardware_contacted": False, "installed": False, "profile_sha256": hashlib.sha256(profile).hexdigest(),
                    "source_commit": commit, "artifacts": value.pins,
                    "runtime_release": {"profile": "monitor1-scd40", "public_version": int(version)},
                    "pm_helper": {"sha256": value.pm["sha256"], "bytes": value.pm["size"]}}).encode())
            monitor = Obj(version="1", profile="monitor1-scd40")
            release = Obj(public_version=2, source_commit="2" * 40)
            self.assertEqual(m.load_plan(root, MAC, monitor, release, NODE, KEY)[1].version, "2")
            release.source_commit = "3" * 40
            with self.assertRaisesRegex(m.FirmwareError, "candidate_mismatch"):
                m.load_plan(root, MAC, monitor, release, NODE, KEY)

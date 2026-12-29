"""Monitor 1 release discovery through the standard HA update entity."""
import importlib.util
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_firmware_updates import catalog, release


def source_release(profile, version, co2_type):
    repo = "ivaschru/qingping-esphome"
    tag = f"firmware-{profile}-v{version}"
    commit = "1" * 40
    return {
        "format": "qingping-monitor1-runtime-source-v1",
        "profile": profile,
        "package_family": "cgs1-linux-armv7-full-runtime",
        "delivery": "source-build-private-profile",
        "public_version": version,
        "source_commit": commit,
        "source_url": f"https://github.com/{repo}/tree/{commit}",
        "release_url": f"https://github.com/{repo}/tree/{tag}",
        "source": {
            "url": f"https://raw.githubusercontent.com/{repo}/{tag}/monitor1-runtime-source.tar.gz",
            "size": 1024,
            "sha256": "2" * 64,
        },
        "hardware": {"model": "CGS1", "soc": "RK3128", "architecture": "armv7l",
                     "stock_version": "4.1.8_0287", "co2_type": co2_type},
    }


def index():
    return {**release(), "runtime_releases": {
        "monitor1-s8": source_release("monitor1-s8", 2, 2),
        "monitor1-scd40": source_release("monitor1-scd40", 8, 3),
    }}


class Monitor1CatalogTests(unittest.TestCase):
    def test_cross_profile_url_and_unqualified_hardware_do_not_affect_lite(self):
        value = index()
        self.assertEqual(set(catalog.parse_monitor1_releases(value)), {"monitor1-s8", "monitor1-scd40"})
        s8 = value["runtime_releases"]["monitor1-s8"]
        s8["source"] = value["runtime_releases"]["monitor1-scd40"]["source"]
        self.assertEqual(set(catalog.parse_monitor1_releases(value)), {"monitor1-scd40"})
        value["runtime_releases"]["monitor1-scd40"]["hardware"]["co2_type"] = 2
        self.assertEqual(catalog.parse_monitor1_releases(value), {})
        self.assertEqual(set(catalog.parse_catalog(value)), {"lite"})


@unittest.skipUnless(importlib.util.find_spec("homeassistant"), "Optional HA SDK required")
class Monitor1UpdateTests(unittest.IsolatedAsyncioTestCase):
    async def test_prepared_update_entity_only_allows_an_admin_on_the_exact_release(self):
        from aioesphomeapi import DeviceInfo
        from homeassistant.components.update import UpdateEntityFeature
        from homeassistant.core import Context
        from homeassistant.exceptions import HomeAssistantError
        from custom_components.qingping_esphome.monitor1_update import ConnectedMonitor, Monitor1FirmwareUpdate

        mac = "021122334455"
        monitor = ConnectedMonitor("monitor1-s8", "1")
        releases = catalog.parse_monitor1_releases(index())
        # The catalog fixture loads a separate module for no-HA tests. Build
        # the actual integration's release instance for the real entity.
        from custom_components.qingping_esphome.firmware_catalog import Monitor1Release
        release = Monitor1Release(**vars(releases[monitor.profile]))
        installer = SimpleNamespace(status=AsyncMock(return_value=(True, None, None, release)), install=AsyncMock())
        entity = Monitor1FirmwareUpdate(SimpleNamespace(data={monitor.profile: release}), mac, monitor, installer)
        entry = SimpleNamespace(unique_id=mac, data={"noise_psk": "fixture-only"}, runtime_data=SimpleNamespace(
            available=True, device_info=DeviceInfo(mac_address=mac, project_name="ivaschru.qingping_monitor1_s8", project_version="1")))
        entity.hass = SimpleNamespace(auth=SimpleNamespace(async_get_user=AsyncMock(return_value=SimpleNamespace(is_admin=False))),
                                      config_entries=SimpleNamespace(async_entries=Mock(return_value=[entry])))
        entity._context = Context(user_id="a" * 32)
        entity._listening = True
        with patch.object(entity, "async_write_ha_state"), patch.object(entity, "_schedule_check"):
            await entity._check_candidate()
            self.assertTrue(entity.supported_features & UpdateEntityFeature.INSTALL)
            with self.assertRaises(HomeAssistantError):
                await entity.async_install("2", False)
            installer.install.assert_not_awaited()
            entity.hass.auth.async_get_user.return_value = SimpleNamespace(is_admin=True)
            with self.assertRaises(HomeAssistantError):
                await entity.async_install("8", False)
            installer.install.assert_not_awaited()
            # A confirmed interruption retains the old display version
            # while granting the same manual action, with no background OTA.
            installer.status.return_value = (True, "1", None, release)
            await entity._check_candidate()
            self.assertTrue(entity.supported_features & UpdateEntityFeature.INSTALL)
            self.assertIn("continue", entity.release_summary)
            self.assertIn("продолжить", await entity.async_release_notes())
            self.assertEqual(entity.installed_version, "1")
            for reason, english, russian in (
                ("monitor1_update_display_restart", "Restart the monitor once", "перезапустите сам монитор"),
                ("monitor1_update_display_unavailable", "diagnostics", "диагностика"),
                ("monitor1_update_pm_unavailable", "PM control", "контроллера частиц"),
                ("wait_native_receipt", "Checking the display", "проверяем экран"),
            ):
                installer.status.return_value = (False, "1", reason, release)
                await entity._check_candidate()
                self.assertFalse(entity.supported_features & UpdateEntityFeature.INSTALL)
                for text in (entity.release_summary, await entity.async_release_notes()):
                    self.assertLess(text.index(english), text.index(russian))
                    self.assertNotIn("Select Update", text)
                    self.assertNotIn("Нажмите", text)
                self.assertLessEqual(len(entity.release_summary), 255)
            installer.status.return_value = (True, "1", None, release)
            await entity._check_candidate()
            installer.install.assert_not_awaited()
            await entity.async_install("2", False)
        self.assertEqual(installer.install.await_args.args[:4], (mac, monitor, release, entry))
        self.assertEqual(entity.installed_version, "2")

    async def test_an_interrupted_transition_survives_catalog_advancement(self):
        from homeassistant.components.update import UpdateEntityFeature
        from homeassistant.core import Context
        from homeassistant.exceptions import HomeAssistantError
        from custom_components.qingping_esphome import monitor1_install as m
        from custom_components.qingping_esphome.monitor1_update import ConnectedMonitor, Monitor1FirmwareUpdate

        # Simulate a fresh HA process after the catalog advanced. No current
        # entity or in-memory release survives, only the original journal.
        for profile, co2, old, target in (("monitor1-s8", 2, "2", 3), ("monitor1-scd40", 3, "1", 2)):
            mac = "021122334455"
            monitor = ConnectedMonitor(profile, old)
            latest = m.Monitor1Release.parse(profile, source_release(profile, target + 1, co2))
            original = source_release(profile, target, co2)
            selected = m.Monitor1Release.parse(profile, original)
            row = {"phase": m.WAIT_DISPLAY, "target_version": str(target), "old_version": old}
            installer = object.__new__(m.Monitor1Installer)
            installer._prior_releases = {}
            installer.hass = SimpleNamespace(async_add_executor_job=AsyncMock(return_value=True),
                                            auth=SimpleNamespace(async_get_user=AsyncMock(
                                                return_value=SimpleNamespace(is_admin=True))))
            installer.store = SimpleNamespace(async_load=AsyncMock(return_value={mac: row}), async_save=AsyncMock())
            installer.install = AsyncMock()
            entity = Monitor1FirmwareUpdate(SimpleNamespace(data={profile: latest}), mac, monitor, installer)
            entity.hass, entity._listening = installer.hass, True
            entity._context = Context(user_id="a" * 32)
            entry = SimpleNamespace(runtime_data=SimpleNamespace(
                services={1: SimpleNamespace(name=m.STATE)}, client=Mock()))
            with (patch.object(m, "download_public", AsyncMock(return_value=json.dumps(original).encode())) as get,
                  patch.object(m, "encryption_available", return_value=True),
                  patch.object(m, "rpc", AsyncMock(return_value={})),
                  patch.object(m, "display_resume", AsyncMock(side_effect=[m.FirmwareError(m.RESTART_MONITOR), None])),
                  patch.object(entity, "_esphome_entry", return_value=entry),
                  patch.object(entity, "async_write_ha_state"), patch.object(entity, "_schedule_check")):
                await entity._check_candidate()
                self.assertEqual(entity.latest_version, str(target))
                self.assertFalse(entity.supported_features & UpdateEntityFeature.INSTALL)
                self.assertIn("перезапустите сам монитор", entity.release_summary)
                await entity._check_candidate()
                self.assertEqual(entity.release_url, selected.release_url)
                self.assertIn(selected.release_url, await entity.async_release_notes())
                self.assertTrue(entity.supported_features & UpdateEntityFeature.INSTALL)
                get.assert_awaited_once_with(installer.hass, f"https://raw.githubusercontent.com/{m.REPOSITORY}/"
                                             f"firmware-{profile}-v{target}/release.json", m.MAX_INDEX_BYTES)
                installer.store.async_save.assert_not_awaited()
                with self.assertRaises(HomeAssistantError):
                    await entity.async_install(str(target + 1), False)
                installer.install.assert_not_awaited()
                await entity.async_install(None, False)
                self.assertEqual(installer.install.await_args.args[:4], (mac, monitor, selected, entry))
                self.assertEqual((entity.installed_version, entity.latest_version), (str(target), str(target + 1)))

    async def test_wrong_or_unavailable_older_tag_cannot_redirect_an_interrupted_attempt(self):
        from custom_components.qingping_esphome import monitor1_install as m
        from custom_components.qingping_esphome.monitor1_update import ConnectedMonitor
        monitor = ConnectedMonitor("monitor1-s8", "2")
        latest = m.Monitor1Release.parse(monitor.profile, source_release(monitor.profile, 4, 2))
        row = {"phase": m.WAIT_CAPTURE, "old_version": "2", "target_version": "3"}
        installer = object.__new__(m.Monitor1Installer)
        installer._prior_releases, installer.hass = {}, Mock()
        installer.store = SimpleNamespace(async_load=AsyncMock(return_value={"fixture": row}))
        for body in (b"", json.dumps(source_release("monitor1-scd40", 3, 3)).encode(),
                     json.dumps(source_release(monitor.profile, 4, 2)).encode()):
            with patch.object(m, "download_public", AsyncMock(return_value=body)):
                self.assertEqual(await installer.status("fixture", monitor, latest), (False, "2", m.REVIEW, latest))
                self.assertEqual(installer._prior_releases, {})
        row["phase"] = "replace_bridge"
        with patch.object(m, "download_public", AsyncMock()) as get:
            self.assertEqual(await installer.status("fixture", monitor, latest), (False, "2", None, latest))
            get.assert_not_awaited()

    async def test_late_esphome_connection_uses_its_own_source_line_without_install(self):
        from aioesphomeapi import DeviceInfo
        from homeassistant.components.update import UpdateEntityFeature
        from custom_components.qingping_esphome.firmware_update import fetch_catalog
        from custom_components.qingping_esphome.monitor1_update import track_monitor1_updates

        raw = json.dumps(index()).encode()
        # HA's entity registry caches its singleton by the hashable HA object.
        hass = Mock(config_entries=SimpleNamespace(async_entries=Mock(return_value=[])))
        with patch("custom_components.qingping_esphome.firmware_update.download_public",
                   AsyncMock(return_value=raw)) as download:
            releases = await fetch_catalog(hass, include_monitor1=True)
            download.assert_awaited_once()
        coordinator = SimpleNamespace(data=releases, async_request_refresh=AsyncMock())
        from homeassistant.helpers import device_registry as dr, entity_registry as er
        devices, registry = Mock(), Mock()
        registry.async_get_entity_id.return_value = None
        hass.data = {dr.DATA_REGISTRY: devices, er.DATA_REGISTRY: registry}
        entry = SimpleNamespace(async_on_unload=Mock(), domain="qingping_esphome")
        add = Mock()
        with patch("custom_components.qingping_esphome.monitor1_update.async_track_time_interval") as interval:
            track_monitor1_updates(hass, entry, coordinator, add)
        add.assert_not_called()
        entry.async_on_unload.assert_called_once_with(interval.return_value)
        reconcile = interval.call_args.args[1]

        mac = "02:11:22:33:44:55"
        runtime = SimpleNamespace(available=True, device_info=DeviceInfo(
            mac_address=mac, project_name="ivaschru.qingping_monitor1_s8", project_version="1"))
        esphome = SimpleNamespace(entry_id="source", unique_id=mac, runtime_data=runtime, data={"noise_psk": "fixture-only"})
        hass.config_entries.async_entries.return_value = [esphome]
        devices.async_get_device_by_connection.return_value = None
        reconcile()
        add.assert_not_called()
        devices.async_get_device_by_connection.return_value = SimpleNamespace(id="physical")
        reconcile()
        update = add.call_args.args[0][0]
        self.assertEqual(update.device_entry.id, "physical")
        self.assertIsNone(update.device_info)
        self.assertEqual((update.installed_version, update.latest_version, update.state), ("1", "2", "on"))
        self.assertFalse(update.supported_features & UpdateEntityFeature.INSTALL)
        notes = await update.async_release_notes()
        self.assertIn("firmware-monitor1-s8-v2", notes)
        self.assertIn("Build", notes)
        self.assertIn("Соберите", notes)
        self.assertNotIn("every hour", notes)
        await update.async_update()
        coordinator.async_request_refresh.assert_awaited_once()

        # Reconnecting with the installed kit updates the existing entity.
        runtime.device_info = DeviceInfo(mac_address=mac, project_name="ivaschru.qingping_monitor1_s8", project_version="2")
        reconcile()
        self.assertEqual((update.installed_version, update.state), ("2", "off"))
        add.assert_called_once()

        # An ambiguous identity or a changed project cannot leave an offer active.
        hass.config_entries.async_entries.return_value.append(esphome)
        reconcile()
        self.assertFalse(update.available)
        self.assertIsNone(update.latest_version)
        hass.config_entries.async_entries.return_value = [esphome]
        runtime.device_info = DeviceInfo(mac_address=mac, project_name="other.monitor1", project_version="1")
        reconcile()
        self.assertFalse(update.available)
        add.assert_called_once()


@unittest.skipUnless(importlib.util.find_spec("homeassistant"), "Optional HA SDK required")
class MonitorDeviceTests(unittest.IsolatedAsyncioTestCase):
    """Run discovery through real HA registries and its update entity platform."""

    async def asyncSetUp(self):
        import tempfile
        from types import MappingProxyType
        from aioesphomeapi import DeviceInfo
        from homeassistant.config_entries import ConfigEntries, ConfigEntry
        from homeassistant.core import HomeAssistant
        from homeassistant.helpers import device_registry as dr, entity_registry as er

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        hass = self.hass = HomeAssistant(temp.name)
        self.addAsyncCleanup(hass.async_stop, force=True)
        hass.config_entries = ConfigEntries(hass, {})
        await hass.config_entries.async_initialize()
        self.mac = "02:11:22:33:44:55"
        self.connection = (dr.CONNECTION_NETWORK_MAC, self.mac)
        self.uid = "qingping_esphome_021122334455_monitor1_firmware"

        async def make_entry(domain, unique_id):
            entry = ConfigEntry(version=1, minor_version=1, domain=domain, title=domain,
                                data={"noise_psk": "fixture-only"}, options={}, source="user",
                                unique_id=unique_id, discovery_keys=MappingProxyType({}), subentries_data=[])
            with patch.object(hass.config_entries, "async_setup", AsyncMock(return_value=True)):
                await hass.config_entries.async_add(entry)
            return entry

        self.owner = await make_entry("qingping_esphome", "qingping_esphome")
        self.make_entry = make_entry
        self.source = await make_entry("esphome", self.mac)
        self.source.runtime_data = SimpleNamespace(available=True, device_info=DeviceInfo(
            mac_address=self.mac, project_name="ivaschru.qingping_monitor1_s8", project_version="1"))
        self.devices = hass.data[dr.DATA_REGISTRY] = dr.DeviceRegistry(hass)
        await self.devices.async_load()
        self.registry = hass.data[er.DATA_REGISTRY] = er.EntityRegistry(hass)
        await self.registry.async_load()

    def device(self, entry):
        return self.devices.async_get_or_create(config_entry_id=entry.entry_id,
                                                connections={self.connection}, name=entry.title)

    async def add_update(self):
        import logging
        from datetime import timedelta
        from homeassistant.helpers.entity_platform import EntityPlatform
        from custom_components.qingping_esphome import update
        from custom_components.qingping_esphome.firmware_catalog import parse_monitor1_releases
        from custom_components.qingping_esphome.monitor1_update import track_monitor1_updates

        platform = EntityPlatform(hass=self.hass, logger=logging.getLogger(__name__), domain="update",
                                  platform_name=self.owner.domain, platform=update,
                                  scan_interval=timedelta(minutes=1), entity_namespace=None)
        platform.config_entry = self.owner
        coordinator = SimpleNamespace(data=parse_monitor1_releases(index()), async_add_listener=Mock())
        installer = SimpleNamespace(status=AsyncMock(side_effect=lambda mac, monitor, latest, **kwargs:
                                                  (True, None, None, latest)), install=AsyncMock())
        created = []
        with patch("custom_components.qingping_esphome.monitor1_update.async_track_time_interval") as timer:
            track_monitor1_updates(self.hass, self.owner, coordinator, created.extend, installer)
            await platform.async_add_entities(created)
            await self.hass.async_block_till_done()
            timer.call_args.args[1]()
            await self.hass.async_block_till_done()
        self.assertEqual(len(created), 1)
        self.assertEqual(len(platform.entities), 1)
        installer.install.assert_not_awaited()
        self.addAsyncCleanup(platform.async_reset)
        return created[0]

    async def test_first_discovery_does_not_create_an_installer_device(self):
        from homeassistant.helpers import device_registry as dr
        device = self.device(self.source)
        update = await self.add_update()
        self.assertEqual(self.registry.async_get(update.entity_id).device_id, device.id)
        self.assertEqual(dr.async_entries_for_config_entry(self.devices, self.owner.entry_id), [])
        self.assertEqual(update.state, "on")

    async def test_inventory_after_reconnect_persists_the_new_version_without_manual_refresh(self):
        from aioesphomeapi import DeviceInfo
        from homeassistant.components.update import UpdateEntityFeature
        from custom_components.qingping_esphome import monitor1_install as m
        from custom_components.qingping_esphome.monitor1_update import ConnectedMonitor

        # Use real entity scheduling, state publication and a private Store
        # in the test HA directory. Only the two device replies are fixtures.
        self.device(self.source)
        entity = await self.add_update()
        entity.installer = m.Monitor1Installer(self.hass)
        pair = {role: {"sha256": digest * 64} for role, digest in zip(m.KINDS, "ab")}
        row = {"phase": "reboot", "old_version": "2", "target_version": "3",
               "old_boot": "11111111-1111-1111-1111-111111111111", "target_pair": pair}
        await entity.installer.store.async_save({entity.mac: row})
        runtime = self.source.runtime_data
        runtime.device_info = DeviceInfo(mac_address=self.mac, project_name="ivaschru.qingping_monitor1_s8",
                                         project_version="3")
        runtime.services = {1: SimpleNamespace(name=m.STATE)}
        runtime.client = SimpleNamespace(execute_service=AsyncMock())
        entity.coordinator.data["monitor1-s8"] = m.Monitor1Release(5, "https://example.org/kit", "a" * 40)
        monitor = ConnectedMonitor("monitor1-s8", "3")
        entity.observe(monitor)
        await self.hass.async_block_till_done()
        self.assertEqual((await entity.installer.store.async_load())[entity.mac]["phase"], "reboot")
        self.assertFalse(entity.supported_features & UpdateEntityFeature.INSTALL)
        self.assertIn("проверяем экран", entity.release_summary)
        runtime.client.execute_service.assert_not_awaited()

        # The bridge and native UI advertise the same version. The next
        # tick must re-check even though no metadata changed.
        runtime.services = {2: SimpleNamespace(name=m.NATIVE)}
        runtime.client.execute_service.side_effect = [
            SimpleNamespace(success=True, response_data=json.dumps({
                "boot_id": "22222222-2222-2222-2222-222222222222", "nonce": "c" * 16,
                "native_sha256": "a" * 64, "guardian_sha256": "b" * 64,
                "guardian_generations": [n, n + 10], "connected_guardians": True,
                "panel_ready": True, "core_sensors_ready": True, "native_state": 1,
            })) for n in (1, 2)]
        entity.observe(monitor)
        await self.hass.async_block_till_done()
        state = self.hass.states.get(entity.entity_id)
        self.assertEqual((state.attributes["installed_version"], state.attributes["latest_version"]), ("3", "5"))
        self.assertFalse(entity.supported_features & UpdateEntityFeature.INSTALL)
        saved = await m.Monitor1Installer(self.hass).store.async_load()
        self.assertEqual(saved[entity.mac], {**row, "phase": "verified"})
        entity.observe(monitor)
        await self.hass.async_block_till_done()
        self.assertEqual(runtime.client.execute_service.await_count, 2)

    async def test_scd40_stays_on_its_own_release_line_and_device(self):
        from aioesphomeapi import DeviceInfo
        self.source.runtime_data.device_info = DeviceInfo(
            mac_address=self.mac, project_name="ivaschru.qingping_monitor1_scd40", project_version="2")
        device = self.device(self.source)
        update = await self.add_update()
        self.assertEqual((update.device_entry.id, update.latest_version), (device.id, "8"))

    async def test_migrate_only_the_empty_old_device_keep_entity_and_sensor(self):
        old = self.device(self.owner)
        device = self.device(self.source)
        sensor = self.registry.async_get_or_create(
            "sensor", "esphome", "fixture_co2", config_entry=self.source, device_id=device.id)
        prior = self.registry.async_get_or_create(
            "update", self.owner.domain, self.uid, config_entry=self.owner, device_id=old.id)
        prior = self.registry.async_update_entity(prior.entity_id, new_entity_id="update.custom", name="My update")
        update = await self.add_update()
        self.assertEqual(update.entity_id, prior.entity_id)
        current = self.registry.async_get(prior.entity_id)
        self.assertEqual((current.id, current.name, current.device_id), (prior.id, prior.name, device.id))
        self.assertEqual(self.registry.async_get(sensor.entity_id), sensor)
        self.assertIsNone(self.devices.async_get(old.id))
        self.assertEqual(self.devices.async_get(device.id), device)

    async def test_never_remove_a_shell_still_used_by_another_disabled_entity(self):
        from homeassistant.helpers.entity_registry import RegistryEntryDisabler
        old = self.device(self.owner)
        device = self.device(self.source)
        self.registry.async_get_or_create(
            "update", self.owner.domain, self.uid, config_entry=self.owner, device_id=old.id)
        self.registry.async_get_or_create("sensor", self.owner.domain, "extra", config_entry=self.owner,
                                         device_id=old.id, disabled_by=RegistryEntryDisabler.USER)
        update = await self.add_update()
        self.assertEqual(self.registry.async_get(update.entity_id).device_id, device.id)
        self.assertIsNotNone(self.devices.async_get(old.id))

    async def test_clock_restart_and_install_notes_are_bilingual_and_version_specific(self):
        from custom_components.qingping_esphome.monitor1_update import ConnectedMonitor, Monitor1FirmwareUpdate
        from custom_components.qingping_esphome.firmware_catalog import Monitor1Release
        for profile, version in (("monitor1-s8", 3), ("monitor1-s8", 4),
                                 ("monitor1-scd40", 2), ("monitor1-scd40", 3),
                                 ("monitor1-s8", 5), ("monitor1-scd40", 4)):
            release = Monitor1Release(version, "https://example.org/kit", "a" * 40)
            monitor = ConnectedMonitor(profile, str(version - 1))
            entity = Monitor1FirmwareUpdate(SimpleNamespace(data={profile: release}), self.mac, monitor)
            for prepared, pending, english, russian in (
                    (False, None, "Build", "Соберите"), (True, None, "ready", "готова"),
                    (False, monitor.version, "previous", "предыдущей"),
                    (True, monitor.version, "continue", "продолжить")):
                entity._prepared = (monitor, release) if prepared else None
                entity._pending_version = pending
                entity._refresh()
                notes = await entity.async_release_notes()
                self.assertLess(notes.index("English"), notes.index("Русский"))
                for output in (entity.release_summary, notes):
                    self.assertLess(output.index(english), output.index(russian))
                    self.assertEqual("Build" in output, not prepared and not pending)
                self.assertLessEqual(len(entity.release_summary), 255)
                for word in ("каждый час", "every hour"):
                    self.assertEqual(word in notes, (profile, version) == ("monitor1-s8", 3))
                for word in ("manual remote restart", "перезагрузить удалённо"):
                    self.assertEqual(word in notes, (profile, version) in (("monitor1-s8", 4), ("monitor1-scd40", 3)))
                for word in ("verified Xiaomi service", "проверенная служба Xiaomi"):
                    self.assertEqual(word in notes, (profile, version) in (("monitor1-s8", 5), ("monitor1-scd40", 4)))

    async def setup_lite(self, profile, native=False):
        import logging
        from datetime import timedelta
        from homeassistant.helpers.entity_platform import EntityPlatform
        from custom_components.qingping_esphome import update

        mac = self.mac.replace(":", "").upper()
        self.source.runtime_data = SimpleNamespace(available=False)
        self.hass.data[self.owner.domain] = SimpleNamespace(
            records={mac: dict(profile=profile, outcome="auto_adopted", public_version=2,
                               native_update=native)}, add_record_listener=Mock())
        release = SimpleNamespace(profile=profile, public_version=6, display_version="6",
            release_url="https://example.org/lite", version="release", revision=6,
            summary="Measured mode. / Режим измерения.")
        coordinator = SimpleNamespace(data={profile: release}, async_refresh=AsyncMock(), async_add_listener=Mock())
        platform = EntityPlatform(hass=self.hass, logger=logging.getLogger(__name__), domain="update",
                                  platform_name=self.owner.domain, platform=update,
                                  scan_interval=timedelta(minutes=1), entity_namespace=None)
        platform.config_entry = self.owner
        self.addAsyncCleanup(platform.async_reset)
        created = []
        with patch.object(update, "CatalogCoordinator", return_value=coordinator), patch.object(
                update, "async_track_time_interval") as timer:
            await update.async_setup_entry(self.hass, self.owner, created.extend)
            await platform.async_add_entities(created)
            await self.hass.async_block_till_done()
            self.reconcile_lite = timer.call_args.args[1]
            self.reconcile_lite()
        self.assertEqual(len(created), int(not native))
        return created[0] if created else None

    def legacy_lite(self):
        old = self.devices.async_get_or_create(config_entry_id=self.owner.entry_id,
            connections={self.connection}, identifiers={(self.owner.domain, "021122334455")}, name="Lite")
        prior = self.registry.async_get_or_create("update", self.owner.domain,
            "qingping_esphome_021122334455_firmware", config_entry=self.owner, device_id=old.id)
        return old, self.registry.async_update_entity(prior.entity_id, new_entity_id="update.renamed")

    async def test_offline_lite_moves_renamed_entity_without_touching_router(self):
        router = self.device(await self.make_entry("openwrt", "router"))
        old, prior = self.legacy_lite()
        physical = self.device(self.source)
        entity = await self.setup_lite("lite")
        self.assertIsNone(entity.device_info)
        self.assertEqual(entity.entity_id, prior.entity_id)
        current = self.registry.async_get(entity.entity_id)
        self.assertEqual((current.id, current.device_id), (prior.id, physical.id))
        self.assertIsNone(self.devices.async_get(old.id))
        self.assertEqual(self.devices.async_get(router.id), router)
        self.assertIn("Six", entity.release_summary)
        self.assertIn("Шесть", await entity.async_release_notes())

    async def test_lite_434_late_esphome_binds_without_creating_device(self):
        from homeassistant.helpers import device_registry as dr
        entity = await self.setup_lite("lite-434")
        self.assertIsNone(entity.device_entry)
        self.assertEqual(dr.async_entries_for_config_entry(self.devices, self.owner.entry_id), [])
        physical = self.device(self.source)
        self.reconcile_lite()
        self.assertEqual(self.registry.async_get(entity.entity_id).device_id, physical.id)
        self.assertIn("Measured mode. / Режим измерения.", await entity.async_release_notes())

    async def test_old_lite_record_tracks_connection_without_losing_history(self):
        # A device may have moved to another Home Assistant. The old registry
        # still identifies it even when none of its ESPHome sensors are live.
        old, prior = self.legacy_lite()
        physical = self.device(self.source)
        entity = await self.setup_lite("lite")
        record = entity.record
        record.clear()
        record.update(outcome="native_verified", build="previous")
        entity._changed()

        def state():
            return self.hass.states.get(prior.entity_id).state

        self.assertEqual(state(), "unavailable")
        self.assertIsNone(self.devices.async_get(old.id))
        self.source.runtime_data.available = True
        self.reconcile_lite()
        self.assertEqual(state(), "on")
        self.assertEqual(entity.latest_version, "6")
        self.assertIn("Подготовить старую установку", await entity.async_release_notes())
        self.source.runtime_data.available = False
        self.reconcile_lite()
        self.assertEqual(state(), "unavailable")
        current = self.registry.async_get(prior.entity_id)
        self.assertEqual((current.id, current.device_id), (prior.id, physical.id))
        self.assertEqual(record, dict(outcome="native_verified", build="previous"))

    async def test_lite_434_reconnect_after_startup_preserves_pending_review(self):
        self.device(self.source)
        entity = await self.setup_lite("lite-434")
        self.assertEqual(self.hass.states.get(entity.entity_id).state, "unavailable")
        self.source.runtime_data.available = True
        self.reconcile_lite()
        self.assertEqual(self.hass.states.get(entity.entity_id).state, "on")
        entity.record["update_attempt"] = {"state": "needs_review"}
        self.source.runtime_data.available = False
        self.reconcile_lite()
        state = self.hass.states.get(entity.entity_id)
        self.assertEqual(state.state, "on")
        self.assertEqual(state.attributes["update_readiness"], "needs_review")

    async def test_native_lite_migrates_legacy_history_without_another_offer(self):
        old, prior = self.legacy_lite()
        physical = self.device(self.source)
        await self.setup_lite("lite", native=True)
        self.assertEqual(self.registry.async_get(prior.entity_id).device_id, physical.id)
        self.assertIsNone(self.devices.async_get(old.id))

"""Prepare and install CGS1 updates using the local installation's profile."""
from __future__ import annotations

import asyncio
import base64
from contextlib import asynccontextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile
import time

from homeassistant.helpers.storage import Store

from .firmware_catalog import (
    FirmwareError, MAX_INDEX_BYTES, MONITOR1_CO2_TYPES, Monitor1Release, REPOSITORY, firmware_tag,
)
from .firmware_update import download_public, fetch_asset
from .monitor1_template import ROLES, personalize
from .image import mac_normalize, private_ipv4
from .monitor1_worker.preparation import PreparationError, unique_json
from .monitor1_worker.full_ui_trial import (
    KINDS, SAVE_SERVICE, UPLOAD_SERVICES, exact_artifacts, native_sample,
    rpc, save_update_pair, services_named,
)
from .native_ota import check_monitor1_image, encryption_available, upload_monitor1_bridge

FILES = (*KINDS, "bridge-program")
SHA = re.compile(r"[0-9a-f]{64}")
BOOT = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
NONCE = re.compile(r"[0-9a-f]{16}")
VERSION = re.compile(r"[1-9][0-9]{0,15}")
STATE = "full_runtime_status"
INSPECT = "full_runtime_inspect_start"
INSPECT_UPDATE = "full_runtime_inspect_update"
AUDIT = "storage_audit"
RESET = "full_runtime_new_session"
NATIVE = "full_native_status"
RETURN = "full_native_return_to_stock"
ENABLE = "full_runtime_set_core_boot_mode"
REBOOT = "full_runtime_reboot_core_device"
# Reuse the stock return budget for its first confirmed helper state. A
# native return releases the PM handle before Qt has answered the first GET.
STOCK_TIMEOUT = 150
WAIT_PM = "wait_stock_pm"
RETIRE = "retire_original_session"
PM_ERROR = "stock_pm_unavailable"
DISPLAY_ERROR = "display_handoff_refused"
# 0.3.16 used RETIRE for all outcomes. New attempts distinguish a request
# whose reply is unknown from an explicit refusal and a completed reset.
RETIRING = "session_reset_requested"
WAIT_DISPLAY = "wait_stock_display"
WAIT_CAPTURE = "wait_original_capture"
BEFORE_TRANSFER = (WAIT_PM, RETIRE, WAIT_DISPLAY, WAIT_CAPTURE)
RESTART_MONITOR = "monitor1_update_display_restart"
DISPLAY_PENDING = "monitor1_update_display_unavailable"
REVIEW = "monitor1_update_pending_review"
WAIT_NATIVE = "wait_native_receipt"
# Give transient display owners time to exit. Each request still performs
# the bridge's complete stock and display inspection before changing state.
DISPLAY_CHECKS = 5
SERVICES = {*UPLOAD_SERVICES, SAVE_SERVICE, AUDIT, RESET, NATIVE, RETURN, ENABLE, REBOOT, INSPECT_UPDATE}


def require(condition, code="monitor1_update_unverified"):
    if not condition:
        raise FirmwareError(code)


def private_read(directory, name, limit):
    # All components beneath HA's private storage root are fixed local names.
    # Reject links before opening even when the operator provided the bundle.
    path = directory / name
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid()
                and before.st_nlink == 1 and stat.S_IMODE(before.st_mode) == 0o600
                and 0 < before.st_size <= limit, "monitor1_update_private_bundle_required")
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        named = path.lstat()
        require(len(data) == before.st_size and
                (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns) ==
                (named.st_dev, named.st_ino, named.st_size, named.st_mtime_ns, named.st_ctime_ns))
        return data


def private_directory(path):
    info = path.lstat()
    require(path.resolve() == path and stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
            "monitor1_update_private_bundle_required")
    return path


@dataclass(frozen=True)
class Bundle:
    version: str
    pins: dict
    bodies: dict
    pm: dict

    @property
    def pair(self):
        return {kind: self.pins[kind] for kind in KINDS}

    @property
    def bridge(self):
        return self.pins["bridge-program"]


def read_bundle(root, version, profile_sha, line, commit=None):
    directory = private_directory(root / version)
    report = unique_json(private_read(directory, "result.json", 512 * 1024))
    require(report.get("complete_build") is True and report.get("stage") == "built_not_installed"
            and report.get("hardware_contacted") is False and report.get("installed") is False
            and report.get("profile_sha256") == profile_sha
            and (commit is None or report.get("source_commit") == commit),
            "monitor1_update_candidate_mismatch")
    release = report.get("runtime_release")
    require((commit is None and release is None) or (isinstance(release, dict)
            and set(release) == {"profile", "public_version"} and release["profile"] == line
            and type(release["public_version"]) is int and str(release["public_version"]) == version),
            "monitor1_update_candidate_mismatch")
    pins = report.get("artifacts")
    require(isinstance(pins, dict) and set(pins) == set(FILES))
    bodies = {}
    for kind in FILES:
        body = private_read(directory, kind, 16 * 1024**2)
        pin = pins[kind]
        check_monitor1_image(body, pin)
        bodies[kind] = body
    pm = report.get("pm_helper")
    require(isinstance(pm, dict) and isinstance(pm.get("sha256"), str) and SHA.fullmatch(pm["sha256"])
            and type(pm.get("bytes")) is int and 0 < pm["bytes"] <= 16 * 1024**2)
    return Bundle(version, pins, bodies, {"size": pm["bytes"], "sha256": pm["sha256"]})


def prepare_target(root, line, release, public, profile, profile_sha, previous):
    """Build the exact local rollback copy needed after this update succeeds.

    The three image pins in the catalog describe blank templates. The pins on
    the wire, in the journal and in future backups must describe the finished
    files, including the two hashes the bridge expects at staging time.
    """
    for role, asset in zip(ROLES, release.templates, strict=True):
        check_monitor1_image(public[role], {"size": asset.size, "sha256": asset.sha256})
    try:
        bodies = personalize(public, line, release.public_version, profile, previous.pm["sha256"])
    except (ValueError, TypeError, KeyError, AttributeError):
        raise FirmwareError("monitor1_update_candidate_mismatch") from None
    pins = {role: {"size": len(body), "sha256": hashlib.sha256(body).hexdigest()}
            for role, body in bodies.items()}
    report = {"complete_build": True, "stage": "built_not_installed", "installed": False,
              "hardware_contacted": False, "source_commit": release.source_commit,
              "profile_sha256": profile_sha, "artifacts": pins,
              "runtime_release": {"profile": line, "public_version": release.public_version},
              "pm_helper": {"sha256": previous.pm["sha256"], "bytes": previous.pm["size"]}}
    destination = root / str(release.public_version)
    if not destination.exists():
        # Stage beside the final version so the directory rename is atomic.
        # Even an interrupted write must never expose a partial rollback set.
        with tempfile.TemporaryDirectory(dir=root) as scratch:
            staging = Path(scratch)
            for name, data in {**bodies, "result.json": json.dumps(report).encode()}.items():
                with os.fdopen(os.open(staging / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
            staging.rename(destination)
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    # An interrupted prior click may have created this directory already.
    # Never replace it or trust it solely on the basis of a version number.
    return pins


def load_plan(root, mac, monitor, release, node, key, public=None):
    """All private reads, personalization and backup IO run off the HA loop."""
    old, new = monitor.version, str(release.public_version)
    require(VERSION.fullmatch(old) and VERSION.fullmatch(new) and int(new) > int(old))
    try:
        root = private_directory(private_directory(root) / mac.lower())
        profile_raw = private_read(root, "profile.json", 16384)
        profile = unique_json(profile_raw)
        require(profile.get("model") == "CGS1" and profile.get("stock_version") == "4.1.8_0287"
                and type(profile.get("co2_type")) is int and profile["co2_type"] == MONITOR1_CO2_TYPES[monitor.profile]
                and mac_normalize(profile.get("api_mac")) == mac and profile.get("node_name") == node
                and secrets.compare_digest(profile.get("api_encryption_key", ""), key),
                "monitor1_update_candidate_mismatch")
        profile_sha = hashlib.sha256(profile_raw).hexdigest()
        previous = read_bundle(root, old, profile_sha, monitor.profile)
        expected = None
        if getattr(release, "templates", ()):
            expected = prepare_target(root, monitor.profile, release, public, profile, profile_sha, previous)
        target = read_bundle(root, new, profile_sha, monitor.profile, release.source_commit)
        require(expected is None or target.pins == expected, "monitor1_update_candidate_mismatch")
        # This route replaces the runtime only. A new stock PM extension would
        # require a separate vendor-side transaction, so refuse it up front.
        require(previous.pm == target.pm, "monitor1_update_pm_helper_changed")
        require(all(previous.pins[k]["sha256"] != target.pins[k]["sha256"]
                    for k in ("bridge-program", "native-program")), "monitor1_update_candidate_mismatch")
        return previous, target
    except FirmwareError:
        raise
    except (OSError, ValueError, TypeError, AttributeError, KeyError, PreparationError):
        raise FirmwareError("monitor1_update_private_bundle_required") from None


def known_boot(value):
    return isinstance(value, str) and BOOT.fullmatch(value) is not None


def check_pair_pins(pair):
    require(isinstance(pair, dict) and set(pair) == set(KINDS)
            and all(isinstance(pin, dict) and isinstance(pin.get("sha256"), str) and SHA.fullmatch(pin["sha256"])
                    for pin in pair.values()))


def native_observation(body, pair, old_boot):
    """Apply the same post-boot evidence rules during installation and later discovery."""
    boot, job = body.get("boot_id"), body.get("nonce")
    require(known_boot(boot) and boot != old_boot and isinstance(job, str) and NONCE.fullmatch(job)
            and job != "0" * 16 and body.get("native_sha256") == pair[KINDS[0]]["sha256"]
            and body.get("guardian_sha256") == pair[KINDS[1]]["sha256"])
    if not native_sample(body, pair, boot, job):
        return None  # The panel or physical sensors can still be warming up.
    return boot, job, tuple(body["guardian_generations"])


def native_advanced(prior, current):
    # Counters from two different sessions say nothing about liveness.
    require(prior[:2] == current[:2])
    return all(value > old for value, old in zip(current[2], prior[2]))


def verify_audit(body, current, *, bridge=None, reserve=None):
    """Join the running ELF and durable pair to the exact private build."""
    def matches(row, pin):
        return (isinstance(row, dict) and row.get("regular_owned_image") is True
                and row.get("hash_verified") is True and type(row.get("bytes")) is int
                and row["bytes"] == pin["size"] and row.get("sha256") == pin["sha256"])

    require(body.get("ok") is True and body.get("read_only") is True and body.get("truncated") is False
            and matches(body.get("bridge"), bridge or current.bridge) and isinstance(body.get("releases"), list))
    pair_id = "-".join(current.pins[k]["sha256"] for k in KINDS)
    rows = [row for row in body["releases"] if isinstance(row, dict) and row.get("release") == pair_id]
    require(len(rows) == 1 and all(matches(rows[0].get(role), current.pins[role + "-program"])
                                    for role in ("native", "guardian")))
    if reserve is not None:
        block, available, inodes = (body.get(key) for key in ("block_bytes", "blocks_available", "inodes_free"))
        require(type(block) is int and 512 <= block <= 65536 and block & (block - 1) == 0
                and type(available) is int and 0 <= available <= 2**40 and type(inodes) is int and inodes >= 16
                and block * available >= sum(pin["size"] for pin in reserve.pins.values()) + 8 * 1024**2,
                "monitor1_update_storage_space")


def returned_job(status, pair):
    """A successful new_session replaces the coordinator and clears this job."""
    exact_artifacts(status, pair)
    job = status.get("job")
    require(isinstance(job, str) and NONCE.fullmatch(job) and job != "0" * 16
            and job == status.get("core_boot_job") and status.get("ok") is True
            and type(status.get("phase")) is int and status["phase"] == 7
            and status.get("native_acquired") is True and status.get("hardware_trial_active") is False
            and status.get("core_return_mode_saved") is True and status.get("core_boot_enabled") is False
            and "last_session_reset_job" not in status, "monitor1_update_pending_review")
    return job


def resumable_job(status, row):
    """Recognize pre-transfer states without replaying an uncertain writer."""
    require(known_boot(row.get("old_boot")), "monitor1_update_pending_review")
    if row["phase"] == WAIT_CAPTURE:
        # We already received a successful reset. Resume the read only,
        # never ask the monitor to retire the same session twice.
        exact_artifacts(status, row["old_pair"])
        job = row.get("original_job")
        require(isinstance(job, str) and NONCE.fullmatch(job) and job != "0" * 16
                and status.get("last_session_reset_job") == job and status.get("job") == ""
                and type(status.get("phase")) is int and status["phase"] == 0
                and status.get("core_boot_enabled") is False and status.get("hardware_trial_active") is False,
                "monitor1_update_pending_review")
        return job
    job = returned_job(status, row["old_pair"])
    error = status.get("board_capture_error")
    # Before 0.3.16 only the PM refusal was recoverable without a journaled
    # nonce. The 0.3.16 display case must have the same saved session, still
    # terminal on the original bridge. RETIRING never qualifies on ACK loss.
    require((row["phase"] == RETIRE and "original_job" not in row and error == PM_ERROR) or
            (row.get("original_job") == job and (row["phase"] == WAIT_PM or
             (row["phase"] in (RETIRE, WAIT_DISPLAY) and error == DISPLAY_ERROR))),
            "monitor1_update_pending_review")
    return job


async def wait_stock_pm(client, entities):
    """Wait for control availability, even when the owner switched PM off."""
    from aioesphomeapi import BinarySensorInfo, BinarySensorState

    keys = [entity.key for entity in entities if isinstance(entity, BinarySensorInfo)
            and entity.object_id == "pm_control_available"]
    require(len(keys) == 1, "monitor1_update_pm_unavailable")
    ready = asyncio.Event()

    def observe(state):
        if isinstance(state, BinarySensorState) and state.key == keys[0]:
            if state.state is True and not state.missing_state:
                ready.set()
            else:
                ready.clear()

    # Subscribe on the installer's private connection. Closing that client
    # removes the subscription and leaves HA's ESPHome stream untouched.
    client.subscribe_states(observe)
    try:
        async with asyncio.timeout(STOCK_TIMEOUT):
            while not ready.is_set():
                await ready.wait()
    except TimeoutError:
        raise FirmwareError("monitor1_update_pm_unavailable") from None


def stock_pending(body):
    """Only a read-only refusal can mean a temporary stock readiness delay."""
    return (body.get("ok") is False and body.get("read_only") is True
            and body.get("error") in (PM_ERROR, DISPLAY_ERROR))


async def inspect_update(client, services):
    # New stock bridges can keep SnowApp on screen during inactive storage.
    # Older bridges only have the strict takeover check. Never fall back
    # after a refusal or timeout on the operation that was actually offered.
    name = INSPECT_UPDATE if INSPECT_UPDATE in services else INSPECT
    return await rpc(client, services, name, {})


async def display_resume(client, services, status, row):
    """Re-admit a stopped, pre-transfer update using read-only bridge evidence.

    In the returned coordinator, v2 only reports the *last* capture error.
    inspect_start requires IDLE and new_session is a writer. A matching
    historical rejection cannot tell HA that it is safe to offer Update.
    A real monitor restart loses the RAM job and preserves disabled autostart.
    Only the explicit pre-transfer checkpoints can use that new idle bridge.
    """
    job = row.get("original_job")
    require(row["phase"] in (WAIT_DISPLAY, WAIT_CAPTURE) and known_boot(row.get("old_boot"))
            and isinstance(job, str) and NONCE.fullmatch(job) and job != "0" * 16, REVIEW)
    if status.get("phase") == 7:
        # Do not prescribe a restart for an unrelated job or an unknown ACK.
        require(row["phase"] == WAIT_DISPLAY and resumable_job(status, row) == job, REVIEW)
        raise FirmwareError(RESTART_MONITOR)

    # A successful session reset is still valid on the original boot. A
    # freshly started bridge has no reset receipt, enabled core or staged
    # bytes. Its top-level 'ok' starts false until the first writer runs.
    restarted = "last_session_reset_job" not in status
    if restarted:
        exact_artifacts(status, row["old_pair"])
        require(type(status.get("phase")) is int and status["phase"] == 0 and status.get("job") == ""
                and status.get("core_boot_job") == "" and status.get("core_boot_enabled") is False
                and type(status.get("core_boot_state")) is int and status["core_boot_state"] == 0
                and status.get("hardware_trial_active") is False and status.get("native_acquired") is False
                and status.get("core_reboot_requested") is False and "staged_release_save" not in status
                and all(type(item.get("offset")) is int and item["offset"] == 0 and item.get("verified") is False
                        for item in status["artifacts"]), REVIEW)
    else:
        require(row["phase"] == WAIT_CAPTURE and resumable_job(status, row) == job, REVIEW)

    # This is the only fresh display observation on these deployed builds.
    # Discovery never resets a session, signals a process or starts OTA.
    require(INSPECT in services, REVIEW)
    capture = await inspect_update(client, services)
    if stock_pending(capture):
        raise FirmwareError(DISPLAY_PENDING if capture["error"] == DISPLAY_ERROR
                            else "monitor1_update_pm_unavailable")
    boot = capture.get("boot_id")
    require(capture.get("ok") is True and capture.get("read_only") is True
            and capture.get("process_signals_exposed") is False
            and capture.get("network_mutations_exposed") is False
            and capture.get("bridge_sha256") == row["old_bridge"] and known_boot(boot)
            and (boot != row["old_boot"] if restarted else boot == row["old_boot"]), REVIEW)
    return boot


class DeviceUpgrade:
    """One authenticated replacement and one Linux reboot. All retries are reads."""

    def __init__(self, host, port, mac, node, key, project, *, factory=None,
                 upload=upload_monitor1_bridge, clock=time.monotonic, sleep=asyncio.sleep):
        if factory is None:
            from aioesphomeapi import APIClient
            factory = APIClient
        self.host, self.port, self.mac, self.node, self.key, self.project = host, port, mac, node, key, project
        self.factory, self.upload, self.clock, self.sleep = factory, upload, clock, sleep
        self.original_boot = None
        self.original_full = False
        self.original_job = None
        self._reboot_client = None

    @asynccontextmanager
    async def connect(self, *, wait_pm=False):
        client = self.factory(self.host, self.port, password=None, noise_psk=self.key,
                              client_info="Anything to ESPHome Monitor 1 update")
        try:
            await asyncio.wait_for(client.connect(login=True, log_errors=False), 10)
            info = await asyncio.wait_for(client.device_info(), 10)
            require(mac_normalize(info.mac_address) == self.mac and info.name == self.node
                    and info.project_name == self.project, "monitor1_update_identity_changed")
            entities, listed = await asyncio.wait_for(client.list_entities_services(), 10)
            if wait_pm:
                await wait_stock_pm(client, entities)
            yield client, info, listed, services_named(listed, SERVICES)
        finally:
            try:
                # Linux may already be shutting down. Close this one socket
                # locally after REBOOT instead of depending on a disconnect
                # reply. Only live evidence on a different boot proves success.
                if self._reboot_client is client:
                    self._reboot_client = None
                    await client.disconnect(force=True)
                else:
                    await asyncio.wait_for(client.disconnect(), 5)
            except Exception:
                raise FirmwareError("monitor1_update_disconnect_unverified") from None

    async def observe(self, check, duration):
        """Reconnect only to observe. A contradictory identity stops the job."""
        deadline = self.clock() + duration
        while self.clock() < deadline:
            try:
                async with self.connect() as connected:
                    value = await check(*connected)
                    if value is not None:
                        return value
            except FirmwareError:
                raise
            except (OSError, TimeoutError):
                pass
            except Exception as error:
                # The actual SDK wraps connection failures in APIConnectionError.
                from aioesphomeapi import APIConnectionError
                if not isinstance(error, APIConnectionError):
                    raise
            await self.sleep(2)
        raise FirmwareError("monitor1_update_reconnect_unverified")

    async def request_return(self, previous, consume):
        async with self.connect() as (client, info, _, services):
            require(info.project_version == previous.version)
            if NATIVE not in services:
                require({STATE, INSPECT, AUDIT} <= set(services))
                return None, None
            require(RETURN in services)
            body = await rpc(client, services, NATIVE, {})
            boot, job = body.get("boot_id"), body.get("nonce")
            require(known_boot(boot) and isinstance(job, str) and NONCE.fullmatch(job) and job != "0" * 16
                    and native_sample(body, previous.pair, boot, job), "monitor1_update_original_not_ready")
            self.original_boot, self.original_full, self.original_job = boot, True, job
            await consume("return_to_stock")
            # This status-only API may close its connection while yielding the
            # display. The following reads must prove the exact guardian return.
            try:
                await asyncio.wait_for(client.execute_service(services[RETURN], {}, return_response=True, timeout=12), 14)
            except Exception:
                pass
            return boot, job

    async def inspect(self, client, services, *, recovery=False):
        """Only poll explicit, read-only readiness refusals on the same connection."""
        for attempt in range(DISPLAY_CHECKS):
            body = (await rpc(client, services, INSPECT, {}) if recovery
                    else await inspect_update(client, services))
            if not stock_pending(body) or attempt == DISPLAY_CHECKS - 1:
                return body
            await self.sleep(2)

    async def retire(self, client, services, previous, target, job, consume):
        """Wait for the running bridge to admit retiring its returned session.

        Production v2 exposes inspect_start only when already idle. Its
        new_session handler first captures stock, then replaces the in-memory
        session. Only a matched refusal before that replacement can continue.
        A timeout, changed job, or unrecognised result leaves RETIRING fenced.
        """
        for attempt in range(DISPLAY_CHECKS):
            if attempt:
                await self.sleep(2)
                verify_audit(await rpc(client, services, AUDIT, {}), previous, reserve=target)
                status = await rpc(client, services, STATE, {})
                require(returned_job(status, previous.pair) == job
                        and status.get("board_capture_error") == DISPLAY_ERROR,
                        "monitor1_update_pending_review")
            await consume(RETIRING)
            response = await rpc(client, services, RESET, {"previous_job": job})
            require(response.get("previous_job") == job)
            if response.get("ok") is True:
                require(response.get("programs_and_evidence_preserved") is True)
                return
            require(response.get("ok") is False and response.get("error") == "fresh_fixed_stock_required")
            status = await rpc(client, services, STATE, {})
            require(returned_job(status, previous.pair) == job)
            if status.get("board_capture_error") == PM_ERROR:
                await consume(WAIT_PM)
                raise FirmwareError("monitor1_update_pm_unavailable")
            require(status.get("board_capture_error") == DISPLAY_ERROR
                    and response.get("hardware_or_network_mutations") is False
                    and response.get("programs_and_evidence_preserved") is True)
            await consume(WAIT_DISPLAY)
        raise FirmwareError(RESTART_MONITOR)

    async def original_bridge(self, previous, target, consume, resume=None):
        if resume is None:
            boot, job = await self.request_return(previous, consume)
        else:
            # A new administrator click must still match both complete builds.
            # Do not send return_to_stock again, even if the device changed.
            require(resume.get("old_bridge") == previous.bridge["sha256"]
                    and resume.get("target_bridge") == target.bridge["sha256"]
                    and resume.get("old_pair") == previous.pair and resume.get("target_pair") == target.pair,
                    "monitor1_update_candidate_mismatch")
            if resume["phase"] in (WAIT_DISPLAY, WAIT_CAPTURE):
                # On an explicit admin click, prove the current boot and both
                # saved images afresh. Never replay the old nonce on a new
                # boot. Record the observed boot as the lower bound for the
                # final, separate reboot into the new native pair.
                async with self.connect(wait_pm=True) as (client, info, _, services):
                    require(info.project_version == previous.version and {STATE, INSPECT, AUDIT} <= set(services)
                            and NATIVE not in services, REVIEW)
                    verify_audit(await rpc(client, services, AUDIT, {}), previous, reserve=target)
                    boot = await display_resume(client, services, await rpc(client, services, STATE, {}), resume)
                    self.original_boot, self.original_full = boot, True
                    self.original_job = resume["original_job"] if boot == resume["old_boot"] else None
                    return boot
            async with self.connect() as (client, info, _, services):
                require(info.project_version == previous.version and STATE in services and NATIVE not in services,
                        "monitor1_update_pending_review")
                job = resumable_job(await rpc(client, services, STATE, {}), resume)
            boot = resume["old_boot"]
            self.original_boot, self.original_full, self.original_job = boot, True, job

        async def returned(client, info, _, services):
            if info.project_version != previous.version or NATIVE in services:
                return None
            require({STATE, INSPECT, AUDIT} <= set(services))
            status = await rpc(client, services, STATE, {})
            phase = status.get("phase")
            if job is not None:
                if type(phase) is not int or phase != 7 or status.get("core_return_mode_saved") is not True:
                    return None
                actual = resumable_job(status, resume) if resume else returned_job(status, previous.pair)
                require(actual == job and RESET in services)
            else:
                exact_artifacts(status, previous.pair)
                require(type(phase) is int and phase == 0 and status.get("job") == "")
            require(status.get("core_boot_enabled") is False)
            verify_audit(await rpc(client, services, AUDIT, {}), previous, reserve=target)
            return True

        await self.observe(returned, STOCK_TIMEOUT)
        if job is not None and resume is None:
            # A restart during this read-only wait can resume with the exact
            # returned nonce. It never grants permission to repeat a writer.
            await consume(WAIT_PM)
        async with self.connect(wait_pm=True) as connected:
            # The first PM sample may take several seconds. Re-read the job,
            # bridge, saved pair and free space after waiting, before reset.
            require(await returned(*connected))
            client, _, _, services = connected
            if job is not None:
                await self.retire(client, services, previous, target, job, consume)
            capture = await self.inspect(client, services)
            if stock_pending(capture):
                if job is not None:
                    await consume(WAIT_CAPTURE)
                if capture["error"] == DISPLAY_ERROR:
                    raise FirmwareError(DISPLAY_PENDING)
                raise FirmwareError("monitor1_update_pm_unavailable")
            current_boot = capture.get("boot_id")
            require(capture.get("ok") is True and capture.get("read_only") is True
                    and capture.get("bridge_sha256") == previous.bridge["sha256"] and known_boot(current_boot)
                    and (boot is None or current_boot == boot))
            verify_audit(await rpc(client, services, AUDIT, {}), previous, reserve=target)
            self.original_boot, self.original_full = current_boot, job is not None
            return current_boot

    async def replace(self, bundle, progress):
        try:
            await self.upload(self.host, bundle.bodies["bridge-program"], bundle.bridge, self.key, progress)
        except FirmwareError:
            # The sender cannot distinguish a committed ELF from a lost final
            # frame. Only an exact read of the resulting bridge may advance it.
            pass

    async def activate(self, client, services, bundle, boot, consume, *, recovery=False):
        await consume("restore_enable" if recovery else "enable_pair")
        enabled = await rpc(client, services, ENABLE, {"enabled": True})
        require(enabled.get("ok") is True and enabled.get("enabled") is True)
        status = await rpc(client, services, STATE, {})
        exact_artifacts(status, bundle.pair)
        require(status.get("core_boot_enabled") is True and status.get("job") == "")
        await consume("restore_reboot" if recovery else "reboot")
        self._reboot_client = client
        try:
            await rpc(client, services, REBOOT, {"expected_boot_id": boot})
        except Exception:
            pass  # Linux can restart before the final response arrives.

    async def run(self, previous, target, consume, progress, *, resume=None):
        old_boot = await self.original_bridge(previous, target, consume, resume)
        await consume("replace_bridge")
        await self.replace(target, progress)

        async def new_bridge(client, info, _, services):
            if info.project_version == previous.version:
                return None
            require(info.project_version == target.version and {INSPECT, SAVE_SERVICE, AUDIT, ENABLE, REBOOT} <= set(services)
                    and NATIVE not in services)
            capture = await self.inspect(client, services)
            if stock_pending(capture):
                return None
            require(capture.get("ok") is True and capture.get("read_only") is True
                    and capture.get("boot_id") == old_boot and capture.get("bridge_sha256") == target.bridge["sha256"])
            return True

        await self.observe(new_bridge, 90)
        async with self.connect() as connected:
            require(await new_bridge(*connected))
            client, _, listed, services = connected
            await consume("save_pair")
            # The shared USB uploader filters its service list to the trial
            # contract. Keep the OTA capability on this same authenticated
            # connection for both checks, including the one after streaming.
            async def check_stock(client, _upload_services):
                return await self.inspect(client, services)

            await save_update_pair(client, listed, target.pair, target.bridge["sha256"], old_boot,
                                   secrets.token_hex(8), {kind: target.bodies[kind] for kind in KINDS},
                                   inspect=check_stock)
            verify_audit(await rpc(client, services, AUDIT, {}), target)
            await self.activate(client, services, target, old_boot, consume)
        await self.verify_native(target, old_boot)

    async def verify_native(self, target, old_boot):
        await self.verify_native_pair(target.version, target.pair, old_boot)

    async def verify_native_pair(self, version, pair, old_boot, *, duration=300):
        prior = None

        async def healthy(client, info, _, services):
            nonlocal prior
            require(info.project_version == version)
            if NATIVE not in services:
                return None
            current = native_observation(await rpc(client, services, NATIVE, {}), pair, old_boot)
            if current is None:
                return None
            if prior is None:
                prior = current
                return None
            return True if native_advanced(prior, current) else None

        await self.observe(healthy, duration)

    async def restore(self, previous, target, consume):
        """Recover once, only through an exactly identified idle stock bridge.

        A missing responder or an active native session is not permission to
        transmit. The previous private bundle remains available for USB.
        """
        async with self.connect() as (client, info, _, services):
            version = info.project_version
            require(version in (previous.version, target.version) and NATIVE not in services
                    and {STATE, INSPECT, AUDIT} <= set(services))
            current = previous if version == previous.version else target
            body = await self.inspect(client, services, recovery=True)
            boot = body.get("boot_id")
            require(body.get("ok") is True and body.get("read_only") is True and known_boot(boot)
                    and body.get("bridge_sha256") == current.bridge["sha256"])
            verify_audit(await rpc(client, services, AUDIT, {}), previous, bridge=current.bridge,
                         reserve=previous if current is target else None)
        if current is target:
            await consume("restore_bridge")
            await self.replace(previous, lambda _: None)

        async def old_again(client, info, _, services):
            if info.project_version != previous.version:
                return None
            require(NATIVE not in services and {STATE, INSPECT, AUDIT} <= set(services))
            body = await self.inspect(client, services, recovery=True)
            if stock_pending(body):
                return None
            require(body.get("ok") is True and body.get("read_only") is True and body.get("boot_id") == boot
                    and body.get("bridge_sha256") == previous.bridge["sha256"])
            verify_audit(await rpc(client, services, AUDIT, {}), previous)
            return True

        await self.observe(old_again, 90)
        if self.original_full:
            async with self.connect() as connected:
                require(await old_again(*connected))
                client, _, _, services = connected
                require({ENABLE, REBOOT} <= set(services))
                await self.activate(client, services, previous, boot, consume, recovery=True)
            await self.verify_native(previous, boot)


class Monitor1Installer:
    def __init__(self, hass):
        self.hass = hass
        self.root = Path(hass.config.path(".storage", "qingping_esphome_monitor1_updates"))
        self.store = Store(hass, 1, "qingping_esphome.monitor1_updates", private=True, atomic_writes=True)
        self.lock = asyncio.Lock()
        # A verified data tag is immutable. Reuse its public metadata across
        # inventory ticks, never the readiness result for a physical monitor.
        self._prior_releases = {}

    def candidate_present(self, mac, monitor, release):
        # This is a bounded availability hint. Every byte is rehashed before
        # install. No routine inventory reads credentials or contacts a device.
        path = self.root / mac.lower()
        # Shared releases materialize the target only after an admin click.
        # Legacy in-flight installations still need their exact local target.
        versions = (monitor.version,) if release.templates else (monitor.version, str(release.public_version))
        return (path / "profile.json").is_file() and all(
            (path / version / name).is_file() for version in versions
            for name in (*FILES, "result.json"))

    @staticmethod
    def before_transfer(row, monitor, release):
        # A later catalog entry does not inherit an interrupted attempt.
        return (row.get("phase") in BEFORE_TRANSFER and row.get("old_version") == monitor.version
                and row.get("target_version") == str(release.public_version))

    async def _original_release(self, profile, version):
        """Resolve the journal's target after the public catalog moves on.

        Older HA journals already pin the three artifact hashes, but do not
        carry the source commit. Obtain it from the same immutable public
        tag as a fresh install. Only the profile and version leave HA.
        """
        tag = firmware_tag(profile, version)
        if tag not in self._prior_releases:
            url = f"https://raw.githubusercontent.com/{REPOSITORY}/{tag}/release.json"
            metadata = json.loads(await download_public(self.hass, url, MAX_INDEX_BYTES))
            previous = Monitor1Release.parse(profile, metadata)
            require(previous.public_version == version, REVIEW)
            self._prior_releases[tag] = previous
        return self._prior_releases[tag]

    async def _confirm_reboot(self, mac, monitor, row, lookup):
        """Recover only the host receipt, using HA's existing encrypted connection.

        A version alone could also identify the stock bridge before the
        native runtime has taken over. Do not start a second connection,
        issue a writer or repeat a reboot while checking the two live samples.
        """
        old_boot, pair = row.get("old_boot"), row.get("target_pair")
        require(known_boot(old_boot))
        check_pair_pins(pair)
        entry = lookup(monitor)
        runtime = entry.runtime_data
        client = runtime.client

        async def sample():
            services = services_named(runtime.services.values(), {STATE, NATIVE})
            if NATIVE not in services or STATE in services:
                return None
            body = await rpc(client, services, NATIVE, {})
            return native_observation(body, pair, old_boot)

        def still_connected():
            return (lookup(monitor) is entry and entry.runtime_data is runtime and runtime.client is client)

        prior = await sample()
        if prior is None:
            return False
        await asyncio.sleep(2)
        if not still_connected():
            return False
        current = await sample()
        if current is None or not native_advanced(prior, current) or self.lock.locked():
            return False
        # Installation and manual reconciliation share this lock. Take it
        # only for the local compare-and-save, never across the network wait.
        async with self.lock:
            ledger = await self.store.async_load() or {}
            if ledger.get(mac) != row or not still_connected():
                return False
            await self.store.async_save({**ledger, mac: {**row, "phase": "verified"}})
            return True

    async def status(self, mac, monitor, release, *, lookup=None):
        ledger = await self.store.async_load() or {}
        row = ledger.get(mac, {})
        phase = row.get("phase")
        pending = phase not in (None, "verified", "restored")
        old = row.get("old_version") if pending else None
        target = row.get("target_version")
        # The catalog can advance (or be offline) before HA sees the new
        # runtime. Pending receipt verification needs neither a newer offer
        # nor the local build files. Keep Install locked until it succeeds.
        if monitor and phase == "reboot" and target == monitor.version:
            try:
                if lookup is None or self.lock.locked() or not await self._confirm_reboot(mac, monitor, row, lookup):
                    return False, target, WAIT_NATIVE, release
            except FirmwareError:
                return False, target, REVIEW, release
            except Exception:
                # A disconnected or still-starting API can be checked again
                # by the next inventory tick without replaying a mutation.
                return False, target, WAIT_NATIVE, release
            phase, pending, old = "verified", False, None
        # Only a known pre-transfer interruption can resume. Updating the
        # catalog must neither strand that attempt nor retarget it to newer
        # bytes. A writer with an uncertain outcome still needs reconciliation.
        if (monitor and release and phase in BEFORE_TRANSFER and old == monitor.version
                and isinstance(target, str) and VERSION.fullmatch(target)
                and int(old) < int(target) < release.public_version):
            try:
                release = await self._original_release(monitor.profile, int(target))
            except ValueError:
                # No guessing from a local directory if the tag is unreadable.
                return False, old, REVIEW, release
        if not (monitor and release and int(monitor.version) < release.public_version and encryption_available()
                and (not pending or self.before_transfer(row, monitor, release))
                and not (phase == "restored" and row.get("target_version") == str(release.public_version))
                and await self.hass.async_add_executor_job(self.candidate_present, mac, monitor, release)):
            return False, old, None, release
        if pending:
            if lookup is None:
                return False, old, None, release
            # Only an interrupted pre-transfer job needs this read. Reuse
            # HA's existing connection for the button hint. Never subscribe,
            # reset, clear the ledger or open a second connection on discovery.
            try:
                runtime = lookup(monitor).runtime_data
                services = services_named(runtime.services.values(), {STATE, INSPECT, INSPECT_UPDATE, NATIVE})
                if STATE not in services or NATIVE in services:
                    return False, old, None, release
                status = await rpc(runtime.client, services, STATE, {})
                if phase in (WAIT_DISPLAY, WAIT_CAPTURE):
                    await display_resume(runtime.client, services, status, row)
                else:
                    resumable_job(status, row)
            except FirmwareError as error:
                return False, old, str(error), release
            except Exception:
                return False, old, None, release
        return True, old, None, release

    def device(self, mac, monitor, esphome):
        runtime = esphome.runtime_data
        node = runtime.device_info.name
        key = esphome.data.get("noise_psk")
        host = private_ipv4(runtime.client.connected_address)
        port = esphome.data.get("port", 6053)
        require(type(port) is int and 0 < port <= 65535 and isinstance(key, str) and len(key) == 44)
        decoded = base64.b64decode(key, validate=True)
        require(len(decoded) == 32 and any(decoded))
        return DeviceUpgrade(host, port, mac, node, key, "ivaschru.qingping_" + monitor.profile.replace("-", "_"))

    async def reconcile(self, mac, monitor, esphome):
        """Resolve a lost host receipt from the live pair, with no device write."""
        if self.lock.locked():
            return False
        async with self.lock:
            ledger = await self.store.async_load() or {}
            row = ledger.get(mac, {})
            phase = row.get("phase")
            if phase in (None, "verified", "restored"):
                return False
            if phase in (WAIT_DISPLAY, WAIT_CAPTURE) and STATE in services_named(
                    esphome.runtime_data.services.values(), {STATE}):
                # A manual catalog refresh also calls reconcile. While the
                # stock API is present, there is no native install receipt
                # to poll for. Let the entity's normal read-only check run.
                return False
            if phase == "reboot" and row.get("target_version") == monitor.version:
                old_boot, pair, result = row.get("old_boot"), row.get("target_pair"), "verified"
                require(known_boot(old_boot))
            elif row.get("old_version") == monitor.version:
                # The exact original native runtime can be healthy on the
                # same boot if the first mutation was never received.
                old_boot, pair, result = None, row.get("old_pair"), "restored"
            else:
                return False
            check_pair_pins(pair)
            await self.device(mac, monitor, esphome).verify_native_pair(monitor.version, pair, old_boot, duration=15)
            await self.store.async_save({**ledger, mac: {**row, "phase": result}})
            return True

    async def install(self, mac, monitor, release, esphome, progress):
        require(not self.lock.locked(), "monitor1_update_busy")
        require(encryption_available(), "ota_encryption_required")
        async with self.lock:
            ledger = await self.store.async_load()
            if ledger is None:
                ledger = {}
            require(isinstance(ledger, dict) and all(isinstance(v, dict) for v in ledger.values()))
            prior = ledger.get(mac, {})
            resume = prior if self.before_transfer(prior, monitor, release) else None
            require(resume is not None or not prior or prior.get("phase") == "verified" or
                    (prior.get("phase") == "restored" and prior.get("target_version") != str(release.public_version)),
                    "monitor1_update_pending_review")
            device = self.device(mac, monitor, esphome)
            # These URLs are bound to the public hardware tag. No profile
            # bytes, addresses or keys are sent to the package host.
            public = {}
            if getattr(release, "templates", ()):
                for role, asset in zip(ROLES, release.templates, strict=True):
                    public[role] = await fetch_asset(self.hass, asset)
            previous, target = await self.hass.async_add_executor_job(
                load_plan, self.root, mac, monitor, release, device.node, device.key, public)

            async def consume(phase):
                # Persist the exact phase before each irreversible request.
                # HA reload/cancellation cannot turn an ambiguous ACK into a replay.
                ledger[mac] = {"old_version": previous.version, "target_version": target.version,
                               "old_bridge": previous.bridge["sha256"], "target_bridge": target.bridge["sha256"],
                               "old_boot": device.original_boot, "old_pair": previous.pair, "target_pair": target.pair,
                               "original_job": device.original_job, "phase": phase}
                await self.store.async_save(ledger)

            try:
                await device.run(previous, target, consume, progress, resume=resume)
            except Exception as error:
                phase = ledger.get(mac, {}).get("phase")
                # An interrupted observation just after REBOOT must not race
                # a healthy boot with a rollback. Keep the existing recovery
                # path for a full startup timeout on a proven idle bridge.
                if phase in {"replace_bridge", "save_pair", "enable_pair"} or (
                        phase == "reboot" and str(error) == "monitor1_update_reconnect_unverified"):
                    try:
                        await device.restore(previous, target, consume)
                    except Exception:
                        raise FirmwareError("monitor1_update_recovery_required") from None
                    await consume("restored")
                    raise FirmwareError("monitor1_update_previous_restored") from None
                if isinstance(error, FirmwareError):
                    raise
                raise FirmwareError("monitor1_update_unverified") from None
            await consume("verified")

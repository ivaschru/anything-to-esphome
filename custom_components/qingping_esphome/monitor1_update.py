"""Monitor 1 release notices and installation of prepared private bundles."""
from dataclasses import dataclass
from datetime import timedelta
import asyncio
import re

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity, UpdateEntityFeature
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval

from .firmware_catalog import FirmwareError, MONITOR1_CO2_TYPES, Monitor1Release
from .image import mac_normalize

PROJECTS = {f"ivaschru.qingping_{profile.replace('-', '_')}": profile for profile in MONITOR1_CO2_TYPES}


@dataclass(frozen=True)
class ConnectedMonitor:
    profile: str
    version: str


def connected_monitors(hass):
    """Use ESPHome's cached identity and project metadata on its existing connection."""
    seen, ambiguous = set(), set()
    monitors = {}
    for entry in hass.config_entries.async_entries("esphome"):
        runtime = getattr(entry, "runtime_data", None)
        if runtime is None or not runtime.available or runtime.device_info is None:
            continue
        info = runtime.device_info
        try:
            mac = mac_normalize(info.mac_address)
            if mac != mac_normalize(entry.unique_id):
                continue
        except (AttributeError, TypeError, ValueError):
            continue
        if mac in seen:
            ambiguous.add(mac)
        seen.add(mac)
        profile = PROJECTS.get(info.project_name)
        version = info.project_version
        if (profile and entry.data.get("noise_psk") and isinstance(version, str)
                and re.fullmatch(r"[1-9][0-9]{0,15}", version) and int(version) < 2**53):
            # Keep the originating entry with this observation. Connections
            # (including a Wi-Fi MAC) are unique only within a config entry.
            monitors[mac] = ConnectedMonitor(profile, version), entry
    return {mac: monitor for mac, monitor in monitors.items() if mac not in ambiguous}


def _bind_device(hass, owner, entity, device):
    """Keep the original update entity and retire its old MAC-only shell."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("update", owner.domain, entity.unique_id)
    previous = registry.async_get(entity_id) if entity_id else None
    if previous is not None and previous.config_entry_id != owner.entry_id:
        # A second installer entry cannot migrate the first one's entity.
        return False

    # HA accepts an existing device_entry on a helper entity. Passing
    # DeviceInfo here would create a second device under the installer even
    # with the exact same MAC. Retain the updater's own platform and ACL.
    entity.device_entry = device
    if previous is None or previous.device_id == device.id:
        return True

    # Move first, even if disabled or renamed. Removing the device first
    # would delete its entities, losing customizations and history continuity.
    registry.async_update_entity(entity_id, device_id=device.id)
    if previous.device_id is None:
        return True
    devices = dr.async_get(hass)
    connection = (dr.CONNECTION_NETWORK_MAC, dr.format_mac(entity.mac))
    old = devices.async_get_device_by_connection(connection, owner.entry_id)
    if (old is not None and old.id == previous.device_id
            and old.connections == {connection} and not old.identifiers
            and not er.async_entries_for_device(registry, old.id, include_disabled_entities=True)
            and not dr.async_entries_for_parent_device(devices, old.id)
            and not any(other.via_device_id == old.id for other in
                        dr.async_entries_for_config_entry(devices, owner.entry_id))):
        devices.async_remove_device(old.id)
    return True


def track_monitor1_updates(hass, entry, coordinator, async_add_entities, installer=None):
    entities = {}

    @callback
    def reconcile(_now=None):
        missing = set(entities)
        new = []
        for mac, (monitor, source) in connected_monitors(hass).items():
            # ESPHome can publish its metadata before it registers the main
            # device. Wait for the next inventory tick instead of inventing one.
            device = dr.async_get(hass).async_get_device_by_connection(
                (dr.CONNECTION_NETWORK_MAC, dr.format_mac(mac)), source.entry_id)
            if device is None:
                continue
            entity = entities.get(mac)
            if entity is None:
                entity = Monitor1FirmwareUpdate(coordinator, mac, monitor, installer)
            # ESPHome may have been removed and re-added for the same
            # monitor. Rebind the existing entity without a second offer.
            if entity.device_entry is None or entity.device_entry.id != device.id:
                if not _bind_device(hass, entry, entity, device):
                    continue
            if mac in missing:
                missing.remove(mac)
                entity.observe(monitor)
            else:
                entities[mac] = entity
                new.append(entity)
        for mac in missing:
            entities[mac].observe(None)
        if new:
            async_add_entities(new)

    # Inventory and registry binding use cached device data. A pending
    # pre-transfer check may read status over HA's existing connection.
    entry.async_on_unload(async_track_time_interval(hass, reconcile, timedelta(minutes=1)))
    reconcile()


class Monitor1FirmwareUpdate(UpdateEntity):
    _attr_has_entity_name = True
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_translation_key = "firmware"
    _attr_title = "Qingping Air Monitor 1"
    _attr_should_poll = False
    _attr_supported_features = UpdateEntityFeature.RELEASE_NOTES

    def __init__(self, coordinator, mac, monitor, installer=None):
        self.coordinator = coordinator
        self.mac, self.installer = mac, installer
        self._attr_unique_id = f"qingping_esphome_{mac.lower()}_monitor1_firmware"
        self._monitor = monitor
        self._listening = False
        self._prepared = None
        self._pending_version = None
        self._active_version = None
        self._active_release = None
        self._install_task = None
        self._check = None
        self._refresh()

    @property
    def release(self):
        if self._active_release is not None:
            return self._active_release
        if self._monitor is None:
            return None
        release = (self.coordinator.data or {}).get(self._monitor.profile)
        return release if isinstance(release, Monitor1Release) else None

    def _refresh(self):
        self._attr_available = self._monitor is not None or self._active_version is not None
        if self._active_version or self._pending_version:
            self._attr_installed_version = self._active_version or self._pending_version
        elif self._monitor is not None:
            self._attr_installed_version = self._monitor.version
        release = self.release
        self._attr_latest_version = str(release.public_version) if release else None
        self._attr_release_url = release.release_url if release else None
        prepared = self._prepared == (self._monitor, release) and release is not None
        self._attr_supported_features = UpdateEntityFeature.RELEASE_NOTES
        if prepared:
            self._attr_supported_features |= UpdateEntityFeature.INSTALL | UpdateEntityFeature.PROGRESS
        self._attr_release_summary = (
            "Select Install to recheck the monitor and continue the interrupted update."
            if prepared and self._pending_version else
            "A previous installation needs review." if self._pending_version else
            "Private firmware is prepared for installation." if prepared else
            "A private build is required for this Monitor 1 source release." if release else None)

    @callback
    def observe(self, monitor):
        if monitor != self._monitor:
            self._monitor = monitor
            self._changed()
        self._schedule_check()

    @callback
    def _changed(self):
        self._refresh()
        if self._listening:
            self.async_write_ha_state()
            self._schedule_check()

    @callback
    def _schedule_check(self):
        if self.installer and self._listening and not self._active_version and (self._check is None or self._check.done()):
            self._check = self.hass.async_create_task(self._check_candidate())

    async def _check_candidate(self):
        observed = self._monitor, self.release
        try:
            ready, pending = await self.installer.status(self.mac, *observed, lookup=self._esphome_entry)
        except Exception:
            ready, pending = False, self._pending_version
        if self._listening and not self._active_version and observed == (self._monitor, self.release):
            self._prepared = observed if ready else None
            self._pending_version = pending
            self._refresh()
            self.async_write_ha_state()

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.async_add_listener(self._changed))
        self._listening = True
        self._refresh()
        self._schedule_check()

    async def async_will_remove_from_hass(self):
        # The inventory can still observe this device if the entity alone was
        # disabled. Stop publishing state when HA removes the entity.
        self._listening = False
        if self._check is not None:
            self._check.cancel()
        if self._install_task is not None and self._install_task is not asyncio.current_task():
            self._install_task.cancel()
        await super().async_will_remove_from_hass()

    async def async_update(self):
        await self.coordinator.async_request_refresh()
        if self.installer and self._pending_version and not self._prepared and self._monitor and not self._active_version:
            esphome = self._esphome_entry(self._monitor)
            try:
                if await self.installer.reconcile(self.mac, self._monitor, esphome):
                    self._pending_version = None
                    self._changed()
            except Exception:
                raise HomeAssistantError("The installed Monitor 1 version could not be confirmed") from None

    def version_is_newer(self, latest_version, installed_version):
        return int(latest_version) > int(installed_version)

    def _esphome_entry(self, monitor):
        candidates = []
        for entry in self.hass.config_entries.async_entries("esphome"):
            try:
                if mac_normalize(entry.unique_id) == self.mac:
                    candidates.append(entry)
            except ValueError:
                continue
        if len(candidates) != 1 or connected_monitors(self.hass).get(self.mac) != (monitor, candidates[0]):
            raise HomeAssistantError("The connected Monitor 1 identity changed")
        return candidates[0]

    async def async_install(self, version, backup, **kwargs):
        user_id = self._context.user_id if self._context else None
        user = await self.hass.auth.async_get_user(user_id) if user_id else None
        if user is None or not user.is_admin:
            raise HomeAssistantError(translation_domain="qingping_esphome", translation_key="firmware_admin_required")
        monitor, release = self._monitor, self.release
        if (backup or release is None or not self.installer or self._prepared != (monitor, release)
                or version not in (None, str(release.public_version)) or self._active_version):
            raise HomeAssistantError(translation_domain="qingping_esphome", translation_key="monitor1_update_private_bundle_required")
        esphome = self._esphome_entry(monitor)
        self._active_version = monitor.version
        self._active_release = release
        self._install_task = asyncio.current_task()
        self._attr_in_progress = True
        self._attr_update_percentage = None
        self._changed()

        @callback
        def progress(fraction):
            self._attr_update_percentage = min(80, int(80 * fraction))
            if self._listening:
                self.async_write_ha_state()

        try:
            await self.installer.install(self.mac, monitor, release, esphome, progress)
            self._pending_version = None
            self._monitor = ConnectedMonitor(monitor.profile, str(release.public_version))
        except FirmwareError as error:
            raise HomeAssistantError(translation_domain="qingping_esphome", translation_key=str(error)) from None
        except Exception:
            raise HomeAssistantError(translation_domain="qingping_esphome", translation_key="monitor1_update_unverified") from None
        finally:
            self._active_version = None
            self._active_release = None
            self._install_task = None
            self._prepared = None
            self._attr_in_progress = False
            self._attr_update_percentage = None
            self._changed()

    async def async_release_notes(self):
        release = self.release
        if release is None:
            return ""
        return ("Build the exact source revision with the monitor's private profile and stock Qt files.\n\n"
                f"[Monitor 1 source kit]({release.release_url})")

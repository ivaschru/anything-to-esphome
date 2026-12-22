"""Standard HA firmware entities, linked to the existing physical ESPHome device."""
from datetime import timedelta
import re

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity, UpdateEntityFeature
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .firmware_catalog import FirmwareError, device_release_profile
from .firmware_device import bind_device, esphome_device, lite_sources
from .firmware_update import fetch_catalog, pending, private_values
from .monitor1_update import track_monitor1_updates
from .monitor1_install import Monitor1Installer
from .native_ota import encryption_available

DOMAIN = "qingping_esphome"
PARALLEL_UPDATES = 0  # The updater owns its explicit fleet-wide install lock.


class CatalogCoordinator(DataUpdateCoordinator):
    def __init__(self, hass):
        import logging
        super().__init__(hass, logging.getLogger(__name__), name="Qingping firmware releases",
                         update_interval=timedelta(hours=6))

    async def _async_update_data(self):
        try:
            return await fetch_catalog(self.hass, include_monitor1=True)
        except FirmwareError:
            raise UpdateFailed("Could not check Qingping firmware releases") from None


async def async_setup_entry(hass, entry, async_add_entities):
    manager = hass.data[DOMAIN]
    coordinator = CatalogCoordinator(hass)
    manager.firmware_catalog = coordinator
    # An absent first public index or network outage must not unload the local
    # installer. Entities keep installed versions; latest remains unknown.
    await coordinator.async_refresh()
    added = {}

    @callback
    def add_verified(_now=None):
        entities = []
        sources = lite_sources(hass)
        for mac, record in manager.records.items():
            if (record.get("outcome") not in {"native_verified", "auto_adopted"}
                    or device_release_profile(record) not in {"lite", "lite-434"}):
                continue
            source = sources.get(mac)
            device = esphome_device(hass, mac, source) if source is not None else None
            entity = added.get(mac)
            native = record.get("native_update") is True
            if entity is None:
                # A native updater needs no second offer. Still migrate a
                # pre-existing registry row when its physical device arrives.
                if native and device is None:
                    continue
                entity = QingpingFirmwareUpdate(manager, coordinator, mac)
            if device is not None and (entity.device_entry is None or entity.device_entry.id != device.id):
                if not bind_device(hass, entry, entity, device, lite=True):
                    continue
            # The registry can retain a Lite after it moves to a different
            # HA. Its MAC still identifies the correct card, but only a
            # current connection lets us refresh a device-supplied profile.
            runtime = getattr(source, "runtime_data", None)
            entity.observe_connection(bool(runtime and runtime.available))
            # Standalone installer records still work before ESPHome setup.
            # Omitting DeviceInfo leaves the entity unattached, so discovery
            # can bind it later without creating an installer-owned device.
            if mac not in added and not native:
                added[mac] = entity
                entities.append(entity)
        if entities:
            async_add_entities(entities)

    entry.async_on_unload(manager.add_record_listener(add_verified))
    entry.async_on_unload(async_track_time_interval(hass, add_verified, timedelta(minutes=1)))
    add_verified()
    track_monitor1_updates(hass, entry, coordinator, async_add_entities, Monitor1Installer(hass))


def lite_summary(release):
    """Supply both languages even for older, immutable English-only catalogs."""
    if release.profile == "lite" and release.public_version == 6:
        return ("Six HA readings with local fallback, night touch wake and quiet PM mode. Updates keep settings. / "
                "Шесть показаний из HA с переходом на местные датчики, пробуждение касанием ночью и тихий режим PM. "
                "При обновлении настройки сохраняются.")
    # A slash can also separate the board name from its revision. Only
    # accept the published English / Russian convention with both texts.
    if re.search(r"[a-zA-Z].* / .*[а-яА-ЯёЁ]", release.summary):
        return release.summary
    return ("Firmware for this Lite model. See the release notes for details. / "
            "Прошивка для этой модели Lite. Подробности есть в описании выпуска.")


class QingpingFirmwareUpdate(UpdateEntity):
    _attr_has_entity_name = True
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_translation_key = "firmware"
    _attr_title = "Anything to ESPHome"
    _attr_should_poll = False

    def __init__(self, manager, coordinator, mac):
        self.manager, self.coordinator, self.mac = manager, coordinator, mac
        self._attr_unique_id = f"{DOMAIN}_{mac.lower()}_firmware"
        self._phase = "idle"
        self._connected = False
        self._refresh()

    @property
    def record(self): return self.manager.records[self.mac]

    @property
    def release(self):
        return (self.coordinator.data or {}).get(device_release_profile(self.record))

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.async_add_listener(self._changed))
        self.async_on_remove(self.manager.add_record_listener(self._changed))

    @callback
    def observe_connection(self, connected):
        """Follow ESPHome's cached connection on the existing inventory tick."""
        if self._connected == connected:
            return
        self._connected = connected
        self._refresh()
        # Initial discovery precedes platform registration. A disabled
        # entity can also stay in the inventory without a live HA state.
        if self.hass is not None and self.entity_id is not None:
            self.async_write_ha_state()

    async def async_update(self):
        # homeassistant.update_entity is an explicit catalog check, not an
        # install command or a reason to contact the physical monitor.
        await self.coordinator.async_request_refresh()

    @callback
    def _changed(self):
        self._refresh()
        self.async_write_ha_state()

    def _refresh(self):
        record, release = self.record, self.release
        self._attr_installed_version = (str(record["public_version"]) if record.get("public_version") is not None
                                        else record.get("firmware_version") or record.get("build"))
        self._attr_latest_version = release.display_version if release else None
        self._attr_release_url = release.release_url if release else None
        self._attr_release_summary = lite_summary(release) if release else None
        self._attr_supported_features = UpdateEntityFeature.RELEASE_NOTES
        try:
            private_values(record)
        except FirmwareError:
            has_profile = False
        else:
            has_profile = True

        # Direct installs with a complete local profile can use their own
        # authenticated connection. Imported profiles require AutoAdoption
        # to refresh them via ESPHome. An incomplete historical record alone
        # cannot establish that an offline Lite still belongs to this HA.
        # Keep the actual versions and registry identity. A reboot during
        # an upload must never hide progress or a pending read-back.
        review = pending(record)
        independent = has_profile and record.get("origin") != "device_profile_v1"
        self._attr_available = self._connected or independent or self._attr_in_progress or review
        ready = bool(self._attr_available and has_profile and release
                     and release.supports_install(self.manager.updates.integration_version)
                     and encryption_available())
        if (release and not has_profile and not review and record.get("outcome") == "native_verified"
                and record.get("schema_version", 1) < 2):
            self._attr_release_summary = (
                "In Anything to ESPHome settings, choose “Prepare an older installation for updates”. / "
                "В настройках Anything to ESPHome выберите «Подготовить старую установку к обновлениям».")
        if ready:
            self._attr_supported_features |= UpdateEntityFeature.INSTALL | UpdateEntityFeature.PROGRESS
        if record.get("native_update") is True:
            # Existing entities may already be in a user's registry. Retire
            # only this duplicate offer in place, without deleting their entity
            # or touching a registry enabled/disabled preference.
            self._attr_latest_version = self._attr_installed_version
            self._attr_supported_features = UpdateEntityFeature.RELEASE_NOTES
        self._attr_extra_state_attributes = {
            "hardware_profile": device_release_profile(record),
            "firmware_build_id": record.get("firmware_version"),
            "update_readiness": "needs_review" if review else "ready" if ready else "profile_or_backend_required",
            "update_phase": self._phase,
        }

    def version_is_newer(self, latest_version, installed_version):
        # Revisions are profile-local. UI version equality prevents the first
        # catalog from advertising the same firmware bundled with an installer.
        release = self.release
        return bool(self.record.get("native_update") is not True and release and release.version != self.record.get("firmware_version")
                    and latest_version != installed_version
                    and release.revision > self.record.get("firmware_revision", 0))

    async def async_release_notes(self):
        release = self.release
        if not release:
            return ""
        notes = lite_summary(release)
        if self.release_summary != notes:
            notes = f"{self.release_summary}\n\n{notes}"
        return f"{notes}\n\n[Release notes / Описание выпуска]({release.release_url})"

    async def async_install(self, version, backup, **kwargs):
        # Keep the installer's administrator-only boundary even when a user
        # calls update.install directly instead of using HA's Settings page.
        context = self._context
        user = await self.hass.auth.async_get_user(context.user_id) if context and context.user_id else None
        if not user or not user.is_admin:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="firmware_admin_required")
        if self.record.get("native_update") is True:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="firmware_use_native")
        release = self.release
        if backup or not release or version not in (None, release.display_version):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="firmware_request_unsupported")
        self._attr_in_progress = True
        self._attr_update_percentage = None
        @callback
        def phase(value):
            self._phase = value
            self._attr_update_percentage = None
            self._changed()
        @callback
        def progress(value):
            self._attr_update_percentage = value * 100
            self.async_write_ha_state()
        try:
            await self.manager.updates.install(self.mac, release, progress, phase)
            self._phase = "verified"
        except FirmwareError as error:
            self._phase = "needs_review" if pending(self.record) else "refused"
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=str(error)) from None
        except Exception:
            self._phase = "needs_review" if pending(self.record) else "refused"
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="firmware_update_failed") from None
        finally:
            self._attr_in_progress = False
            self._attr_update_percentage = None
            self._changed()

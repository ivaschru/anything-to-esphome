"""Monitor 1 release discovery and administrator-requested updates."""
from dataclasses import dataclass
from datetime import timedelta
import asyncio
import re

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity, UpdateEntityFeature
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval

from .firmware_catalog import FirmwareError, MONITOR1_CO2_TYPES, Monitor1Release
from .firmware_device import bind_device, esphome_device
from .image import mac_normalize
from .monitor1_install import DISPLAY_PENDING, RESTART_MONITOR, WAIT_NATIVE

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


def track_monitor1_updates(hass, entry, coordinator, async_add_entities, installer=None):
    entities = {}

    @callback
    def reconcile(_now=None):
        missing = set(entities)
        new = []
        for mac, (monitor, source) in connected_monitors(hass).items():
            # ESPHome can publish its metadata before it registers the main
            # device. Wait for the next inventory tick instead of inventing one.
            device = esphome_device(hass, mac, source)
            if device is None:
                continue
            entity = entities.get(mac)
            if entity is None:
                entity = Monitor1FirmwareUpdate(coordinator, mac, monitor, installer)
            # ESPHome may have been removed and re-added for the same
            # monitor. Rebind the existing entity without a second offer.
            if entity.device_entry is None or entity.device_entry.id != device.id:
                if not bind_device(hass, entry, entity, device):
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

    # Pending pre-transfer and post-reboot checks read live status over
    # HA's existing connection. Neither can start an installation.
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
        self._pending_reason = None
        self._resume = None
        self._active_version = None
        self._active_release = None
        self._install_task = None
        self._check = None
        self._refresh()

    @property
    def release(self):
        if self._active_release is not None:
            return self._active_release
        if self._resume and self._resume[0] == self._monitor:
            return self._resume[1]
        return self._catalog_release

    @property
    def _catalog_release(self):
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
        # HA lists an available entity with a newer version but no INSTALL
        # feature as an update it cannot install. Only offer a fresh shared
        # update once the local prerequisites are present. Keep interrupted
        # transfers and receipt checks visible for their recovery messages.
        if (release and release.templates and self._monitor and not prepared
                and not self._pending_version and not self._active_version
                and release.public_version > int(self._monitor.version)):
            self._attr_available = False
        self._attr_supported_features = UpdateEntityFeature.RELEASE_NOTES
        if prepared:
            self._attr_supported_features |= UpdateEntityFeature.INSTALL | UpdateEntityFeature.PROGRESS
        self._attr_release_summary = " / ".join(self._instructions()) if release else None

    def _instructions(self):
        # Home Assistant renders release notes directly, without applying
        # translations. Use the same readiness state for both text surfaces.
        if self._active_version:
            return ("Update in progress. Keep the monitor powered on.",
                    "Идёт обновление. Оставьте монитор включённым.")
        if self._pending_version:
            if self._pending_reason == WAIT_NATIVE:
                return ("Checking the display and sensors after restart. Keep the monitor on.",
                        "После перезагрузки проверяем экран и датчики. Оставьте монитор включённым.")
            if self.supported_features & UpdateEntityFeature.INSTALL:
                return ("Select Update to recheck the monitor and continue.",
                        "Нажмите «Обновить», чтобы повторно проверить монитор и продолжить установку.")
            if self._pending_reason == RESTART_MONITOR:
                return ("No firmware sent. Restart the monitor once without a factory reset. Wait for the display check.",
                        "Прошивка не отправлена. Один раз перезапустите сам монитор без сброса настроек. Дождитесь проверки экрана.")
            if self._pending_reason == DISPLAY_PENDING:
                return ("Display check failed. Keep the monitor on. If this persists, diagnostics are needed.",
                        "Экран не прошёл проверку. Оставьте монитор включённым. Если отказ сохраняется, нужна диагностика.")
            if self._pending_reason == "monitor1_update_pm_unavailable":
                return ("Waiting for PM control. Leave the monitor on.",
                        "Ожидание готовности контроллера частиц. Оставьте монитор включённым.")
            return ("Check the previous installation before continuing.",
                    "Перед продолжением проверьте результат предыдущей установки.")
        if self.release and self.release.templates:
            if self._monitor and int(self._monitor.version) >= self.release.public_version:
                return ("The installed firmware is current.", "Установлена актуальная прошивка.")
            if self.supported_features & UpdateEntityFeature.INSTALL:
                return ("Select Update. Home Assistant will prepare the firmware locally. Keep the monitor on.",
                        "Нажмите «Обновить». Home Assistant подготовит прошивку локально. Оставьте монитор включённым.")
            return ("Checking availability. The saved profile and current firmware backup are required.",
                    "Проверяем готовность. Нужны сохранённый профиль и резервная копия текущей прошивки.")
        if self.supported_features & UpdateEntityFeature.INSTALL:
            return ("Firmware is ready. Select Update and keep the monitor powered on.",
                    "Прошивка готова. Нажмите «Обновить» и оставьте монитор включённым.")
        return ("Build this release with the monitor’s private profile and original Qt files.",
                "Соберите прошивку из этих исходников с личным профилем монитора и оригинальными файлами Qt.")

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
        # Compare the catalog observation, even while the dialog shows the
        # interrupted target. The displayed URL, notes, action and installer
        # must all refer to one release until that journal entry is resolved.
        observed = self._monitor, self._catalog_release
        try:
            ready, pending, reason, selected = await self.installer.status(
                self.mac, *observed, lookup=self._esphome_entry)
        except Exception:
            ready, pending, reason, selected = False, self._pending_version, None, self.release
        if self._listening and not self._active_version and observed == (self._monitor, self._catalog_release):
            self._resume = (self._monitor, selected) if pending and selected else None
            self._prepared = (self._monitor, selected) if ready else None
            self._pending_version = pending
            self._pending_reason = reason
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
                    self._resume = None
                    self._changed()
            except Exception:
                raise HomeAssistantError(translation_domain="qingping_esphome", translation_key="monitor1_update_pending_review") from None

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
            raise HomeAssistantError(translation_domain="qingping_esphome", translation_key="monitor1_update_identity_changed")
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
            self._pending_reason = None
            self._resume = None
            self._monitor = ConnectedMonitor(monitor.profile, str(release.public_version))
        except FirmwareError as error:
            # Keep the dialog consistent with the failure while the next
            # read-only check is pending, even on the first installation.
            if str(error) in (RESTART_MONITOR, DISPLAY_PENDING):
                self._pending_version = monitor.version
                self._pending_reason = str(error)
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
        english, russian = self._instructions()
        if release.templates:
            return (f"**English**\n\n{english}\n\nHome Assistant verifies the shared package and applies your "
                    "existing settings locally. An older running version can still block the first display handoff. "
                    f"[Release]({release.release_url})\n\n**Русский**\n\n{russian}\n\nHome Assistant проверит "
                    "общий пакет и применит ваши настройки локально. При первом переходе со старой версии "
                    f"экран ещё может остаться заблокированным. [Выпуск]({release.release_url})")
        # Version numbers are independent across the S8 and SCD40 lines.
        # Clock sync first shipped in S8 v3 and remains present in v4.
        if self._monitor and self._monitor.profile == "monitor1-s8" and release.public_version == 3:
            english = ("Version 3 syncs the clock with Home Assistant on connection and every hour. "
                       + english)
            russian = ("Версия 3 сверяет часы с Home Assistant при подключении и каждый час. "
                       + russian)
        # The running bridge handles a restart. Downloading a newer kit
        # cannot make this action available during an older installation.
        if self._monitor and release.public_version == {"monitor1-s8": 4, "monitor1-scd40": 3}.get(self._monitor.profile):
            english = ("Once installed, this version allows a manual remote restart after the monitor "
                       "returns to the factory interface. A restart does not start an update. " + english)
            russian = ("После установки этой версии монитор можно перезагрузить удалённо, когда он "
                       "вернулся к заводскому интерфейсу. Перезагрузка не запускает обновление. " + russian)
        if self._monitor and release.public_version == {"monitor1-s8": 5, "monitor1-scd40": 4}.get(self._monitor.profile):
            english = ("With this firmware and integration 0.3.20 or later, future updates can continue "
                       "if the verified Xiaomi service inherits the display. An older running version "
                       "can still block the first upgrade. " + english)
            russian = ("С этой прошивкой и интеграцией 0.3.20 или новее следующие обновления смогут "
                       "продолжиться, если проверенная служба Xiaomi сохранила доступ к экрану. "
                       "При переходе со старой версии блокировка ещё возможна. " + russian)
        return (f"**English**\n\n{english}\n\n[Monitor 1 source kit]({release.release_url})\n\n"
                f"**Русский**\n\n{russian}\n\n[Исходники Monitor 1]({release.release_url})")

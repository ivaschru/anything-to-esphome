"""Attach installer updates to the physical ESPHome device in Home Assistant."""
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .image import mac_normalize


def esphome_device(hass, mac, source):
    """A router can publish the same MAC. Look within the ESPHome entry."""
    return dr.async_get(hass).async_get_device_by_connection(
        (dr.CONNECTION_NETWORK_MAC, dr.format_mac(mac)), source.entry_id)


def lite_sources(hass):
    """Use registry identity even when a previously verified Lite is offline."""
    sources = {}
    for source in hass.config_entries.async_entries("esphome"):
        try:
            mac = mac_normalize(source.unique_id)
        except ValueError:
            continue
        # A matching host name or room cannot disambiguate two entries.
        sources[mac] = None if mac in sources else source
    return sources


def bind_device(hass, owner, entity, device, *, lite=False):
    """Keep the original update entity and retire only its empty installer shell."""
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
    devices = dr.async_get(hass)
    connection = (dr.CONNECTION_NETWORK_MAC, dr.format_mac(entity.mac))
    old = devices.async_get_device_by_connection(connection, owner.entry_id)
    # Lite used an installer identifier in addition to the MAC. If HA
    # registered the entity before ESPHome was ready, device_id can already
    # be empty. Only the exact, exclusive legacy shell can be retired.
    identifiers = {(owner.domain, entity.mac)} if lite else set()
    if (old is not None and old.id != device.id and previous.device_id in (None, old.id)
            and old.connections == {connection} and old.identifiers == identifiers
            and not er.async_entries_for_device(registry, old.id, include_disabled_entities=True)
            and not dr.async_entries_for_parent_device(devices, old.id)
            and not any(other.via_device_id == old.id for other in
                        dr.async_entries_for_config_entry(devices, owner.entry_id))):
        devices.async_remove_device(old.id)
    return True

"""The Meraki MT (MQTT) integration."""

from __future__ import annotations

from homeassistant.components import mqtt
from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntry

from .api import MerakiApi
from .const import DOMAIN, MQTT_TOPIC
from .coordinator import MerakiConfigEntry, MerakiCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.EVENT, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: MerakiConfigEntry) -> bool:
    """Set up an organization's MT sensors."""
    api = MerakiApi(async_get_clientsession(hass), entry.data[CONF_API_KEY])
    coordinator = MerakiCoordinator(hass, entry, api)
    # Raises ConfigEntryNotReady / ConfigEntryAuthFailed itself.
    await coordinator.async_config_entry_first_refresh()

    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady("The MQTT integration is not available")

    entry.runtime_data = coordinator

    # Platforms first, so their listeners exist before the broker replays its
    # retained messages and the entities they imply get created.
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(
        await mqtt.async_subscribe(
            hass, MQTT_TOPIC, coordinator.async_handle_message, qos=0
        )
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MerakiConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: MerakiConfigEntry, device_entry: DeviceEntry
) -> bool:
    """Allow deleting a sensor's device once the Dashboard no longer lists it.

    A sensor still listed would be recreated by its next telemetry message, so
    deleting it by hand would only get the user a device with no history.
    """
    return not any(
        (DOMAIN, mac) in device_entry.identifiers for mac in entry.runtime_data.data
    )

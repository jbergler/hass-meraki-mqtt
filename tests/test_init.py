"""Test setup, unload and device handling."""

from datetime import timedelta

from aiohttp import ClientError
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
    async_fire_time_changed,
)
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.meraki_mqtt import async_remove_config_entry_device
from custom_components.meraki_mqtt.const import DEVICE_POLL_INTERVAL, DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .conftest import DEVICES, DEVICES_URL, MT10_MAC, MT40_MAC, get_state, topic


async def test_setup_and_unload(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """The entry loads and unloads cleanly."""
    assert setup_integration.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(setup_integration.entry_id)
    assert setup_integration.state is ConfigEntryState.NOT_LOADED


async def test_invalid_key_starts_reauth(
    hass: HomeAssistant,
    mqtt_mock,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """A rejected key is not retried forever; the user is asked for a new one."""
    aioclient_mock.get(DEVICES_URL, status=401)
    config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    assert any(
        flow["context"]["source"] == "reauth"
        for flow in hass.config_entries.flow.async_progress()
    )


async def test_dashboard_outage_retries_setup(
    hass: HomeAssistant,
    mqtt_mock,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """An unreachable Dashboard is a transient condition."""
    aioclient_mock.get(DEVICES_URL, exc=ClientError())
    config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(config_entry.entry_id)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_devices_come_from_the_dashboard(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """A sensor's device carries the Dashboard's name, model and firmware."""
    async_fire_mqtt_message(hass, topic(MT10_MAC, "humidity"), '{"humidity": 40}')
    await hass.async_block_till_done()

    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MT10_MAC), setup_integration.entry_id
    )
    assert device is not None
    assert device.name == "Lounge"
    assert device.model == "MT10"
    assert device.manufacturer == "Cisco Meraki"
    assert device.serial_number == "Q3CA-AAAA-AAAA"
    assert device.sw_version == "MT 3.1.0"
    # The access point in the same organization is not a sensor. The MT30 is
    # there because its button entity exists before any press.
    assert len(device_registry.devices) == 2


async def test_dashboard_rename_reaches_the_device(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Entities only give the registry their device info once, so polls must update it."""
    async_fire_mqtt_message(hass, topic(MT10_MAC, "humidity"), '{"humidity": 40}')
    await hass.async_block_till_done()

    aioclient_mock.clear_requests()
    aioclient_mock.get(
        DEVICES_URL, json=[{**DEVICES[0], "name": "Den", "firmware": "mt-3-2-0"}]
    )
    async_fire_time_changed(
        hass, dt_util.utcnow() + DEVICE_POLL_INTERVAL + timedelta(seconds=1)
    )
    await hass.async_block_till_done()

    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MT10_MAC), setup_integration.entry_id
    )
    assert device is not None
    assert device.name == "Den"
    assert device.sw_version == "MT 3.2.0"


async def test_sensor_removed_from_dashboard_becomes_unavailable(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Entities of a sensor the Dashboard stopped listing show as unavailable."""
    async_fire_mqtt_message(hass, topic(MT10_MAC, "humidity"), '{"humidity": 40}')
    await hass.async_block_till_done()
    assert get_state(hass, "sensor.lounge_humidity").state == "40"

    aioclient_mock.clear_requests()
    aioclient_mock.get(DEVICES_URL, json=[DEVICES[1]])
    async_fire_time_changed(
        hass, dt_util.utcnow() + DEVICE_POLL_INTERVAL + timedelta(seconds=1)
    )
    await hass.async_block_till_done()

    assert get_state(hass, "sensor.lounge_humidity").state == STATE_UNAVAILABLE


async def test_dashboard_outage_does_not_hide_live_readings(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Readings come over MQTT, so a failing Dashboard poll must not affect them."""
    async_fire_mqtt_message(hass, topic(MT10_MAC, "humidity"), '{"humidity": 40}')
    await hass.async_block_till_done()

    aioclient_mock.clear_requests()
    aioclient_mock.get(DEVICES_URL, exc=ClientError())
    async_fire_time_changed(
        hass, dt_util.utcnow() + DEVICE_POLL_INTERVAL + timedelta(seconds=1)
    )
    await hass.async_block_till_done()
    async_fire_mqtt_message(hass, topic(MT10_MAC, "humidity"), '{"humidity": 55}')
    await hass.async_block_till_done()

    assert get_state(hass, "sensor.lounge_humidity").state == "55"


async def test_only_unlisted_devices_can_be_deleted(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """A listed sensor would just come back with its next message."""
    listed = device_registry.async_get_or_create(
        config_entry_id=setup_integration.entry_id, identifiers={(DOMAIN, MT10_MAC)}
    )
    gone = device_registry.async_get_or_create(
        config_entry_id=setup_integration.entry_id,
        identifiers={(DOMAIN, "00:00:00:00:00:99")},
    )

    assert not await async_remove_config_entry_device(hass, setup_integration, listed)
    assert await async_remove_config_entry_device(hass, setup_integration, gone)
    assert MT40_MAC in setup_integration.runtime_data.data

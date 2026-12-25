"""Test binary sensor entities."""

import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_mqtt_message

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.core import HomeAssistant

from .conftest import MT10_MAC, get_state, topic


@pytest.mark.parametrize(
    ("metric", "field", "entity_id"),
    [
        ("door", "open", "door"),
        ("waterDetection", "wet", "moisture"),
        ("usbPowered", "usbPowered", "usb_power"),
        ("tamperDetection", "tamperDetection", "tamper"),
        ("batteryCoverPresent", "batteryCoverPresent", "battery_cover"),
        ("cableConnected", "cableConnected", "cable_connected"),
    ],
)
async def test_state_follows_the_boolean_field(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    metric: str,
    field: str,
    entity_id: str,
) -> None:
    """True is on and false is off, for each documented field."""
    entity = f"binary_sensor.lounge_{entity_id}"

    async_fire_mqtt_message(hass, topic(MT10_MAC, metric), f'{{"{field}": true}}')
    await hass.async_block_till_done()
    assert get_state(hass, entity).state == STATE_ON

    async_fire_mqtt_message(hass, topic(MT10_MAC, metric), f'{{"{field}": false}}')
    await hass.async_block_till_done()
    assert get_state(hass, entity).state == STATE_OFF


@pytest.mark.parametrize(
    "payload", ['{"open": "yes"}', '{"other": true}', '{"open": null}']
)
async def test_anything_but_a_boolean_is_unknown(
    hass: HomeAssistant, setup_integration: MockConfigEntry, payload: str
) -> None:
    """A truthy string must not be read as 'open'."""
    async_fire_mqtt_message(hass, topic(MT10_MAC, "door"), payload)
    await hass.async_block_till_done()

    assert get_state(hass, "binary_sensor.lounge_door").state == STATE_UNKNOWN

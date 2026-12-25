"""Test binary sensor entities."""

import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_mqtt_message

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.core import HomeAssistant

from .conftest import MT10_MAC, MT40_MAC, get_state, topic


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


async def test_poe_power(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """PoE power follows the boolean the sensors report alongside USB power."""
    async_fire_mqtt_message(hass, topic(MT10_MAC, "poePowered"), '{"poePowered": true}')
    await hass.async_block_till_done()

    assert get_state(hass, "binary_sensor.lounge_poe_power").state == STATE_ON


async def test_mt40_downstream_power_status(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """One MT40 message gives the outlet, lockout and power cycle states as words."""
    payload = (
        '{"downstreamPower": "on", "remotePowerControl": "disabled",'
        ' "powerCycleState": "notRunning"}'
    )
    async_fire_mqtt_message(hass, topic(MT40_MAC, "downstreamPowerStatus"), payload)
    await hass.async_block_till_done()

    states = {
        name: get_state(hass, f"binary_sensor.rack_power_{name}").state
        for name in ("downstream_power", "remote_power_control", "power_cycle")
    }
    assert states == {
        "downstream_power": STATE_ON,
        "remote_power_control": STATE_OFF,
        "power_cycle": STATE_OFF,
    }

    async_fire_mqtt_message(
        hass,
        topic(MT40_MAC, "downstreamPowerStatus"),
        '{"downstreamPower": "off", "remotePowerControl": "enabled",'
        ' "powerCycleState": "running"}',
    )
    await hass.async_block_till_done()
    assert (
        get_state(hass, "binary_sensor.rack_power_downstream_power").state == STATE_OFF
    )
    assert (
        get_state(hass, "binary_sensor.rack_power_remote_power_control").state
        == STATE_ON
    )
    assert get_state(hass, "binary_sensor.rack_power_power_cycle").state == STATE_ON

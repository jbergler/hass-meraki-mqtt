"""Test button event entities."""

from pytest_homeassistant.common import MockConfigEntry, async_fire_mqtt_message

from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant

from .conftest import MT10_MAC, get_state, topic

BUTTON = "event.lounge_button"
BUTTON_PRESSED = "event.lounge_button_pressed"


async def _fire(hass: HomeAssistant, metric: str, payload: str, **kw) -> None:
    async_fire_mqtt_message(hass, topic(MT10_MAC, metric), payload, **kw)
    await hass.async_block_till_done()


async def test_release_fires_the_press_type_with_details(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """An MT30 release reports short or long press, how long and which one."""
    await _fire(
        hass,
        "buttonReleased",
        '{"id": 0, "action": "longPress", "pressDuration": 1.4, "units": "s",'
        ' "sequenceNumber": 28}',
    )

    state = get_state(hass, BUTTON)
    assert state.attributes["event_type"] == "longPress"
    assert state.attributes["pressDuration"] == 1.4
    assert state.attributes["sequenceNumber"] == 28

    await _fire(
        hass, "buttonReleased", '{"action": "shortPress", "sequenceNumber": 29}'
    )
    assert get_state(hass, BUTTON).attributes["event_type"] == "shortPress"


async def test_retained_replay_is_not_a_press(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """The broker replays the last message on reconnect; nobody pressed anything."""
    await _fire(hass, "buttonReleased", '{"action": "shortPress"}', retain=True)

    state = get_state(hass, BUTTON)
    assert state.state == STATE_UNKNOWN
    assert state.attributes["event_type"] is None


async def test_unknown_action_is_not_an_event(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """An action Meraki adds later is ignored rather than breaking the entity."""
    await _fire(hass, "buttonReleased", '{"action": "tripleClick"}')

    assert get_state(hass, BUTTON).state == STATE_UNKNOWN


async def test_general_purpose_button(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """Other models report `buttonPressed: true` when pressed."""
    await _fire(hass, "buttonPressed", '{"buttonPressed": true}')

    assert get_state(hass, BUTTON_PRESSED).attributes["event_type"] == "pressed"


async def test_mt30_button_exists_before_any_press(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """A button only reports when pressed, so it must not wait for the first press."""
    state = get_state(hass, "event.dock_button")

    assert state.state == STATE_UNKNOWN
    assert state.attributes["event_types"] == ["shortPress", "longPress"]
    # Only the MT30 gets it; the MT10 has no button.
    assert hass.states.get("event.lounge_button") is None

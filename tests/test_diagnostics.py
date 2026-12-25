"""Test diagnostics."""

from pytest_homeassistant.common import MockConfigEntry, async_fire_mqtt_message

from custom_components.meraki_mqtt.diagnostics import (
    async_get_config_entry_diagnostics,
)
from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant

from .conftest import API_KEY, MT10_MAC, ORG_ID, topic


async def test_diagnostics_redact_identifiers(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """Payloads are kept for debugging; credentials and identifiers are not."""
    async_fire_mqtt_message(hass, topic(MT10_MAC, "humidity"), '{"humidity": 40}')
    await hass.async_block_till_done()

    result = await async_get_config_entry_diagnostics(hass, setup_integration)

    assert result["config_entry"]["data"] == {"api_key": REDACTED, "org_id": REDACTED}
    assert result["readings"] == [
        {
            "mac": REDACTED,
            "metric": "humidity",
            "gateway": None,
            "retained": False,
            "payload": {"humidity": 40},
        }
    ]
    assert all(device["serial"] == REDACTED for device in result["devices"])
    assert all(device["mac"] == REDACTED for device in result["devices"])
    assert API_KEY not in str(result)
    assert ORG_ID not in str(result)
    assert MT10_MAC not in str(result)

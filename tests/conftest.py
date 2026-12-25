"""Global fixtures for the meraki_mqtt integration."""

from typing import Any

import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.meraki_mqtt.const import CONF_ORG_ID, DOMAIN
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant, State

ORG_ID = "123456"
API_KEY = "0123456789abcdef"
DEVICES_URL = f"https://api.meraki.com/api/v1/organizations/{ORG_ID}/devices"
ORGS_URL = "https://api.meraki.com/api/v1/organizations"

NETWORK = "L_643451796760561416"
MT10_MAC = "54:6c:0e:8a:9e:81"
MT40_MAC = "2c:3f:0b:ff:ed:75"
MT30_MAC = "ac:d3:1d:ff:45:59"


def get_state(hass: HomeAssistant, entity_id: str) -> State:
    """The entity's state, failing the test when it does not exist."""
    state = hass.states.get(entity_id)
    assert state is not None, f"{entity_id} does not exist"
    return state


def topic(mac: str, metric: str, network: str = NETWORK) -> str:
    """Telemetry topic as Meraki publishes it (upper-case MAC)."""
    return f"meraki/v1/mt/{network}/ble/{mac.upper()}/{metric}"


def api_device(mac: str, serial: str, model: str, name: str, **extra: Any) -> dict:
    """One entry of the Dashboard device list."""
    return {
        "mac": mac,
        "serial": serial,
        "model": model,
        "name": name,
        "firmware": "mt-3-1-0",
        "url": f"https://n1.meraki.com/manage/nodes/show/{serial}",
        "networkId": NETWORK,
        **extra,
    }


DEVICES = [
    api_device(MT10_MAC, "Q3CA-AAAA-AAAA", "MT10", "Lounge"),
    api_device(MT40_MAC, "Q3CD-BBBB-BBBB", "MT40", "Rack power"),
    api_device(MT30_MAC, "Q3CH-DDDD-DDDD", "MT30", "Dock"),
    # Not a sensor: must never become a device.
    api_device("e0:55:3d:00:00:01", "Q2XX-CCCC-CCCC", "MR46", "Access point"),
]


# This fixture enables loading custom integrations in all tests.
@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading custom integrations in all tests."""
    return enable_custom_integrations


@pytest.fixture
def expected_lingering_timers() -> bool:
    """HA's MQTT client schedules a periodic housekeeping timer that outlives the test."""
    return True


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A config entry for one organization."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Acme",
        unique_id=ORG_ID,
        data={CONF_API_KEY: API_KEY, CONF_ORG_ID: ORG_ID},
    )


@pytest.fixture
def mock_devices(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Serve the Dashboard device list."""
    aioclient_mock.get(DEVICES_URL, json=DEVICES)
    return aioclient_mock


@pytest.fixture
async def setup_integration(
    hass: HomeAssistant, mqtt_mock, mock_devices, config_entry: MockConfigEntry
) -> MockConfigEntry:
    """Set up the integration against a mocked broker and Dashboard."""
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry

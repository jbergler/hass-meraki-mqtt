"""Test the Dashboard API client."""

from aiohttp import ClientResponseError
import pytest
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.meraki_mqtt.api import InvalidAuth, MerakiApi
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .conftest import (
    API_KEY,
    DEVICES,
    DEVICES_URL,
    MT10_MAC,
    MT30_MAC,
    MT40_MAC,
    ORG_ID,
)


def _api(hass: HomeAssistant) -> MerakiApi:
    return MerakiApi(async_get_clientsession(hass), API_KEY)


async def test_get_devices_keeps_only_mt_sensors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Non-sensor hardware in the organization is dropped; MACs are lower-case."""
    aioclient_mock.get(
        DEVICES_URL,
        json=[{**d, "mac": d["mac"].upper()} for d in DEVICES],
    )

    devices = await _api(hass).get_devices(ORG_ID)

    assert set(devices) == {MT10_MAC, MT40_MAC, MT30_MAC}
    assert aioclient_mock.mock_calls[0][3]["X-Cisco-Meraki-API-Key"] == API_KEY


async def test_get_devices_follows_pagination(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Large organizations come back in pages linked by `rel=next`."""
    # More specific matcher first: the mocker answers with the first match.
    aioclient_mock.get(f"{DEVICES_URL}?startingAfter=abc", json=[DEVICES[1]])
    aioclient_mock.get(
        DEVICES_URL,
        json=[DEVICES[0]],
        headers={
            "Link": (
                f"<{DEVICES_URL}?perPage=1>; rel=first, "
                f"<{DEVICES_URL}?startingAfter=abc>; rel=next"
            )
        },
    )

    devices = await _api(hass).get_devices(ORG_ID)

    assert set(devices) == {MT10_MAC, MT40_MAC}


@pytest.mark.parametrize("status", [401, 403])
async def test_rejected_key_is_invalid_auth(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    """Both statuses the Dashboard uses for a bad key map to InvalidAuth."""
    aioclient_mock.get(DEVICES_URL, status=status)

    with pytest.raises(InvalidAuth):
        await _api(hass).get_devices(ORG_ID)


async def test_other_http_errors_propagate(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A rate limit or outage is not an auth problem."""
    aioclient_mock.get(DEVICES_URL, status=429)

    with pytest.raises(ClientResponseError):
        await _api(hass).get_devices(ORG_ID)

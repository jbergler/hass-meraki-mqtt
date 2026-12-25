"""Test the config flow."""

from unittest.mock import patch

from aiohttp import ClientError
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.meraki_mqtt.const import CONF_ORG_ID, DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import API_KEY, ORG_ID, ORGS_URL


@pytest.fixture(autouse=True)
def no_setup(hass: HomeAssistant):
    """Keep the flow tests from setting the entry up (needs a broker)."""
    with patch(
        "custom_components.meraki_mqtt.async_setup_entry", return_value=True
    ) as mock:
        yield mock


async def _start(hass: HomeAssistant, key: str = API_KEY):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["step_id"] == "user"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: key}
    )


async def test_single_organization_skips_the_choice(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """With one organization there is nothing to choose."""
    aioclient_mock.get(ORGS_URL, json=[{"id": ORG_ID, "name": "Acme"}])

    result = await _start(hass)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Acme"
    assert result["data"] == {CONF_API_KEY: API_KEY, CONF_ORG_ID: ORG_ID}
    assert result["result"].unique_id == ORG_ID


async def test_several_organizations_ask_which(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The user picks one of the organizations the key can see."""
    aioclient_mock.get(
        ORGS_URL,
        json=[{"id": "111", "name": "First"}, {"id": ORG_ID, "name": "Acme"}],
    )

    result = await _start(hass)
    assert result["step_id"] == "org"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ORG_ID: ORG_ID}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Acme"
    assert result["data"][CONF_ORG_ID] == ORG_ID


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"status": 401}, "invalid_auth"),
        ({"exc": ClientError()}, "cannot_connect"),
        ({"exc": TimeoutError()}, "cannot_connect"),
        ({"json": []}, "no_organizations"),
    ],
)
async def test_errors_are_shown_and_recoverable(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    kwargs: dict,
    error: str,
) -> None:
    """A failed lookup re-shows the form, and a later good key still works."""
    aioclient_mock.get(ORGS_URL, **kwargs)
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    aioclient_mock.clear_requests()
    aioclient_mock.get(ORGS_URL, json=[{"id": ORG_ID, "name": "Acme"}])
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_organization_can_only_be_added_once(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """A second entry for the same organization is refused."""
    config_entry.add_to_hass(hass)
    aioclient_mock.get(ORGS_URL, json=[{"id": ORG_ID, "name": "Acme"}])

    result = await _start(hass)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_replaces_the_key(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """A new key for the same organization is stored on the existing entry."""
    config_entry.add_to_hass(hass)
    aioclient_mock.get(ORGS_URL, json=[{"id": ORG_ID, "name": "Acme"}])

    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "new-key"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data == {CONF_API_KEY: "new-key", CONF_ORG_ID: ORG_ID}


async def test_reauth_rejects_a_key_for_another_organization(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """Swapping in a key that cannot see this organization would orphan the entry."""
    config_entry.add_to_hass(hass)
    aioclient_mock.get(ORGS_URL, json=[{"id": "999", "name": "Other"}])

    result = await config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "other-key"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "wrong_organization"}
    assert config_entry.data[CONF_API_KEY] == API_KEY

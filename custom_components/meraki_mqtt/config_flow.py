"""Config flow for Meraki MT (MQTT)."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from aiohttp import ClientError
import probatio as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import InvalidAuth, MerakiApi
from .const import CONF_ORG_ID, DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_API_KEY_SCHEMA = vol.Schema({vol.Required(CONF_API_KEY): str})


class MerakiMqttConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for a Dashboard API key, then which organization to follow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._api_key: str | None = None
        self._orgs: dict[str, str] = {}

    async def _async_list_orgs(self, api_key: str) -> dict[str, str] | str:
        """Return {org_id: name} for the key, or an error key for the form."""
        api = MerakiApi(async_get_clientsession(self.hass), api_key)
        try:
            orgs = await api.get_organizations()
        except InvalidAuth:
            return "invalid_auth"
        except (ClientError, TimeoutError):
            return "cannot_connect"
        if not orgs:
            return "no_organizations"
        return {str(org["id"]): org["name"] for org in orgs}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Collect the API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            result = await self._async_list_orgs(user_input[CONF_API_KEY])
            if isinstance(result, str):
                errors["base"] = result
            else:
                self._api_key = user_input[CONF_API_KEY]
                self._orgs = result
                if len(result) == 1:
                    return await self._async_create_for_org(next(iter(result)))
                return await self.async_step_org()

        return self.async_show_form(
            step_id="user", data_schema=STEP_API_KEY_SCHEMA, errors=errors
        )

    async def async_step_org(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose among several organizations."""
        if user_input is not None:
            return await self._async_create_for_org(user_input[CONF_ORG_ID])

        return self.async_show_form(
            step_id="org",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ORG_ID): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=org_id, label=name)
                                for org_id, name in self._orgs.items()
                            ],
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def _async_create_for_org(self, org_id: str) -> ConfigFlowResult:
        await self.async_set_unique_id(org_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=self._orgs[org_id],
            data={CONF_API_KEY: self._api_key, CONF_ORG_ID: org_id},
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication after the Dashboard rejected the key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Collect a replacement API key for the same organization."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            result = await self._async_list_orgs(user_input[CONF_API_KEY])
            if isinstance(result, str):
                errors["base"] = result
            elif entry.data[CONF_ORG_ID] not in result:
                errors["base"] = "wrong_organization"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: user_input[CONF_API_KEY]}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=STEP_API_KEY_SCHEMA,
            description_placeholders={"org": entry.title},
            errors=errors,
        )

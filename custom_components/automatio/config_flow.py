"""Asks for the API key."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import AutomatioAuthError, AutomatioClient, AutomatioError
from .const import DOMAIN, KEYS_URL

SCHEMA = vol.Schema({vol.Required(CONF_API_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))})


class AutomatioConfigFlow(ConfigFlow, domain=DOMAIN):
    """One API key."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the key and check it."""
        errors: dict[str, str] = {}
        if user_input is not None:
            key = user_input[CONF_API_KEY].strip()
            try:
                me = await AutomatioClient(async_get_clientsession(self.hass), key).me()
            except AutomatioAuthError:
                errors["base"] = "invalid_auth"
            except AutomatioError:
                errors["base"] = "cannot_connect"
            else:
                if self.source == SOURCE_REAUTH:
                    return self.async_update_reload_and_abort(self._get_reauth_entry(), data={CONF_API_KEY: key})
                await self.async_set_unique_id(str((me.get("key") or {}).get("id") or DOMAIN))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Automatio", data={CONF_API_KEY: key})
        return self.async_show_form(
            step_id="user", data_schema=SCHEMA, errors=errors, description_placeholders={"keys_url": KEYS_URL}
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The key stopped working: ask for a new one."""
        return await self.async_step_user()

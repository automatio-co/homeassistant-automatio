"""Automatio: run an agent task, search the web and read a page from Home Assistant."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady, HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import AutomatioAuthError, AutomatioClient, AutomatioError
from .const import DOMAIN

type AutomatioConfigEntry = ConfigEntry[AutomatioClient]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

TEXT = vol.All(cv.string, vol.Strip, vol.Length(min=1))
TWO_LETTERS = vol.All(cv.string, vol.Strip, vol.Lower, vol.Match(r"^[a-z]{2}$"))

RUN_TASK = vol.Schema(
    {vol.Required("goal"): TEXT, vol.Optional("max_wait_minutes", default=10): vol.All(vol.Coerce(int), vol.Range(min=1, max=60))}
)
SEARCH_WEB = vol.Schema(
    {
        vol.Required("query"): TEXT,
        vol.Optional("max_results", default=5): vol.All(vol.Coerce(int), vol.Range(min=1, max=10)),
        vol.Optional("country"): TWO_LETTERS,
        vol.Optional("language"): TWO_LETTERS,
    }
)
READ_PAGE = vol.Schema(
    {
        vol.Required(CONF_URL): cv.url,
        vol.Optional("max_characters", default=10000): vol.All(vol.Coerce(int), vol.Range(min=100, max=200000)),
    }
)


def _entry(hass: HomeAssistant) -> AutomatioConfigEntry:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_set_up")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""

    async def guarded(call):
        entry = _entry(hass)
        try:
            return await call(entry.runtime_data)
        except AutomatioAuthError as error:
            entry.async_start_reauth(hass)
            raise HomeAssistantError(str(error)) from error
        except AutomatioError as error:
            raise HomeAssistantError(str(error)) from error

    async def run_task(call: ServiceCall) -> ServiceResponse:
        task = await guarded(lambda api: api.run_task(call.data["goal"], call.data["max_wait_minutes"] * 60))
        return {
            "task_id": task["jobId"],
            "status": task.get("status"),
            "answer": task.get("result") or "",
            "credits_spent": task.get("creditsSpent") or 0,
        }

    async def search_web(call: ServiceCall) -> ServiceResponse:
        found = await guarded(lambda api: api.search(call.data["query"], call.data.get("country"), call.data.get("language")))
        return {
            "results": [
                {"title": r.get("title") or "", "url": r.get("url") or "", "description": r.get("description") or ""}
                for r in found[: call.data["max_results"]]
            ]
        }

    async def read_page(call: ServiceCall) -> ServiceResponse:
        page = await guarded(lambda api: api.read_page(call.data[CONF_URL]))
        text = page.get("content") or ""
        limit = call.data["max_characters"]
        return {"title": page.get("title") or "", "text": text[:limit], "cut": len(text) > limit}

    hass.services.async_register(DOMAIN, "run_task", run_task, RUN_TASK, SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "search_web", search_web, SEARCH_WEB, SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "read_page", read_page, READ_PAGE, SupportsResponse.ONLY)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AutomatioConfigEntry) -> bool:
    """Check the key and keep a client."""
    client = AutomatioClient(async_get_clientsession(hass), entry.data[CONF_API_KEY])
    try:
        await client.me()
    except AutomatioAuthError as error:
        raise ConfigEntryAuthFailed(str(error)) from error
    except AutomatioError as error:
        raise ConfigEntryNotReady(str(error)) from error
    entry.runtime_data = client
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AutomatioConfigEntry) -> bool:
    """Nothing is left running."""
    return True

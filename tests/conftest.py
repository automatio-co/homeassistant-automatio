import pytest

from homeassistant.const import CONF_API_KEY
from pytest_homeassistant_custom_component.common import MockConfigEntry

# Imported before Home Assistant starts, so that "custom_components" is this folder.
from custom_components.automatio import api

API = "https://automatio.ai/api/v1"


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    """Let Home Assistant load the integration of this repository."""


@pytest.fixture(autouse=True)
def _no_waiting(monkeypatch):
    monkeypatch.setattr(api, "POLL_SECONDS", 0)


@pytest.fixture
async def entry(hass, aioclient_mock):
    aioclient_mock.get(f"{API}/me", json={"key": {"id": "k1"}})
    entry = MockConfigEntry(domain="automatio", data={CONF_API_KEY: "test-key"}, unique_id="k1")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry

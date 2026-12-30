import pytest
import voluptuous as vol

from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_API_KEY
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.setup import async_setup_component

from .conftest import API


async def act(hass, name, data):
    return await hass.services.async_call("automatio", name, data, blocking=True, return_response=True)


async def test_setup_and_unload(hass, entry):
    assert entry.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError):
        await act(hass, "search_web", {"query": "tea"})


async def test_form(hass, aioclient_mock):
    form = await hass.config_entries.flow.async_init("automatio", context={"source": SOURCE_USER})
    aioclient_mock.get(f"{API}/me", status=401, json={"error": "Invalid API key."})
    again = await hass.config_entries.flow.async_configure(form["flow_id"], {CONF_API_KEY: "wrong"})
    assert again["errors"] == {"base": "invalid_auth"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API}/me", json={"key": {"id": "k1"}})
    done = await hass.config_entries.flow.async_configure(form["flow_id"], {CONF_API_KEY: " right "})
    assert done["type"] is FlowResultType.CREATE_ENTRY and done["data"] == {CONF_API_KEY: "right"}


async def test_same_key_twice(hass, entry):
    form = await hass.config_entries.flow.async_init("automatio", context={"source": SOURCE_USER})
    done = await hass.config_entries.flow.async_configure(form["flow_id"], {CONF_API_KEY: "test-key"})
    assert done["reason"] == "already_configured"


async def test_run_task(hass, entry, aioclient_mock):
    aioclient_mock.post(f"{API}/agent", status=202, json={"jobId": "j1", "status": "running"})
    aioclient_mock.get(f"{API}/agent/j1", json={"jobId": "j1", "status": "completed", "result": "Paper", "creditsSpent": 9})
    answer = await act(hass, "run_task", {"goal": "Which bin?"})
    assert answer == {"task_id": "j1", "status": "completed", "answer": "Paper", "credits_spent": 9}
    start = next(c for c in aioclient_mock.mock_calls if c[0].lower() == "post")
    assert start[2]["goal"] == "Which bin?" and start[2]["idempotencyKey"].startswith("homeassistant-")
    assert start[3]["Authorization"] == "Bearer test-key"


async def test_search_and_page(hass, entry, aioclient_mock):
    aioclient_mock.post(f"{API}/tools/web_search", json={"success": True, "data": {"results": [{"title": "A", "url": "https://a.example"}, {"title": "B"}]}})
    aioclient_mock.post(f"{API}/tools/web_read_url", json={"success": True, "data": {"title": "T", "content": "x" * 300}})
    found = await act(hass, "search_web", {"query": "tea", "max_results": 1, "country": "EE"})
    assert found == {"results": [{"title": "A", "url": "https://a.example", "description": ""}]}
    assert aioclient_mock.mock_calls[-1][2] == {"query": "tea", "country": "ee"}
    page = await act(hass, "read_page", {"url": "https://a.example", "max_characters": 100})
    assert page == {"title": "T", "text": "x" * 100, "cut": True}
    with pytest.raises(vol.Invalid):
        await act(hass, "search_web", {"query": "  "})


async def test_a_refusal_is_shown(hass, entry, aioclient_mock):
    aioclient_mock.post(f"{API}/tools/web_search", status=402, json={"error": "No credits.", "remedy": {"action": "Add credits."}})
    with pytest.raises(HomeAssistantError, match=r"No credits\. Add credits\."):
        await act(hass, "search_web", {"query": "tea"})


async def test_a_removed_key_asks_for_a_new_one(hass, entry, aioclient_mock):
    aioclient_mock.post(f"{API}/tools/web_search", status=401, json={"error": "Invalid API key."})
    with pytest.raises(HomeAssistantError):
        await act(hass, "search_web", {"query": "tea"})
    await hass.async_block_till_done()
    flow = next(f for f in hass.config_entries.flow.async_progress() if f["context"]["source"] == SOURCE_REAUTH)
    done = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_API_KEY: "new-key"})
    assert done["reason"] == "reauth_successful" and entry.data == {CONF_API_KEY: "new-key"}
    await hass.async_block_till_done()


async def test_in_an_automation(hass, entry, aioclient_mock):
    """The answer reaches the next step of a script, as in the README."""
    aioclient_mock.post(f"{API}/agent", status=202, json={"jobId": "j1", "status": "running"})
    aioclient_mock.get(f"{API}/agent/j1", json={"status": "completed", "result": "Paper"})
    sent = []
    hass.services.async_register("notify", "phone", lambda call: sent.append(call.data["message"]))
    assert await async_setup_component(hass, "script", {"script": {"bins": {"sequence": [
        {"action": "automatio.run_task", "data": {"goal": "Which bin?"}, "response_variable": "result"},
        {"action": "notify.phone", "data": {"message": "{{ result.answer }}"}},
    ]}}})
    await hass.services.async_call("script", "bins", blocking=True)
    assert sent == ["Paper"]

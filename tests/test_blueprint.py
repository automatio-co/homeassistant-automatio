"""Runs the blueprint as an automation."""

from datetime import timedelta
from pathlib import Path
import shutil
from unittest.mock import patch

import pytest

from homeassistant.components.mobile_app import device_action
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from .conftest import API

ROOT = Path(__file__).resolve().parent.parent / "blueprints/automation/automatio"


@pytest.fixture
def config_dir(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    shutil.copytree(ROOT, tmp_path / "blueprints/automation/automatio")
    return tmp_path


@pytest.mark.parametrize(
    ("result", "only_news", "told"),
    [
        ("Paper, on Tuesday.", False, "Paper, on Tuesday."),
        ("NOTHING.", True, None),
        ("NOTHING", False, "NOTHING"),
        ("A power cut on Friday.", True, "A power cut on Friday."),
        ("", False, "No answer this time (completed)."),
    ],
)
async def test_ask_at_a_set_time(hass, config_dir, entry, aioclient_mock, result, only_news, told):
    aioclient_mock.post(f"{API}/agent", status=202, json={"jobId": "j1", "status": "running"})
    aioclient_mock.get(f"{API}/agent/j1", json={"jobId": "j1", "status": "completed", "result": result})
    phone = async_mock_service(hass, "notify", "mobile_app_phone")
    more = async_mock_service(hass, "test", "speak")
    at = dt_util.now() + timedelta(minutes=5)
    with (
        # The phone is not real; the step that talks to it goes through its real schema and code.
        patch.object(device_action, "webhook_id_from_device_id", return_value="w1"),
        patch.object(device_action, "get_notify_service", return_value="mobile_app_phone"),
        patch(
            "homeassistant.components.device_automation.action.async_validate_device_automation_config",
            side_effect=lambda hass, config, *_: device_action.ACTION_SCHEMA(config),
        ),
    ):
        assert await async_setup_component(
            hass,
            "automation",
            {
                "automation": {
                    "use_blueprint": {
                        "path": "automatio/ask_at_a_set_time.yaml",
                        "input": {
                            "question": "Which bins go out?",
                            "at": at.strftime("%H:%M:%S"),
                            "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
                            "phone": "a-phone",
                            "only_news": only_news,
                            "more_actions": [{"action": "test.speak", "data": {"text": "{{ answer }}"}}],
                        },
                    }
                }
            },
        )
        await hass.async_block_till_done()
        assert hass.states.get(hass.states.async_entity_ids("automation")[0]).state == "on"
        async_fire_time_changed(hass, at + timedelta(seconds=1))
        await hass.async_block_till_done(wait_background_tasks=True)
        # Ends the timer of the next day.
        await hass.services.async_call("automation", "turn_off", {"entity_id": "all"}, blocking=True)
    start = next(c for c in aioclient_mock.mock_calls if c[0].lower() == "post")
    assert start[2]["goal"].startswith("Which bins go out?")
    assert ("NOTHING" in start[2]["goal"]) is only_news
    assert [(c.data["title"], c.data["message"]) for c in phone] == ([("Automatio", told)] if told else [])
    assert [c.data["text"] for c in more] == ([told] if told else [])

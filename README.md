# Automatio for Home Assistant

[![validate](https://github.com/automatio-co/homeassistant-automatio/actions/workflows/validate.yml/badge.svg)](https://github.com/automatio-co/homeassistant-automatio/actions/workflows/validate.yml)

Ask an AI agent something from an automation and use the answer in the next step. [Automatio](https://automatio.ai) searches the web, reads pages and writes back.

| Action | What it does | Returns |
|---|---|---|
| `automatio.run_task` | Gives an agent a task in plain words | `answer`, `status`, `task_id`, `credits_spent` |
| `automatio.search_web` | Searches the web | `results`: `title`, `url`, `description` |
| `automatio.read_page` | Reads a page as Markdown | `title`, `text`, `cut` |

## Example

Every Sunday evening, find out which bins go out and send it to a phone:

```yaml
alias: Bins this week
triggers:
  - trigger: time
    at: "19:00:00"
conditions:
  - condition: time
    weekday: [sun]
actions:
  - action: automatio.run_task
    data:
      goal: >
        Which waste bins are collected this week at Example Street 5, Tallinn?
        Today is {{ now().date() }}. Answer in one short sentence.
    response_variable: bins
  - action: notify.mobile_app_phone
    data:
      message: "{{ bins.answer if bins.status == 'completed' else 'No answer this week.' }}"
```

## Install

[![Open this repository in HACS on your Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=automatio-co&repository=homeassistant-automatio&category=integration)

1. Press the button above and download **Automatio**. Without the button: in HACS, open the menu, choose **Custom repositories**, add `https://github.com/automatio-co/homeassistant-automatio` as an integration and download **Automatio**. Or copy `custom_components/automatio` into your `custom_components` folder.
2. Restart Home Assistant.
3. Create an API key at [automatio.ai/integrations](https://automatio.ai/integrations?tab=api-keys). For tasks, allow agent runs for the key.
4. Go to **Settings, Devices & services, Add integration**, choose **Automatio** and enter the key.

## Good to know

- Calls spend credits of your Automatio account. An account is free to start, with 1,000 credits and no card. A search or a page costs 1 credit; a task costs what the agent uses. See [prices](https://automatio.ai/pricing).
- A task can take minutes. The automation waits, 10 minutes unless you set `max_wait_minutes`. After that the action returns `status: running` and the task goes on in Automatio.
- The integration sends only what you write into an action: a goal, a query or an address. It does not send states or names of your devices by itself. See the [privacy policy](https://automatio.ai/privacy).
- The agent cannot control your home.

To remove it, delete the entry under **Devices & services**, then the download in HACS.

Questions: support@automatio.ai. License: MIT.

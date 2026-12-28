"""Tests for riding out TickTick's brief server errors."""

from collections.abc import Awaitable, Callable

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from .conftest import (
    ENTITY_ID,
    INBOX_DATA,
    INBOX_DATA_URL,
    PROJECT_DATA_URL,
    PROJECTS_URL,
    TASK,
    project_data,
    reset_api,
)

SERVER_ERROR = {"status": 500, "json": {"errorCode": "unknown_exception"}}
BREAD = {**TASK, "id": "task2", "title": "Bread"}


def _answers(*answers: dict) -> Callable[..., Awaitable[AiohttpClientMockResponse]]:
    """Answer successive requests with the given responses, repeating the last."""
    remaining = list(answers)

    async def answer(method, url, data) -> AiohttpClientMockResponse:
        kwargs = remaining.pop(0) if len(remaining) > 1 else remaining[0]
        return AiohttpClientMockResponse(method, url, **kwargs)

    return answer


def _fetches(aioclient_mock: AiohttpClientMocker, url: str) -> int:
    return sum(
        1 for call in aioclient_mock.mock_calls if call[0] == "GET" and str(call[1]) == url
    )


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_brief_server_error_is_retried(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A list that fails once and then answers is updated without a warning."""
    reset_api(aioclient_mock)
    aioclient_mock.get(
        PROJECT_DATA_URL,
        side_effect=_answers(SERVER_ERROR, {"json": project_data(TASK, BREAD)}),
    )

    await _refresh(hass, setup_integration)

    assert _fetches(aioclient_mock, PROJECT_DATA_URL) == 2
    assert hass.states.get(ENTITY_ID).state == "2"
    assert "Could not update TickTick list" not in caplog.text


async def test_lasting_server_error_is_tried_twice(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A list that keeps failing is given up on after its second try."""
    reset_api(aioclient_mock)
    aioclient_mock.get(PROJECT_DATA_URL, **SERVER_ERROR)

    await _refresh(hass, setup_integration)

    assert _fetches(aioclient_mock, PROJECT_DATA_URL) == 2
    assert hass.states.get(ENTITY_ID).state == "1"
    assert "Could not update TickTick list Groceries" in caplog.text


async def test_failing_list_overview_keeps_the_lists(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When the list overview fails, the lists from the last update are fetched."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(PROJECTS_URL, **SERVER_ERROR)
    aioclient_mock.get(INBOX_DATA_URL, json=INBOX_DATA)
    aioclient_mock.get(PROJECT_DATA_URL, json=project_data(TASK, BREAD))

    await _refresh(hass, setup_integration)
    await _refresh(hass, setup_integration)

    coordinator = setup_integration.runtime_data
    assert coordinator.last_update_success
    # Still available, and its tasks were brought up to date
    assert hass.states.get(ENTITY_ID).state == "2"
    # Warned about once, not on every poll
    assert caplog.text.count("Could not fetch the TickTick lists") == 1

    # Once the overview answers again, a later failure warns again
    reset_api(aioclient_mock)
    aioclient_mock.get(PROJECT_DATA_URL, json=project_data(TASK, BREAD))
    await _refresh(hass, setup_integration)
    assert not coordinator.project_list_failing


async def test_failing_list_overview_at_start_retries_setup(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    credentials: None,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """With no earlier lists to fall back on, set-up is tried again later."""
    aioclient_mock.get(PROJECTS_URL, **SERVER_ERROR)

    assert not await hass.config_entries.async_setup(config_entry.entry_id)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert _fetches(aioclient_mock, PROJECTS_URL) == 2


async def test_gateway_error_page_is_retried(
    hass: HomeAssistant,
    setup_integration: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """A 502 that comes as an HTML page is retried like any server error."""
    reset_api(aioclient_mock)
    aioclient_mock.get(
        PROJECT_DATA_URL,
        side_effect=_answers(
            {"status": 502, "text": "<html>Bad Gateway</html>"},
            {"json": project_data(TASK, BREAD)},
        ),
    )

    await _refresh(hass, setup_integration)

    assert hass.states.get(ENTITY_ID).state == "2"

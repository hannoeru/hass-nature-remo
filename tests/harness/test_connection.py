"""Check timeouts, retries, and the rate limit through Home Assistant."""

import time
from datetime import timedelta
from http import HTTPStatus

import pytest
from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from tests.harness.cloud import API_URL, Cloud
from tests.harness.payloads import APPLIANCES_URL, DEVICES_URL

AC = "climate.living_room_nature_remo_living_ac"
AC_URL = f"{API_URL}/appliances/appliance-ac/aircon_settings"


@pytest.fixture(autouse=True)
def _no_retry_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("custom_components.nature_remo.api._GET_RETRY_DELAYS", (0, 0))


def _requests(aioclient_mock, url: str) -> int:
    return sum(str(call[1]) == url for call in aioclient_mock.mock_calls)


@pytest.mark.parametrize(
    ("reset_in", "wait"),
    [
        pytest.param(200, 200, id="reset-time"),
        pytest.param(-30, 60, id="reset-in-the-past"),
        pytest.param(86400, 300, id="clock-is-wrong"),
        pytest.param(None, 60, id="no-header"),
    ],
)
async def test_poll_waits_for_the_rate_limit_to_reset(
    hass, cloud: Cloud, aioclient_mock, freezer, reset_in: int | None, wait: int
) -> None:
    """A refused poll sends one request, and the next poll comes after the reset."""
    await cloud.setup()
    headers = {} if reset_in is None else {"X-Rate-Limit-Reset": str(int(time.time()) + reset_in)}
    aioclient_mock.clear_requests()
    aioclient_mock.get(APPLIANCES_URL, status=HTTPStatus.TOO_MANY_REQUESTS, headers=headers)
    aioclient_mock.get(DEVICES_URL, json=[])

    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(aioclient_mock.mock_calls) == 1
    assert cloud.state(AC).state == "unavailable"

    cloud.serve()
    elapsed = 61 if reset_in and 60 < reset_in < 300 else 0
    freezer.tick(timedelta(seconds=wait - elapsed - 5))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.mock_calls == []

    freezer.tick(timedelta(seconds=10))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert cloud.state(AC).state == "cool"


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param({"exc": TimeoutError()}, id="timeout"),
        pytest.param({"exc": ClientError("reset")}, id="dropped"),
        pytest.param({"status": HTTPStatus.TOO_MANY_REQUESTS}, id="rate-limit"),
        pytest.param({"status": HTTPStatus.BAD_GATEWAY}, id="server-error"),
        pytest.param({"status": HTTPStatus.UNAUTHORIZED}, id="rejected-token"),
        pytest.param({"text": "<html>"}, id="not-json"),
    ],
)
async def test_failed_command_is_reported_and_not_repeated(
    cloud: Cloud, aioclient_mock, failure
) -> None:
    await cloud.setup()
    aioclient_mock.post(AC_URL, **failure)

    with pytest.raises(HomeAssistantError):
        await cloud.act("climate.set_fan_mode", AC, fan_mode="auto")

    assert _requests(aioclient_mock, AC_URL) == 1
    assert cloud.state(AC).state == "cool"


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        ({"exc": TimeoutError()}, "Nature Remo did not answer in time"),
        (
            {"status": HTTPStatus.TOO_MANY_REQUESTS},
            "Nature Remo received too many requests. Try again in 60 seconds",
        ),
    ],
)
async def test_failed_command_says_what_to_do(
    cloud: Cloud, aioclient_mock, failure, message: str
) -> None:
    await cloud.setup()
    aioclient_mock.post(AC_URL, **failure)

    with pytest.raises(HomeAssistantError) as error:
        await cloud.act("climate.set_fan_mode", AC, fan_mode="auto")

    assert str(error.value) == message


@pytest.mark.parametrize(
    ("failure", "requests"),
    [
        pytest.param({"exc": TimeoutError()}, 3, id="timeout"),
        pytest.param({"exc": ClientError("reset")}, 3, id="dropped"),
        pytest.param({"status": HTTPStatus.BAD_GATEWAY}, 3, id="server-error"),
        pytest.param({"status": HTTPStatus.NOT_FOUND}, 1, id="client-error"),
        pytest.param({"text": "<html>"}, 1, id="not-json"),
    ],
)
async def test_failed_poll_is_retried_only_when_that_can_help(
    hass, cloud: Cloud, aioclient_mock, failure, requests: int
) -> None:
    aioclient_mock.get(APPLIANCES_URL, **failure)
    cloud.entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(cloud.entry.entry_id)

    assert cloud.entry.state is ConfigEntryState.SETUP_RETRY
    assert _requests(aioclient_mock, APPLIANCES_URL) == requests

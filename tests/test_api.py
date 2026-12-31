"""Check the requests that the Nature Remo client sends."""

import pytest
from aiohttp import ClientError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.nature_remo.api import NatureRemoAPI
from custom_components.nature_remo.exceptions import NatureRemoError
from tests.harness.payloads import APPLIANCES_URL


async def test_get_succeeds_after_a_dropped_connection(
    hass, aioclient_mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("custom_components.nature_remo.api._GET_RETRY_DELAYS", (0, 0))
    session = async_get_clientsession(hass)
    answers = iter([ClientError("reset"), None])
    send = session.request

    def request(*args, **kwargs):
        if (error := next(answers)) is not None:
            raise error
        return send(*args, **kwargs)

    monkeypatch.setattr(session, "request", request)
    aioclient_mock.get(APPLIANCES_URL, json=[])

    assert await NatureRemoAPI("token", session).get("/appliances") == []


async def test_requests_have_a_timeout(hass, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without one, a request can hang for the five minutes that aiohttp allows."""
    session = async_get_clientsession(hass)
    timeouts = []

    def request(*args, timeout, **kwargs):
        timeouts.append(timeout.total)
        raise ClientError

    monkeypatch.setattr(session, "request", request)

    with pytest.raises(NatureRemoError):
        await NatureRemoAPI("token", session).post("/signals/1/send", {})

    assert timeouts == [10]

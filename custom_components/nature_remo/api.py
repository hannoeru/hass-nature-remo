"""Client for the Nature Remo Cloud API."""

import asyncio
import logging
from typing import Any

from aiohttp import ClientError, ClientResponseError, ClientSession
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError

_LOGGER = logging.getLogger(__name__)
_RESOURCE = "https://api.nature.global/1"
_GET_ATTEMPTS = 3
_GET_RETRY_DELAYS = (0.5, 1.0)


class NatureRemoAPI:
    """Nature Remo API client."""

    def __init__(self, access_token: str, session: ClientSession) -> None:
        """Initialize the client."""
        self._access_token = access_token
        self._session = session

    async def get(self, path: str) -> Any:
        """Request data."""
        return await self._request_json("GET", path)

    async def post(self, path: str, data: dict[str, str]) -> Any:
        """Send a command."""
        _LOGGER.debug("Trying to request post:%s, data:%s", path, data)
        return await self._request_json("POST", path, data=data)

    async def _request_json(self, method: str, path: str, **kwargs: Any) -> Any:
        """Request JSON from the Nature Remo API.

        GET polls are retried on a dropped connection, HTTP 429, or HTTP 5xx.
        POST is not retried: an IR or air-conditioner command may already have
        been accepted when the response is lost.
        """
        headers = {"Authorization": f"Bearer {self._access_token}"}
        attempts = _GET_ATTEMPTS if method == "GET" else 1
        for attempt in range(attempts):
            try:
                async with self._session.request(
                    method,
                    f"{_RESOURCE}{path}",
                    headers=headers,
                    **kwargs,
                ) as response:
                    response.raise_for_status()
                    return await response.json()
            except ClientError as err:
                if isinstance(err, ClientResponseError) and err.status == 401:
                    raise ConfigEntryAuthFailed("Nature Remo rejected the access token") from err
                if attempt + 1 >= attempts or not _retryable_get_error(err):
                    raise HomeAssistantError(f"{method} {path} failed: {err}") from err
                delay = _GET_RETRY_DELAYS[attempt]
                _LOGGER.debug(
                    "Retrying Nature Remo %s %s in %ss after %s",
                    method,
                    path,
                    delay,
                    err,
                )
                await asyncio.sleep(delay)
        raise HomeAssistantError(f"{method} {path} failed")


def _retryable_get_error(err: ClientError) -> bool:
    """Return true when a GET failure is worth another attempt."""
    if isinstance(err, ClientResponseError):
        return err.status == 429 or err.status >= 500
    return True

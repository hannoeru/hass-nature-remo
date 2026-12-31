"""Client for the Nature Remo Cloud API."""

import asyncio
import logging
import time
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from aiohttp import ClientError, ClientResponseError, ClientSession, ClientTimeout
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError

_LOGGER = logging.getLogger(__name__)
_RESOURCE = "https://api.nature.global/1"
_TIMEOUT = ClientTimeout(total=10)
_GET_RETRY_DELAYS = (0.5, 1.0)
_MIN_RATE_LIMIT_WAIT = 60
_RATE_LIMIT_WINDOW = 300


class NatureRemoRateLimitError(HomeAssistantError):
    """Nature Remo refused a request, because the account used up its requests."""

    def __init__(self, retry_after: int) -> None:
        """Keep the seconds until the next request can succeed."""
        super().__init__(f"Nature Remo rate limit reached. Try again in {retry_after} seconds")
        self.retry_after = retry_after


class NatureRemoAPI:
    """Nature Remo API client."""

    def __init__(self, access_token: str, session: ClientSession) -> None:
        """Initialize the client."""
        self._access_token = access_token
        self._session = session

    async def get(self, path: str) -> Any:
        """Request data. Retry a dropped connection, a timeout, or a server error."""
        for delay in _GET_RETRY_DELAYS:
            try:
                return await self._request("GET", path)
            except (ClientError, TimeoutError) as err:
                if isinstance(err, ClientResponseError) and err.status < 500:
                    raise _request_error("GET", path, err) from err
                _LOGGER.debug("Retrying Nature Remo GET %s in %ss after %r", path, delay, err)
                await asyncio.sleep(delay)
        try:
            return await self._request("GET", path)
        except (ClientError, TimeoutError) as err:
            raise _request_error("GET", path, err) from err

    async def post(self, path: str, data: dict[str, str]) -> Any:
        """Send a command once, because a lost response does not mean a lost command."""
        _LOGGER.debug("Sending Nature Remo POST %s with %s", path, data)
        try:
            return await self._request("POST", path, data=data)
        except (ClientError, TimeoutError) as err:
            raise _request_error("POST", path, err) from err

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        """Send one request, and translate the refusals that callers act on."""
        async with self._session.request(
            method,
            f"{_RESOURCE}{path}",
            headers={"Authorization": f"Bearer {self._access_token}"},
            timeout=_TIMEOUT,
            **kwargs,
        ) as response:
            if response.status == HTTPStatus.UNAUTHORIZED:
                raise ConfigEntryAuthFailed("Nature Remo rejected the access token")
            if response.status == HTTPStatus.TOO_MANY_REQUESTS:
                raise NatureRemoRateLimitError(_rate_limit_wait(response.headers))
            response.raise_for_status()
            try:
                return await response.json()
            except ValueError as err:
                raise HomeAssistantError(f"{method} {path} did not return JSON") from err


def _request_error(method: str, path: str, err: Exception) -> HomeAssistantError:
    reason = "timed out" if isinstance(err, TimeoutError) else f"failed: {err}"
    return HomeAssistantError(f"{method} {path} {reason}")


def _rate_limit_wait(headers: Mapping[str, str]) -> int:
    """Return the seconds until the limit resets.

    The reset time is absolute, so the limits also cover a clock that is wrong.
    """
    try:
        wait = int(headers["X-Rate-Limit-Reset"]) - int(time.time())
    except KeyError, ValueError:
        return _MIN_RATE_LIMIT_WAIT
    return min(max(wait, _MIN_RATE_LIMIT_WAIT), _RATE_LIMIT_WINDOW)

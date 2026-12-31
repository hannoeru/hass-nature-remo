"""Load the integration against a Nature Remo account that a test can change."""

from typing import Any

from homeassistant.const import CONF_ACCESS_TOKEN
from homeassistant.core import HomeAssistant, State
from pytest_homeassistant.common import MockConfigEntry

from custom_components.nature_remo.const import CONF_COOL_TEMP, CONF_HEAT_TEMP, DOMAIN
from tests.harness.payloads import (
    ACCOUNT,
    ACCOUNT_URL,
    APPLIANCES_URL,
    DEVICES_URL,
    sample_appliances_and_devices,
)

API_URL = "https://api.nature.global/1"


class Cloud:
    """A Nature Remo account behind the mocked HTTP client."""

    def __init__(self, hass: HomeAssistant, aioclient_mock: Any) -> None:
        self._hass = hass
        self._mock = aioclient_mock
        appliances, self.devices = sample_appliances_and_devices()
        self.appliances = {appliance["id"]: appliance for appliance in appliances}
        self.account = dict(ACCOUNT)
        self.entry = MockConfigEntry(
            domain=DOMAIN,
            version=2,
            data={CONF_ACCESS_TOKEN: "test-token"},
            options={CONF_COOL_TEMP: 28.0, CONF_HEAT_TEMP: 20.0},
            unique_id=ACCOUNT["id"],
        )

    def serve(self) -> None:
        """Answer the next polls with the current account."""
        self._mock.clear_requests()
        self._mock.get(APPLIANCES_URL, json=list(self.appliances.values()))
        self._mock.get(DEVICES_URL, json=self.devices)
        self._mock.get(ACCOUNT_URL, json=self.account)

    async def setup(self) -> None:
        """Set up the config entry."""
        self.serve()
        self.entry.add_to_hass(self._hass)
        assert await self._hass.config_entries.async_setup(self.entry.entry_id)
        await self._hass.async_block_till_done()

    async def poll(self) -> None:
        """Poll the current account."""
        self.serve()
        await self.entry.runtime_data.async_refresh()
        await self._hass.async_block_till_done()

    def respond(self, path: str, payload: Any) -> None:
        """Answer the commands to a path."""
        self._mock.post(f"{API_URL}{path}", json=payload)

    @property
    def commands(self) -> list[tuple[str, dict[str, str]]]:
        """Return the path and data of every command since the last poll."""
        return [
            (str(call[1]).removeprefix(API_URL), call[2] or {})
            for call in self._mock.mock_calls
            if call[0].upper() == "POST"
        ]

    def state(self, entity_id: str) -> State:
        """Return a state that must exist."""
        state = self._hass.states.get(entity_id)
        assert state is not None, entity_id
        return state

    async def act(self, action: str, entity_id: str, **data: Any) -> None:
        """Run an action on an entity."""
        domain, service = action.split(".")
        await self._hass.services.async_call(
            domain, service, {"entity_id": entity_id, **data}, blocking=True
        )

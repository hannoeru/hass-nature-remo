"""Coordinator that polls Nature Remo."""

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NatureRemoAPI, NatureRemoRateLimitError
from .const import DOMAIN, UPDATE_INTERVAL
from .models import Appliance, NatureRemoData, parse_all, parse_appliance, parse_device

_LOGGER = logging.getLogger(__name__)

type NatureRemoConfigEntry = ConfigEntry[NatureRemoCoordinator]


class NatureRemoCoordinator(DataUpdateCoordinator[NatureRemoData]):
    """Poll the appliances and devices of one Nature Remo account."""

    config_entry: NatureRemoConfigEntry

    def __init__(
        self, hass: HomeAssistant, config_entry: NatureRemoConfigEntry, api: NatureRemoAPI
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.api = api
        self._malformed: set[str] = set()

    async def _async_update_data(self) -> NatureRemoData:
        """Fetch and parse the appliances and devices."""
        appliances = await self._async_get_list("/appliances")
        devices = await self._async_get_list("/devices")

        malformed: dict[str, Exception] = {}
        data = NatureRemoData(
            appliances=parse_all(appliances, parse_appliance, malformed),
            devices=parse_all(devices, parse_device, malformed),
        )
        for item_id in malformed.keys() - self._malformed:
            _LOGGER.warning(
                "Skipping Nature Remo item %s, because its data is not as expected: %r",
                item_id,
                malformed[item_id],
            )
        self._malformed = set(malformed)
        return data

    async def _async_get_list(self, path: str) -> list[Any]:
        try:
            items = await self.api.get(path)
        except ConfigEntryAuthFailed:
            raise
        except NatureRemoRateLimitError as err:
            raise UpdateFailed(str(err), retry_after=err.retry_after) from err
        except HomeAssistantError as err:
            raise UpdateFailed(f"Error communicating with Nature Remo API: {err}") from err
        if not isinstance(items, list):
            raise UpdateFailed(f"Nature Remo did not return a list for {path}")
        return items

    @callback
    def async_update_appliance(self, appliance: Appliance) -> None:
        """Apply the state that a command returned, without waiting for the next poll."""
        self.data.appliances[appliance.id] = appliance
        self.async_update_listeners()

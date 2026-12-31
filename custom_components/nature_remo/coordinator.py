"""Coordinator that polls Nature Remo."""

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NatureRemoAPI
from .const import DOMAIN, UPDATE_INTERVAL
from .exceptions import NatureRemoError, NatureRemoRateLimitError
from .models import (
    Appliance,
    NatureRemoData,
    find_ids,
    parse_all,
    parse_appliance,
    parse_device,
)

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
        self.responses: dict[str, Any] = {}
        self._malformed: set[str] = set()

    async def _async_update_data(self) -> NatureRemoData:
        """Fetch and parse the appliances and devices."""
        appliances = await self._async_get_list("/appliances")
        devices = await self._async_get_list("/devices")

        malformed: dict[str, Exception] = {}
        data = NatureRemoData(
            appliances=parse_all(appliances, parse_appliance, malformed),
            devices=parse_all(devices, parse_device, malformed),
            ids=find_ids([*appliances, *devices]),
        )
        self._async_register_remos(data)
        self._async_remove_stale(data)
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
            items = self.responses[path] = await self.api.get(path)
            if not isinstance(items, list):
                raise NatureRemoError("unexpected_response")
        except NatureRemoError as err:
            raise UpdateFailed(
                translation_domain=err.translation_domain,
                translation_key=err.translation_key,
                translation_placeholders=err.translation_placeholders,
                retry_after=(
                    err.retry_after if isinstance(err, NatureRemoRateLimitError) else None
                ),
            ) from err
        return items

    @callback
    def _async_register_remos(self, data: NatureRemoData) -> None:
        """Register every Nature Remo, because appliances refer to it."""
        device_registry = dr.async_get(self.hass)
        remos = {appliance.device.id: appliance.device for appliance in data.appliances.values()}
        for remo in (remos | data.devices).values():
            firmware_version = remo.firmware_version
            device_registry.async_get_or_create(
                config_entry_id=self.config_entry.entry_id,
                identifiers={(DOMAIN, remo.id)},
                name=remo.name or "Unknown Device",
                manufacturer="Nature Remo",
                model=firmware_version.split("/", 1)[0] if firmware_version else "Nature Remo",
                serial_number=remo.serial_number,
                sw_version=firmware_version or "Unknown Version",
            )

    @callback
    def async_get_remo(self, device_id: str) -> dr.DeviceEntry:
        """Return the registry entry of a Nature Remo in the current data."""
        remo = dr.async_get(self.hass).async_get_device_by_identifier(
            (DOMAIN, device_id), self.config_entry.entry_id
        )
        assert remo is not None
        return remo

    @callback
    def _async_remove_stale(self, data: NatureRemoData) -> None:
        """Remove the entities and devices of items that left the account."""
        entry_id = self.config_entry.entry_id
        entity_registry = er.async_get(self.hass)
        for entity in er.async_entries_for_config_entry(entity_registry, entry_id):
            if not data.has_source_of(entity.unique_id):
                entity_registry.async_remove(entity.entity_id)
        device_registry = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(device_registry, entry_id):
            if not any(data.has_source_of(item_id) for _, item_id in device.identifiers):
                device_registry.async_remove_device(device.id)

    @callback
    def async_update_appliance(self, appliance: Appliance) -> None:
        """Apply the state that a command returned, without waiting for the next poll."""
        self.data.appliances[appliance.id] = appliance
        self.async_update_listeners()

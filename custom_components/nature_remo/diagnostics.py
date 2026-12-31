"""Diagnostics for the Nature Remo integration."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_ACCESS_TOKEN
from homeassistant.core import HomeAssistant

from .coordinator import NatureRemoConfigEntry

TO_REDACT = {
    CONF_ACCESS_TOKEN,
    "bt_mac_address",
    "mac_address",
    "serial_number",
    "title",
    "unique_id",
    "users",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NatureRemoConfigEntry
) -> dict[str, Any]:
    """Return the entry and the latest API responses, without personal data."""
    coordinator = entry.runtime_data
    return async_redact_data(
        {
            "entry": entry.as_dict(),
            "last_update_success": coordinator.last_update_success,
            "responses": coordinator.responses,
        },
        TO_REDACT,
    )

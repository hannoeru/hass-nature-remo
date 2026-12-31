"""The Nature Remo integration."""

import logging

import voluptuous as vol
from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.const import CONF_ACCESS_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import NatureRemoAPI
from .const import CONF_COOL_TEMP, CONF_HEAT_TEMP, DEFAULT_COOL_TEMP, DEFAULT_HEAT_TEMP, DOMAIN
from .coordinator import NatureRemoConfigEntry, NatureRemoCoordinator
from .models import parse_account

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.CLIMATE,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.LIGHT,
    Platform.MEDIA_PLAYER,
]

CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Required(CONF_ACCESS_TOKEN): cv.string,
                vol.Optional(CONF_COOL_TEMP, default=DEFAULT_COOL_TEMP): vol.Coerce(int),
                vol.Optional(CONF_HEAT_TEMP, default=DEFAULT_HEAT_TEMP): vol.Coerce(int),
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Import a YAML configuration."""
    if DOMAIN in config:
        hass.async_create_task(
            hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_IMPORT},
                data=dict(config[DOMAIN]),
            )
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: NatureRemoConfigEntry) -> bool:
    """Set up Nature Remo from a config entry."""
    api = NatureRemoAPI(entry.data[CONF_ACCESS_TOKEN], async_get_clientsession(hass))
    coordinator = NatureRemoCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    if entry.unique_id == DOMAIN:
        await _async_set_account_id(hass, entry, api)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: NatureRemoConfigEntry) -> bool:
    """Move the default temperatures of version 1 from the data to the options."""
    if entry.version == 1:
        temperatures = {
            key: entry.data[key] for key in (CONF_COOL_TEMP, CONF_HEAT_TEMP) if key in entry.data
        }
        hass.config_entries.async_update_entry(
            entry,
            version=2,
            data={CONF_ACCESS_TOKEN: entry.data[CONF_ACCESS_TOKEN]},
            options={**temperatures, **entry.options},
        )
    return True


async def _async_set_account_id(
    hass: HomeAssistant, entry: NatureRemoConfigEntry, api: NatureRemoAPI
) -> None:
    """Replace the unique ID that every account shared in version 1.

    A failure does not stop the setup. The next setup tries again.
    """
    try:
        account = parse_account(await api.get("/users/me"))
    except (HomeAssistantError, KeyError, TypeError) as err:
        _LOGGER.warning("Could not read the Nature Remo account ID: %r", err)
        return
    hass.config_entries.async_update_entry(entry, unique_id=account.id)


async def async_unload_entry(hass: HomeAssistant, entry: NatureRemoConfigEntry) -> bool:
    """Unload a Nature Remo config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

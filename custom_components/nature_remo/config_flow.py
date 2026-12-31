"""Config flow for the Nature Remo integration."""

import logging
from collections.abc import Mapping
from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_ACCESS_TOKEN, UnitOfTemperature
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import NumberSelector, NumberSelectorConfig, NumberSelectorMode

from .api import NatureRemoAPI
from .const import CONF_COOL_TEMP, CONF_HEAT_TEMP, DEFAULT_COOL_TEMP, DEFAULT_HEAT_TEMP, DOMAIN
from .coordinator import NatureRemoConfigEntry
from .models import Account, parse_account

_LOGGER = logging.getLogger(__name__)

TOKEN_SCHEMA = probatio.Schema({probatio.Required(CONF_ACCESS_TOKEN): str})

TEMPERATURE_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=16,
        max=30,
        mode=NumberSelectorMode.BOX,
        unit_of_measurement=UnitOfTemperature.CELSIUS,
    )
)
OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_COOL_TEMP, default=DEFAULT_COOL_TEMP): TEMPERATURE_SELECTOR,
        probatio.Required(CONF_HEAT_TEMP, default=DEFAULT_HEAT_TEMP): TEMPERATURE_SELECTOR,
    }
)


class NatureRemoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Nature Remo."""

    VERSION = 2

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: NatureRemoConfigEntry) -> NatureRemoOptionsFlow:
        """Return the options flow."""
        return NatureRemoOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for an access token."""
        errors: dict[str, str] = {}
        if user_input is not None:
            account, errors = await self._async_get_account(user_input[CONF_ACCESS_TOKEN])
            if account is not None:
                self._async_abort_entries_match(user_input)
                await self.async_set_unique_id(account.id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=account.title, data=user_input)

        return self.async_show_form(step_id="user", data_schema=TOKEN_SCHEMA, errors=errors)

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Import a YAML configuration when nothing is set up yet."""
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")

        account, errors = await self._async_get_account(import_data[CONF_ACCESS_TOKEN])
        if account is None:
            return self.async_abort(reason=errors["base"])

        await self.async_set_unique_id(account.id)
        return self.async_create_entry(
            title=account.title,
            data={CONF_ACCESS_TOKEN: import_data[CONF_ACCESS_TOKEN]},
            options={
                CONF_COOL_TEMP: import_data[CONF_COOL_TEMP],
                CONF_HEAT_TEMP: import_data[CONF_HEAT_TEMP],
            },
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start reauthentication after Nature Remo rejects the token."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new access token of the same account."""
        errors: dict[str, str] = {}
        if user_input is not None:
            account, errors = await self._async_get_account(user_input[CONF_ACCESS_TOKEN])
            if account is not None:
                entry = self._get_reauth_entry()
                await self.async_set_unique_id(account.id)
                if entry.unique_id != DOMAIN:
                    self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry, unique_id=account.id, data_updates=user_input
                )

        return self.async_show_form(
            step_id="reauth_confirm", data_schema=TOKEN_SCHEMA, errors=errors
        )

    async def _async_get_account(self, access_token: str) -> tuple[Account | None, dict[str, str]]:
        """Return the account that the token belongs to, or the errors for the form."""
        api = NatureRemoAPI(access_token, async_get_clientsession(self.hass))
        try:
            return parse_account(await api.get("/users/me")), {}
        except ConfigEntryAuthFailed:
            return None, {"base": "invalid_auth"}
        except HomeAssistantError:
            return None, {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected error while checking the Nature Remo access token")
            return None, {"base": "unknown"}


class NatureRemoOptionsFlow(OptionsFlowWithReload):
    """Change the default temperatures."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show and save the default temperatures."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )

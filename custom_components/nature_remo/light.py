"""Support for Nature Remo lights."""

import logging
from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import NatureRemoConfigEntry
from .entity import NatureRemoApplianceEntity, async_add_discovered_entities
from .models import Light, parse_light_state

_LOGGER = logging.getLogger(__name__)

BUTTON_ON_PRIORITY = ("on", "on-favorite", "on-100", "onoff", "power")
BUTTON_OFF_PRIORITY = ("off", "onoff", "power")

ATTR_BRIGHTNESS_PERCENT = "brightness_percent"
ATTR_LAST_BUTTON = "last_button"
ATTR_BUTTONS = "buttons"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NatureRemoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Nature Remo light appliances."""
    coordinator = entry.runtime_data
    async_add_discovered_entities(
        entry,
        async_add_entities,
        lambda data: (
            NatureRemoLight(coordinator, appliance)
            for appliance in data.appliances.values()
            if isinstance(appliance, Light)
        ),
    )


class NatureRemoLight(NatureRemoApplianceEntity[Light], LightEntity):
    """Representation of a Nature Remo light appliance."""

    _attr_assumed_state = True
    _attr_color_mode = ColorMode.ONOFF

    @property
    def supported_color_modes(self) -> set[ColorMode]:
        """Return supported color modes."""
        return {ColorMode.ONOFF}

    @property
    def is_on(self) -> bool | None:
        """Return true if the light is on."""
        return self.appliance.state.is_on

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return Nature Remo-specific light state."""
        state = self.appliance.state
        attributes: dict[str, Any] = {ATTR_BUTTONS: list(self.appliance.buttons)}
        if state.brightness:
            attributes[ATTR_BRIGHTNESS_PERCENT] = state.brightness
        if state.last_button:
            attributes[ATTR_LAST_BUTTON] = state.last_button
        return attributes

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on."""
        await self._post_button(BUTTON_ON_PRIORITY)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the light off."""
        await self._post_button(BUTTON_OFF_PRIORITY)

    async def _post_button(self, candidates: Iterable[str]) -> None:
        """Post the first available light button from the candidate list."""
        button = next((name for name in candidates if name in self.appliance.buttons), None)
        if button is None:
            raise HomeAssistantError(
                f"No matching Nature Remo light button found for {self.appliance.nickname}"
            )

        _LOGGER.debug("Sending light button %s for %s", button, self.appliance.id)
        state = await self._async_command(
            f"/appliances/{self.appliance.id}/light", {"button": button}, parse_light_state
        )
        self.coordinator.async_update_appliance(replace(self.appliance, state=state))

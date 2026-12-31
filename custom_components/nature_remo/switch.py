"""Support for Nature Remo IR switches."""

import logging
from collections.abc import Iterable
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .coordinator import NatureRemoConfigEntry
from .entity import NatureRemoApplianceEntity, async_add_discovered_entities
from .models import InfraredAppliance

_LOGGER = logging.getLogger(__name__)

SIGNAL_IMAGE_ON = "ico_on"
SIGNAL_IMAGE_OFF = "ico_off"
SIGNAL_IMAGE_TOGGLE = "ico_io"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NatureRemoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Nature Remo generic IR switches."""
    coordinator = entry.runtime_data
    async_add_discovered_entities(
        entry,
        async_add_entities,
        lambda data: (
            NatureRemoSwitch(coordinator, appliance)
            for appliance in data.appliances.values()
            if isinstance(appliance, InfraredAppliance) and _has_switch_signal(appliance)
        ),
    )


def _has_switch_signal(appliance: InfraredAppliance) -> bool:
    """Return whether the signals can act as a switch."""
    images = {signal.image for signal in appliance.signals}
    return bool(images & {SIGNAL_IMAGE_ON, SIGNAL_IMAGE_OFF, SIGNAL_IMAGE_TOGGLE})


class NatureRemoSwitch(NatureRemoApplianceEntity[InfraredAppliance], SwitchEntity, RestoreEntity):
    """Representation of a generic Nature Remo IR appliance as a switch."""

    _attr_assumed_state = True
    _attr_is_on = False

    async def async_added_to_hass(self) -> None:
        """Restore the assumed on/off state from the previous run."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        self._attr_is_on = last_state is not None and last_state.state == STATE_ON

    @property
    def available(self) -> bool:
        """Return whether the last poll succeeded and this switch has IR signals."""
        return super().available and _has_switch_signal(self.appliance)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on the IR appliance."""
        await self._send_first_signal((SIGNAL_IMAGE_ON, SIGNAL_IMAGE_TOGGLE))
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off the IR appliance."""
        await self._send_first_signal((SIGNAL_IMAGE_OFF, SIGNAL_IMAGE_TOGGLE))
        self._attr_is_on = False
        self.async_write_ha_state()

    async def _send_first_signal(self, images: Iterable[str]) -> None:
        """Send the first matching IR signal by image name."""
        for image in images:
            for signal in self.appliance.signals:
                if signal.image == image:
                    _LOGGER.debug("Sending IR signal %s for %s", signal.id, self.appliance.id)
                    await self.coordinator.api.post(f"/signals/{signal.id}/send", {})
                    return

        raise HomeAssistantError(
            f"No matching Nature Remo IR signal found for {self.appliance.nickname}"
        )

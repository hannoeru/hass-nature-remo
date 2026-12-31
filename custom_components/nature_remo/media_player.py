"""Support for Nature Remo TVs."""

import logging
from collections.abc import Iterable
from dataclasses import replace

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerState,
)
from homeassistant.components.media_player.const import MediaPlayerEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .coordinator import NatureRemoConfigEntry
from .entity import NatureRemoApplianceEntity, async_add_discovered_entities
from .models import Television, parse_tv_input

_LOGGER = logging.getLogger(__name__)

ASSUMED_STATES = (
    MediaPlayerState.IDLE,
    MediaPlayerState.OFF,
    MediaPlayerState.PAUSED,
    MediaPlayerState.PLAYING,
)

INPUT_TO_SOURCE = {
    "t": "terrestrial",
    "bs": "BS",
    "cs": "CS",
}
SOURCE_TO_INPUT = {source: input_id for input_id, source in INPUT_TO_SOURCE.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NatureRemoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Nature Remo TV appliances."""
    coordinator = entry.runtime_data
    async_add_discovered_entities(
        entry,
        async_add_entities,
        lambda data: (
            NatureRemoTV(coordinator, appliance)
            for appliance in data.appliances.values()
            if isinstance(appliance, Television)
        ),
    )


class NatureRemoTV(NatureRemoApplianceEntity[Television], MediaPlayerEntity, RestoreEntity):
    """Representation of a Nature Remo TV appliance."""

    _attr_assumed_state = True
    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_state: MediaPlayerState | None = None

    async def async_added_to_hass(self) -> None:
        """Restore the assumed state from the previous run."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state in ASSUMED_STATES:
            self._attr_state = MediaPlayerState(last_state.state)

    @property
    def source(self) -> str | None:
        """Return the current input source."""
        input_id = self.appliance.input
        return INPUT_TO_SOURCE.get(input_id, input_id) if input_id else None

    @property
    def source_list(self) -> list[str]:
        """Return available input sources."""
        return [
            INPUT_TO_SOURCE.get(input_id, input_id)
            for button in self.appliance.buttons
            if (input_id := button.removeprefix("input-")) != button
        ]

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        """Flag supported media player features."""
        return _supported_features(self.appliance.buttons)

    async def async_turn_on(self) -> None:
        """Turn on the TV using the power button."""
        await self._post_button("power")
        if self._attr_state in (None, MediaPlayerState.OFF):
            self._attr_state = MediaPlayerState.IDLE
        self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        """Turn off the TV using the power button."""
        await self._post_button("power")
        self._attr_state = MediaPlayerState.OFF
        self.async_write_ha_state()

    async def async_select_source(self, source: str) -> None:
        """Select a TV input source."""
        input_id = SOURCE_TO_INPUT.get(source, source)
        await self._post_button(f"input-{input_id}")
        self.coordinator.async_update_appliance(replace(self.appliance, input=input_id))

    async def async_mute_volume(self, mute: bool) -> None:
        """Mute or unmute volume using the TV mute button."""
        await self._post_button("mute")
        self._attr_is_volume_muted = mute
        self.async_write_ha_state()

    async def async_volume_up(self) -> None:
        """Turn volume up."""
        await self._post_button("vol-up")
        self._attr_is_volume_muted = False
        self.async_write_ha_state()

    async def async_volume_down(self) -> None:
        """Turn volume down."""
        await self._post_button("vol-down")
        self._attr_is_volume_muted = False
        self.async_write_ha_state()

    async def async_media_play(self) -> None:
        """Send play."""
        await self._post_button("play")
        self._attr_state = MediaPlayerState.PLAYING
        self.async_write_ha_state()

    async def async_media_pause(self) -> None:
        """Send pause."""
        await self._post_button("pause")
        self._attr_state = MediaPlayerState.PAUSED
        self.async_write_ha_state()

    async def async_media_stop(self) -> None:
        """Send stop."""
        await self._post_button("stop")
        self._attr_state = MediaPlayerState.IDLE
        self.async_write_ha_state()

    async def async_media_previous_track(self) -> None:
        """Send previous."""
        await self._post_button("prev")
        self.async_write_ha_state()

    async def async_media_next_track(self) -> None:
        """Send next."""
        await self._post_button("next")
        self.async_write_ha_state()

    async def _post_button(self, button: str) -> None:
        """Post a TV button command."""
        if button not in self.appliance.buttons:
            raise HomeAssistantError(
                f"Nature Remo TV button {button} is not available for {self.appliance.nickname}"
            )

        _LOGGER.debug("Sending TV button %s for %s", button, self.appliance.id)
        input_id = await self._async_command(
            f"/appliances/{self.appliance.id}/tv", {"button": button}, parse_tv_input
        )
        if input_id is not None:
            self.coordinator.async_update_appliance(replace(self.appliance, input=input_id))


def _supported_features(buttons: Iterable[str]) -> MediaPlayerEntityFeature:
    """Return Home Assistant media player features supported by the TV buttons."""
    features = MediaPlayerEntityFeature(0)
    if "power" in buttons:
        features |= MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
    if any(button.startswith("input-") for button in buttons):
        features |= MediaPlayerEntityFeature.SELECT_SOURCE
    if "mute" in buttons:
        features |= MediaPlayerEntityFeature.VOLUME_MUTE
    if "vol-up" in buttons and "vol-down" in buttons:
        features |= MediaPlayerEntityFeature.VOLUME_STEP
    if "play" in buttons:
        features |= MediaPlayerEntityFeature.PLAY
    if "pause" in buttons:
        features |= MediaPlayerEntityFeature.PAUSE
    if "stop" in buttons:
        features |= MediaPlayerEntityFeature.STOP
    if "prev" in buttons:
        features |= MediaPlayerEntityFeature.PREVIOUS_TRACK
    if "next" in buttons:
        features |= MediaPlayerEntityFeature.NEXT_TRACK
    return features

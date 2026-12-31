"""Support for Nature Remo AC."""

import logging
from typing import Any

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import ATTR_HVAC_MODE, ClimateEntityFeature, HVACMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util.unit_conversion import TemperatureConverter
from propcache.api import cached_property

from . import CONF_COOL_TEMP, CONF_HEAT_TEMP, DOMAIN, NatureRemoAPI, NatureRemoBase

_LOGGER = logging.getLogger(__name__)

MODE_HA_TO_REMO = {
    HVACMode.AUTO: "auto",
    HVACMode.FAN_ONLY: "blow",
    HVACMode.COOL: "cool",
    HVACMode.DRY: "dry",
    HVACMode.HEAT: "warm",
    HVACMode.OFF: "power-off",
}

MODE_REMO_TO_HA: dict[str, HVACMode] = {
    "auto": HVACMode.AUTO,
    "blow": HVACMode.FAN_ONLY,
    "cool": HVACMode.COOL,
    "dry": HVACMode.DRY,
    "warm": HVACMode.HEAT,
    "power-off": HVACMode.OFF,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Nature Remo AC."""
    _LOGGER.debug("Setting up climate platform.")
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    api = hass.data[DOMAIN][entry.entry_id]["api"]
    config = hass.data[DOMAIN][entry.entry_id]["config"]
    appliances = coordinator.data["appliances"]
    async_add_entities(
        [
            NatureRemoAC(coordinator, api, appliance, config)
            for appliance in appliances.values()
            if appliance["type"] == "AC"
        ]
    )


class NatureRemoAC(NatureRemoBase, ClimateEntity):
    """Implementation of a Nature Remo E sensor."""

    _enable_turn_on_off_backwards_compatibility = False

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        api: NatureRemoAPI,
        appliance: dict[str, Any],
        config: dict[str, Any],
    ) -> None:
        super().__init__(coordinator, appliance)
        self._api: NatureRemoAPI = api
        self._default_temp: dict[HVACMode, float] = {
            HVACMode.COOL: config[CONF_COOL_TEMP],
            HVACMode.HEAT: config[CONF_HEAT_TEMP],
        }
        self._modes = appliance["aircon"]["range"]["modes"]
        self._attr_native_temperature_unit = (
            UnitOfTemperature.FAHRENHEIT
            if appliance["aircon"].get("tempUnit") == "f"
            else UnitOfTemperature.CELSIUS
        )
        self._hvac_mode: HVACMode | None = None
        self._current_temperature: float | None = None
        self._target_temperature: float | None = None
        self._remo_mode: str | None = None
        self._fan_mode: str | None = None
        self._swing_mode: str | None = None
        self._last_target_temperature: dict[str, str | None] = {v: None for v in MODE_REMO_TO_HA}
        self._update(appliance["settings"], self._remo_device())

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """Return the features that the current mode has options for."""
        features = ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        mode = self._modes[self._remo_mode]
        if any(mode["temp"]):
            features |= ClimateEntityFeature.TARGET_TEMPERATURE
        if any(mode["vol"]):
            features |= ClimateEntityFeature.FAN_MODE
        if any(mode["dir"]):
            features |= ClimateEntityFeature.SWING_MODE
        return features

    @property
    def native_current_temperature(self) -> float | None:
        """Return the current temperature."""
        return self._current_temperature

    @property
    def min_temp(self) -> float:
        """Return the minimum temperature."""
        temp_range = self._current_mode_temp_range()
        if not temp_range:
            return super().min_temp
        return min(temp_range)

    @property
    def max_temp(self) -> float:
        """Return the maximum temperature."""
        temp_range = self._current_mode_temp_range()
        if not temp_range:
            return super().max_temp
        return max(temp_range)

    @property
    def native_target_temperature(self) -> float | None:
        """Return the temperature we try to reach."""
        _LOGGER.debug("Current target temperature: %s", self._target_temperature)
        return self._target_temperature

    @property
    def target_temperature_step(self) -> float:
        """Return the supported step of target temperature."""
        temp_range = self._current_mode_temp_range()
        if len(temp_range) >= 2:
            # determine step from the gap of first and second temperature
            step = round(temp_range[1] - temp_range[0], 1)
            if step in [1.0, 0.5]:  # valid steps
                return step
        return 1

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return hvac operation ie. heat, cool mode."""
        return self._hvac_mode

    @cached_property
    def hvac_modes(self) -> list[HVACMode]:
        """Return the list of available operation modes."""
        remo_modes = list(self._modes.keys())
        ha_modes = [MODE_REMO_TO_HA[mode] for mode in remo_modes]
        ha_modes.append(HVACMode.OFF)
        return ha_modes

    @property
    def fan_mode(self) -> str | None:
        """Return the fan setting."""
        return self._fan_mode

    @property
    def fan_modes(self) -> list[str]:
        """List of available fan modes."""
        return self._modes[self._remo_mode]["vol"]

    @property
    def swing_mode(self) -> str | None:
        """Return the swing setting."""
        return self._swing_mode

    @property
    def swing_modes(self) -> list[str]:
        """List of available swing modes."""
        return self._modes[self._remo_mode]["dir"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return device specific state attributes."""
        return {
            "previous_target_temperature": self._last_target_temperature,
        }

    async def async_turn_off(self) -> None:
        """Turn the entity off."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_turn_on(self) -> None:
        """Turn the entity on."""
        if self._remo_mode is None:
            # if the mode is unknown, set to the default mode
            await self.async_set_hvac_mode(HVACMode.COOL)
        else:
            await self.async_set_hvac_mode(MODE_REMO_TO_HA[self._remo_mode])

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set new target temperature."""
        target_temp = kwargs.get(ATTR_TEMPERATURE)
        if target_temp is None:
            return
        _LOGGER.debug("Set temperature: %s", target_temp)
        hvac_mode = kwargs.get(ATTR_HVAC_MODE)
        if hvac_mode is None:
            await self._post(self._temperature_data(self._remo_mode, target_temp))
            return
        self._valid_mode_or_raise("hvac", hvac_mode, self.hvac_modes)
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
            return
        mode = MODE_HA_TO_REMO[hvac_mode]
        await self._post({"operation_mode": mode, **self._temperature_data(mode, target_temp)})

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set new target hvac mode."""
        _LOGGER.debug("Set hvac mode: %s", hvac_mode)
        mode = MODE_HA_TO_REMO[hvac_mode]
        if mode == MODE_HA_TO_REMO[HVACMode.OFF]:
            await self._post({"button": mode})
            return
        data = {"operation_mode": mode}
        last_temp = self._last_target_temperature.get(mode)
        default_temp = self._default_temp.get(hvac_mode)
        if last_temp is not None:
            data["temperature"] = last_temp
        elif default_temp is not None:
            data |= self._temperature_data(mode, self._from_celsius(default_temp))
        await self._post(data)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Set new target fan mode."""
        _LOGGER.debug("Set fan mode: %s", fan_mode)
        await self._post({"air_volume": fan_mode})

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        """Set new target swing operation."""
        _LOGGER.debug("Set swing mode: %s", swing_mode)
        await self._post({"air_direction": swing_mode})

    def _update(self, ac_settings: dict[str, Any], device: dict[str, Any] | None = None) -> None:
        # hold this to determin the ac mode while it's turned-off
        self._remo_mode = ac_settings["mode"]
        try:
            self._target_temperature = float(ac_settings["temp"])
            self._last_target_temperature[self._remo_mode] = ac_settings["temp"]
        except KeyError, ValueError:
            self._target_temperature = None

        if ac_settings["button"] == MODE_HA_TO_REMO[HVACMode.OFF]:
            self._hvac_mode = HVACMode.OFF
        else:
            self._hvac_mode = MODE_REMO_TO_HA[self._remo_mode]

        self._fan_mode = ac_settings["vol"] or None
        self._swing_mode = ac_settings["dir"] or None

        if device is not None:
            try:
                self._current_temperature = self._from_celsius(
                    float(device["newest_events"]["te"]["val"])
                )
            except KeyError, TypeError, ValueError:
                self._current_temperature = None

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        appliance = (self.coordinator.data.get("appliances") or {}).get(self._appliance_id)
        if appliance is None:
            self.async_write_ha_state()
            return
        self._update(appliance["settings"], self._remo_device())
        self.async_write_ha_state()

    async def _post(self, data: dict[str, Any]) -> None:
        response = await self._api.post(f"/appliances/{self._appliance_id}/aircon_settings", data)
        self._update(response)
        self.async_write_ha_state()

    def _remo_device(self) -> dict[str, Any] | None:
        """Return the Remo with its sensor readings, which the appliance payload omits."""
        return (self.coordinator.data.get("devices") or {}).get(self._device["id"])

    def _from_celsius(self, temperature: float) -> float:
        return TemperatureConverter.convert(
            temperature, UnitOfTemperature.CELSIUS, self.native_temperature_unit
        )

    def _temperature_data(self, mode: str | None, temperature: float) -> dict[str, str]:
        """Return the nearest temperature the mode accepts, as Nature Remo writes it."""
        options = [option for option in self._modes[mode]["temp"] if option]
        if not options:
            return {}
        return {"temperature": min(options, key=lambda option: abs(float(option) - temperature))}

    def _current_mode_temp_range(self) -> list[float]:
        temp_range = self._modes[self._remo_mode]["temp"]
        return list(map(float, filter(None, temp_range)))

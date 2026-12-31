"""Support for Nature Remo AC."""

import logging
from dataclasses import replace
from typing import Any

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import ATTR_HVAC_MODE, ClimateEntityFeature, HVACMode
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import CONF_COOL_TEMP, CONF_HEAT_TEMP, DEFAULT_COOL_TEMP, DEFAULT_HEAT_TEMP
from .coordinator import NatureRemoConfigEntry, NatureRemoCoordinator
from .entity import NatureRemoApplianceEntity, async_add_discovered_entities
from .models import AirConditioner, AirConditionerMode, parse_ac_settings

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1

MODE_REMO_TO_HA: dict[str, HVACMode] = {
    "auto": HVACMode.AUTO,
    "blow": HVACMode.FAN_ONLY,
    "cool": HVACMode.COOL,
    "dry": HVACMode.DRY,
    "warm": HVACMode.HEAT,
}
MODE_HA_TO_REMO = {ha_mode: remo_mode for remo_mode, ha_mode in MODE_REMO_TO_HA.items()}
BUTTON_POWER_OFF = "power-off"
NO_OPTIONS = AirConditionerMode(
    temperatures=(), fan_modes=(), swing_modes=(), horizontal_swing_modes=()
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NatureRemoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Nature Remo air conditioners."""
    coordinator = entry.runtime_data
    async_add_discovered_entities(
        entry,
        async_add_entities,
        lambda data: (
            NatureRemoAC(coordinator, appliance)
            for appliance in data.appliances.values()
            if isinstance(appliance, AirConditioner)
        ),
    )


class NatureRemoAC(NatureRemoApplianceEntity[AirConditioner], ClimateEntity):
    """Representation of a Nature Remo air conditioner."""

    _attr_name = None

    def __init__(self, coordinator: NatureRemoCoordinator, appliance: AirConditioner) -> None:
        """Initialize the air conditioner."""
        options = coordinator.config_entry.options
        self._default_temp: dict[HVACMode, float] = {
            HVACMode.COOL: options.get(CONF_COOL_TEMP, DEFAULT_COOL_TEMP),
            HVACMode.HEAT: options.get(CONF_HEAT_TEMP, DEFAULT_HEAT_TEMP),
        }
        self._last_target_temperature: dict[str, str | None] = dict.fromkeys(MODE_REMO_TO_HA)
        super().__init__(coordinator, appliance)

    def _set_appliance(self, appliance: AirConditioner) -> None:
        """Take over the latest data, and remember the target temperature of the mode."""
        super()._set_appliance(appliance)
        settings = appliance.settings
        if settings.mode is not None and settings.temperature is not None:
            self._last_target_temperature[settings.mode] = settings.temperature

    @property
    def _mode(self) -> AirConditionerMode:
        """Return the options of the current mode, also while the power is off."""
        mode = self.appliance.settings.mode
        return self.appliance.modes[mode] if mode is not None else NO_OPTIONS

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """Return the features that the current mode has options for."""
        features = ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        if self._mode.temperatures:
            features |= ClimateEntityFeature.TARGET_TEMPERATURE
        if self._mode.fan_modes:
            features |= ClimateEntityFeature.FAN_MODE
        if self._mode.swing_modes:
            features |= ClimateEntityFeature.SWING_MODE
        if self._mode.horizontal_swing_modes:
            features |= ClimateEntityFeature.SWING_HORIZONTAL_MODE
        return features

    @property
    def native_temperature_unit(self) -> str:
        """Return the unit the air conditioner works in."""
        if self.appliance.is_fahrenheit:
            return UnitOfTemperature.FAHRENHEIT
        return UnitOfTemperature.CELSIUS

    @property
    def native_current_temperature(self) -> float | None:
        """Return the temperature that the Nature Remo measures."""
        device = self.coordinator.data.devices.get(self.appliance.device.id)
        if device is None or (temperature := device.readings.get("te")) is None:
            return None
        return self._from_celsius(temperature)

    @property
    def min_temp(self) -> float:
        """Return the minimum temperature."""
        temperatures = self._mode.temperatures
        return min(map(float, temperatures)) if temperatures else super().min_temp

    @property
    def max_temp(self) -> float:
        """Return the maximum temperature."""
        temperatures = self._mode.temperatures
        return max(map(float, temperatures)) if temperatures else super().max_temp

    @property
    def native_target_temperature(self) -> float | None:
        """Return the temperature we try to reach."""
        temperature = self.appliance.settings.temperature
        return float(temperature) if temperature is not None else None

    @property
    def target_temperature_step(self) -> float:
        """Return the gap between the first two temperatures when Home Assistant supports it."""
        temperatures = self._mode.temperatures
        if len(temperatures) >= 2:
            step = round(float(temperatures[1]) - float(temperatures[0]), 1)
            if step in (0.5, 1.0):
                return step
        return 1

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return the current mode."""
        settings = self.appliance.settings
        if settings.is_off:
            return HVACMode.OFF
        return MODE_REMO_TO_HA[settings.mode] if settings.mode is not None else None

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Return the available modes."""
        return [*(MODE_REMO_TO_HA[mode] for mode in self.appliance.modes), HVACMode.OFF]

    @property
    def fan_mode(self) -> str | None:
        """Return the fan setting."""
        return self.appliance.settings.fan_mode

    @property
    def fan_modes(self) -> list[str]:
        """Return the fan modes of the current mode."""
        return list(self._mode.fan_modes)

    @property
    def swing_mode(self) -> str | None:
        """Return the swing setting."""
        return self.appliance.settings.swing_mode

    @property
    def swing_modes(self) -> list[str]:
        """Return the swing modes of the current mode."""
        return list(self._mode.swing_modes)

    @property
    def swing_horizontal_mode(self) -> str | None:
        """Return the horizontal swing setting."""
        return self.appliance.settings.horizontal_swing_mode

    @property
    def swing_horizontal_modes(self) -> list[str]:
        """Return the horizontal swing modes of the current mode."""
        return list(self._mode.horizontal_swing_modes)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the target temperature that each mode returns to."""
        return {"previous_target_temperature": self._last_target_temperature}

    async def async_turn_off(self) -> None:
        """Turn the entity off."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_turn_on(self) -> None:
        """Turn the entity on in its last mode, or in cool mode when that is not known."""
        mode = self.appliance.settings.mode
        if mode is None:
            mode = "cool" if "cool" in self.appliance.modes else next(iter(self.appliance.modes))
        await self.async_set_hvac_mode(MODE_REMO_TO_HA[mode])

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the target temperature, and the mode when the action has one."""
        temperature: float = kwargs[ATTR_TEMPERATURE]
        hvac_mode: HVACMode | None = kwargs.get(ATTR_HVAC_MODE)
        if hvac_mode is None:
            await self._post(self._temperature_data(self._mode, temperature))
            return
        self._valid_mode_or_raise("hvac", hvac_mode, self.hvac_modes)
        if hvac_mode is HVACMode.OFF:
            await self.async_turn_off()
            return
        mode = MODE_HA_TO_REMO[hvac_mode]
        await self._post(
            {
                "operation_mode": mode,
                **self._temperature_data(self.appliance.modes[mode], temperature),
            }
        )

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set the mode, with its last target temperature or the configured default."""
        if hvac_mode is HVACMode.OFF:
            await self._post({"button": BUTTON_POWER_OFF})
            return
        mode = MODE_HA_TO_REMO[hvac_mode]
        data = {"operation_mode": mode}
        if (last_temp := self._last_target_temperature[mode]) is not None:
            data["temperature"] = last_temp
        elif (default_temp := self._default_temp.get(hvac_mode)) is not None:
            data |= self._temperature_data(
                self.appliance.modes[mode], self._from_celsius(default_temp)
            )
        await self._post(data)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Set the fan mode."""
        await self._post({"air_volume": fan_mode})

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        """Set the swing mode."""
        await self._post({"air_direction": swing_mode})

    async def async_set_swing_horizontal_mode(self, swing_horizontal_mode: str) -> None:
        """Set the horizontal swing mode."""
        await self._post({"air_direction_h": swing_horizontal_mode})

    async def _post(self, data: dict[str, str]) -> None:
        """Send settings, and apply the settings in the response."""
        _LOGGER.debug("Sending air conditioner settings %s for %s", data, self.appliance.id)
        settings = await self._async_command(
            f"/appliances/{self.appliance.id}/aircon_settings",
            data,
            lambda response: parse_ac_settings(response, self.appliance.modes),
        )
        self.coordinator.async_update_appliance(replace(self.appliance, settings=settings))

    def _from_celsius(self, temperature: float) -> float:
        return TemperatureConverter.convert(
            temperature, UnitOfTemperature.CELSIUS, self.native_temperature_unit
        )

    def _temperature_data(self, mode: AirConditionerMode, temperature: float) -> dict[str, str]:
        """Return the nearest temperature the mode accepts, as Nature Remo writes it."""
        if not mode.temperatures:
            return {}
        return {
            "temperature": min(
                mode.temperatures, key=lambda option: abs(float(option) - temperature)
            )
        }

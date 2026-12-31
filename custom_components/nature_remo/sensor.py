"""Support for Nature Remo sensors and Nature Remo E smart meters."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.components.sensor.const import SensorDeviceClass, SensorStateClass
from homeassistant.const import LIGHT_LUX, PERCENTAGE, UnitOfEnergy, UnitOfPower, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import NatureRemoConfigEntry, NatureRemoCoordinator
from .echonet import (
    EPC_CUMULATIVE_CONSUMED_ENERGY,
    EPC_CUMULATIVE_RETURNED_ENERGY,
    EPC_MEASURED_INSTANTANEOUS_POWER,
    calculate_cumulative_energy,
)
from .entity import NatureRemoApplianceEntity, NatureRemoDeviceEntity
from .models import RemoDevice, SmartMeter


@dataclass(frozen=True, kw_only=True)
class MeterSensorDescription(SensorEntityDescription):
    """A smart meter sensor that reads one ECHONET Lite property."""

    epc: int
    name_suffix: str
    unique_id_suffix: str
    value_fn: Callable[[Mapping[int, float], int], float | None]


@dataclass(frozen=True, kw_only=True)
class RoomSensorDescription(SensorEntityDescription):
    """A Nature Remo sensor that reads one event. The key is part of the unique ID."""

    event: str
    name_suffix: str


POWER_SENSOR = MeterSensorDescription(
    key="power",
    name_suffix="Power",
    unique_id_suffix="",
    epc=EPC_MEASURED_INSTANTANEOUS_POWER,
    value_fn=lambda properties, epc: properties.get(epc),
    device_class=SensorDeviceClass.POWER,
    state_class=SensorStateClass.MEASUREMENT,
    native_unit_of_measurement=UnitOfPower.WATT,
)
ENERGY_SENSORS = (
    MeterSensorDescription(
        key="energy_consumed",
        name_suffix="Energy (Consumed)",
        unique_id_suffix="-cumulative-energy-consumed",
        epc=EPC_CUMULATIVE_CONSUMED_ENERGY,
        value_fn=calculate_cumulative_energy,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    ),
    MeterSensorDescription(
        key="energy_returned",
        name_suffix="Energy (Returned)",
        unique_id_suffix="-cumulative-energy-returned",
        epc=EPC_CUMULATIVE_RETURNED_ENERGY,
        value_fn=calculate_cumulative_energy,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    ),
)
ROOM_SENSORS = (
    RoomSensorDescription(
        key="temperature",
        event="te",
        name_suffix="Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    RoomSensorDescription(
        key="humidity",
        event="hu",
        name_suffix="Humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
    ),
    RoomSensorDescription(
        key="illuminance",
        event="il",
        name_suffix="Illuminance",
        device_class=SensorDeviceClass.ILLUMINANCE,
        native_unit_of_measurement=LIGHT_LUX,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NatureRemoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the smart meter and room sensors."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = []
    for appliance in coordinator.data.appliances.values():
        if isinstance(appliance, SmartMeter):
            entities.append(NatureRemoMeterSensor(coordinator, appliance, POWER_SENSOR))
            entities.extend(
                NatureRemoEnergySensor(coordinator, appliance, description)
                for description in ENERGY_SENSORS
                if description.epc in appliance.properties
            )
    for device in coordinator.data.devices.values():
        entities.extend(
            NatureRemoRoomSensor(coordinator, device, description)
            for description in ROOM_SENSORS
            if description.event in device.readings
        )
    async_add_entities(entities)


class NatureRemoMeterSensor(NatureRemoApplianceEntity[SmartMeter], SensorEntity):
    """A smart meter sensor."""

    entity_description: MeterSensorDescription

    def __init__(
        self,
        coordinator: NatureRemoCoordinator,
        appliance: SmartMeter,
        description: MeterSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, appliance)
        self.entity_description = description
        self._attr_unique_id = f"{appliance.id}{description.unique_id_suffix}"
        self._attr_name = f"{self._attr_name} {description.name_suffix}"

    @property
    def native_value(self) -> float | None:
        """Return the meter reading."""
        description = self.entity_description
        return description.value_fn(self.appliance.properties, description.epc)


class NatureRemoEnergySensor(NatureRemoMeterSensor):
    """A cumulative energy sensor, which only some meters report."""

    @property
    def available(self) -> bool:
        """Return whether the meter still reports the property."""
        return super().available and self.entity_description.epc in self.appliance.properties


class NatureRemoRoomSensor(NatureRemoDeviceEntity, SensorEntity):
    """A sensor of a Nature Remo."""

    entity_description: RoomSensorDescription

    def __init__(
        self,
        coordinator: NatureRemoCoordinator,
        device: RemoDevice,
        description: RoomSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, device)
        self.entity_description = description
        self._attr_unique_id = f"{device.id}-{description.key}"
        self._attr_name = f"{self._attr_name} {description.name_suffix}"

    @property
    def native_value(self) -> float | None:
        """Return the latest reading."""
        device = self.coordinator.data.devices.get(self._device_id)
        return device.readings.get(self.entity_description.event) if device else None

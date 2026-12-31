"""Base entities for the Nature Remo integration."""

from collections.abc import Callable
from typing import Any

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import NatureRemoCoordinator
from .models import Appliance, RemoDevice


def _device_info(device: RemoDevice) -> DeviceInfo:
    """Return registry info with the product name and the hardware serial separated."""
    return DeviceInfo(
        identifiers={(DOMAIN, device.id)},
        name=device.name or "Unknown Device",
        manufacturer="Nature Remo",
        model=device.firmware_version.split("/", 1)[0]
        if device.firmware_version
        else "Nature Remo",
        serial_number=device.serial_number,
        sw_version=device.firmware_version or "Unknown Version",
    )


class NatureRemoApplianceEntity[ApplianceT: Appliance](CoordinatorEntity[NatureRemoCoordinator]):
    """An entity of an appliance."""

    def __init__(self, coordinator: NatureRemoCoordinator, appliance: ApplianceT) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._attr_unique_id = appliance.id
        self._attr_name = f"Nature Remo {appliance.nickname}".strip()
        self._attr_device_info = _device_info(appliance.device)
        self._set_appliance(appliance)

    @property
    def available(self) -> bool:
        """Return whether the latest poll still includes the appliance."""
        return super().available and isinstance(
            self.coordinator.data.appliances.get(self.appliance.id), type(self.appliance)
        )

    def _set_appliance(self, appliance: ApplianceT) -> None:
        """Take over the latest data of the appliance."""
        self.appliance = appliance

    async def _async_command[T](
        self, path: str, data: dict[str, str], parse: Callable[[Any], T]
    ) -> T:
        """Send a command, and return the state in the response."""
        response = await self.coordinator.api.post(path, data)
        try:
            return parse(response)
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise HomeAssistantError(
                f"Nature Remo sent an unexpected response for {self.appliance.nickname}"
            ) from err

    @callback
    def _handle_coordinator_update(self) -> None:
        """Take over the latest data, and keep the last known data when there is none."""
        appliance = self.coordinator.data.appliances.get(self.appliance.id)
        if isinstance(appliance, type(self.appliance)):
            self._set_appliance(appliance)
        super()._handle_coordinator_update()


class NatureRemoDeviceEntity(CoordinatorEntity[NatureRemoCoordinator]):
    """An entity of a Nature Remo itself."""

    def __init__(self, coordinator: NatureRemoCoordinator, device: RemoDevice) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._device_id = device.id
        self._attr_name = f"Nature Remo {device.name}".strip()
        self._attr_device_info = _device_info(device)

    @property
    def available(self) -> bool:
        """Return whether the latest poll still includes the device."""
        return super().available and self._device_id in self.coordinator.data.devices

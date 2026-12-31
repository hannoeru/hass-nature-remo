"""Check the smart meter and room sensors in Home Assistant."""

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.nature_remo.const import DOMAIN
from tests.harness.cloud import Cloud

CONSUMED = "sensor.meter_nature_remo_meter_energy_consumed"
TEMPERATURE = "sensor.hall_nature_remo_hall_temperature"


def _properties(cloud: Cloud) -> list[dict[str, int]]:
    return cloud.appliances["appliance-meter"]["smart_meter"]["echonetlite_properties"]


async def test_energy_applies_the_unit_and_the_coefficient(cloud: Cloud) -> None:
    properties = _properties(cloud)
    properties[:] = [
        {"epc": 224, "val": 100},
        {"epc": 211, "val": 2},
        {"epc": 225, "val": 1},
        {"epc": 227, "val": 5},
    ]
    await cloud.setup()

    assert cloud.state(CONSUMED).state == "20.0"
    assert cloud.state("sensor.meter_nature_remo_meter_energy_returned").state == "1.0"
    assert cloud.state("sensor.meter_nature_remo_meter_power").state == "unknown"

    properties[0]["val"] = 110
    await cloud.poll()
    assert cloud.state(CONSUMED).state == "22.0"


async def test_energy_is_unavailable_when_the_meter_stops_reporting_it(cloud: Cloud) -> None:
    await cloud.setup()
    _properties(cloud).pop(1)

    await cloud.poll()

    assert cloud.state(CONSUMED).state == "unavailable"


async def test_sensors_have_the_metadata_that_statistics_need(cloud: Cloud) -> None:
    await cloud.setup()

    energy = cloud.state(CONSUMED).attributes
    assert (energy["device_class"], energy["state_class"]) == ("energy", "total_increasing")
    power = cloud.state("sensor.meter_nature_remo_meter_power").attributes
    assert (power["device_class"], power["state_class"]) == ("power", "measurement")
    for room_sensor in ("temperature", "humidity", "illuminance"):
        attributes = cloud.state(f"sensor.hall_nature_remo_hall_{room_sensor}").attributes
        assert (attributes["device_class"], attributes["state_class"]) == (
            room_sensor,
            "measurement",
        )


async def test_room_sensor_follows_the_device(cloud: Cloud) -> None:
    await cloud.setup()
    hall = cloud.devices[1]
    hall["newest_events"]["te"]["val"] = 22.5
    await cloud.poll()
    assert cloud.state(TEMPERATURE).state == "22.5"

    del hall["newest_events"]["te"]
    await cloud.poll()
    assert cloud.state(TEMPERATURE).state == "unknown"


async def test_unique_ids_stay_the_same(hass, cloud: Cloud) -> None:
    """Existing entities keep their history and settings."""
    _properties(cloud).append({"epc": 227, "val": 5})
    await cloud.setup()

    registry = er.async_get(hass)
    entries = er.async_entries_for_config_entry(registry, cloud.entry.entry_id)
    assert {entry.unique_id for entry in entries} == {
        "appliance-ac",
        "appliance-fan",
        "appliance-light",
        "appliance-tv",
        "appliance-meter",
        "appliance-meter-cumulative-energy-consumed",
        "appliance-meter-cumulative-energy-returned",
        "device-living-temperature",
        "device-living-humidity",
        "device-living-illuminance",
        "device-hall-temperature",
        "device-hall-humidity",
        "device-hall-illuminance",
    }


async def test_device_separates_the_model_and_the_serial_number(hass, cloud: Cloud) -> None:
    cloud.devices[1].update(name="", firmware_version=None, serial_number=None)
    await cloud.setup()
    registry = dr.async_get(hass)

    living = registry.async_get_device_by_identifier(
        (DOMAIN, "device-living"), cloud.entry.entry_id
    )
    assert living is not None
    assert (living.model, living.serial_number) == ("Remo", "SN-device-living")
    assert living.sw_version == "Remo/1.2.3"

    hall = registry.async_get_device_by_identifier((DOMAIN, "device-hall"), cloud.entry.entry_id)
    assert hall is not None
    assert (hall.name, hall.model) == ("Unknown Device", "Nature Remo")

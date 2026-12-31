"""Check the devices, names, and areas, also for an account that was set up before."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.nature_remo.const import DOMAIN
from tests.harness.cloud import Cloud


def _device(hass: HomeAssistant, cloud: Cloud, item_id: str) -> dr.DeviceEntry:
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, item_id), cloud.entry.entry_id
    )
    assert device is not None
    return device


async def test_appliance_is_a_device_behind_its_remo(hass: HomeAssistant, cloud: Cloud) -> None:
    await cloud.setup()

    air_conditioner = _device(hass, cloud, "appliance-ac")
    assert air_conditioner.name == "Living AC"
    assert air_conditioner.manufacturer == "daikin"
    assert air_conditioner.model == "Daikin AC 001"
    assert air_conditioner.via_device_id == _device(hass, cloud, "device-living").id
    assert air_conditioner.area_id is None


async def test_names_come_from_the_device_and_the_reading(cloud: Cloud) -> None:
    await cloud.setup()

    names = {
        entity_id: cloud.state(entity_id).name
        for entity_id in (
            "climate.living_ac",
            "sensor.meter_power",
            "sensor.meter_energy_consumed",
            "sensor.hall_temperature",
        )
    }

    assert names == {
        "climate.living_ac": "Living AC",
        "sensor.meter_power": "Meter Power",
        "sensor.meter_energy_consumed": "Meter Energy consumed",
        "sensor.hall_temperature": "Hall Temperature",
    }


async def test_update_keeps_entity_ids_and_areas(hass: HomeAssistant, cloud: Cloud) -> None:
    """Before, the entity of an appliance belonged to the device of its Remo."""
    cloud.entry.add_to_hass(hass)
    living_room = ar.async_get(hass).async_create("Living room")
    device_registry = dr.async_get(hass)
    remo = device_registry.async_get_or_create(
        config_entry_id=cloud.entry.entry_id,
        identifiers={(DOMAIN, "device-living")},
        name="Living Room",
    )
    device_registry.async_update_device(remo.id, area_id=living_room.id)
    entity_registry = er.async_get(hass)
    old = entity_registry.async_get_or_create(
        "climate",
        DOMAIN,
        "appliance-ac",
        config_entry=cloud.entry,
        device_id=remo.id,
        suggested_object_id="living_room_nature_remo_living_ac",
    )
    assert old.entity_id == "climate.living_room_nature_remo_living_ac"

    cloud.serve()
    assert await hass.config_entries.async_setup(cloud.entry.entry_id)
    await hass.async_block_till_done()

    entity = entity_registry.async_get(old.entity_id)
    assert entity is not None
    assert cloud.state(old.entity_id).state == "cool"
    air_conditioner = _device(hass, cloud, "appliance-ac")
    assert entity.device_id == air_conditioner.id
    assert air_conditioner.area_id == living_room.id
    assert _device(hass, cloud, "device-living").id == remo.id


async def test_area_of_the_user_is_kept(hass: HomeAssistant, cloud: Cloud) -> None:
    """The area of the Remo is only the start value of a new appliance device."""
    await cloud.setup()
    areas = ar.async_get(hass)
    registry = dr.async_get(hass)
    bedroom = areas.async_create("Bedroom")
    registry.async_update_device(_device(hass, cloud, "appliance-ac").id, area_id=bedroom.id)
    registry.async_update_device(
        _device(hass, cloud, "device-living").id, area_id=areas.async_create("Living room").id
    )

    await hass.config_entries.async_reload(cloud.entry.entry_id)
    await hass.async_block_till_done()

    assert _device(hass, cloud, "appliance-ac").area_id == bedroom.id


async def test_device_of_a_removed_appliance_is_removed(hass: HomeAssistant, cloud: Cloud) -> None:
    """Its Remo stays."""
    await cloud.setup()
    del cloud.appliances["appliance-tv"]

    await cloud.poll()

    identifiers = {
        item_id
        for device in dr.async_entries_for_config_entry(dr.async_get(hass), cloud.entry.entry_id)
        for _, item_id in device.identifiers
    }
    assert "appliance-tv" not in identifiers
    assert {"appliance-ac", "device-living"} <= identifiers


async def test_remo_that_is_renamed_in_the_app_is_renamed(
    hass: HomeAssistant, cloud: Cloud
) -> None:
    await cloud.setup()
    cloud.devices[1]["name"] = "Entrance"

    await cloud.poll()

    assert _device(hass, cloud, "device-hall").name == "Entrance"

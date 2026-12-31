"""Load Nature Remo in Home Assistant against a mocked cloud API."""

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, State
from pytest_homeassistant.common import mock_restore_cache

from tests.harness.cloud import Cloud
from tests.harness.payloads import APPLIANCES_URL


def _state(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


async def test_config_entry_creates_user_visible_entities(
    hass: HomeAssistant, cloud: Cloud, aioclient_mock
) -> None:
    """A configured account shows AC, energy, IR, light, TV, and room sensors."""
    await cloud.setup()
    entry = cloud.entry

    assert _state(hass, "climate.living_room_nature_remo_living_ac") == "cool"
    climate = hass.states.get("climate.living_room_nature_remo_living_ac")
    assert climate is not None
    assert climate.attributes["current_temperature"] == 24.0
    assert _state(hass, "sensor.meter_nature_remo_meter_power") == "450.0"
    assert _state(hass, "sensor.meter_nature_remo_meter_energy_consumed") == "100.0"
    assert _state(hass, "switch.living_room_nature_remo_fan") == "off"
    assert _state(hass, "light.living_room_nature_remo_ceiling") == "on"
    assert _state(hass, "media_player.living_room_nature_remo_tv") == "unknown"
    assert _state(hass, "sensor.hall_nature_remo_hall_temperature") == "21.5"
    assert _state(hass, "sensor.hall_nature_remo_hall_humidity") == "48"
    assert _state(hass, "sensor.hall_nature_remo_hall_illuminance") == "120"
    # The Remo that owns the air conditioner still reports its own sensors.
    assert _state(hass, "sensor.living_room_nature_remo_living_room_temperature") == "24.0"
    assert _state(hass, "sensor.living_room_nature_remo_living_room_humidity") == "40"
    assert _state(hass, "sensor.living_room_nature_remo_living_room_illuminance") == "80"

    appliance_calls = [call for call in aioclient_mock.mock_calls if str(call[1]) == APPLIANCES_URL]
    assert appliance_calls
    assert appliance_calls[0][3]["Authorization"] == "Bearer test-token"

    coordinator = entry.runtime_data
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert coordinator._shutdown_requested is True
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    climate_after = hass.states.get("climate.living_room_nature_remo_living_ac")
    assert climate_after is None or climate_after.state == "unavailable"


@pytest.mark.parametrize(
    ("stored", "restored"),
    [("idle", "idle"), ("playing", "playing"), ("off", "off"), ("unavailable", "unknown")],
)
async def test_tv_restores_the_assumed_state(
    hass: HomeAssistant, cloud: Cloud, stored: str, restored: str
) -> None:
    """The power button toggles, so a wrong state would turn the TV the wrong way."""
    mock_restore_cache(hass, [State("media_player.living_room_nature_remo_tv", stored)])

    await cloud.setup()

    assert _state(hass, "media_player.living_room_nature_remo_tv") == restored


async def test_switch_restores_the_assumed_on_state(hass: HomeAssistant, cloud: Cloud) -> None:
    """An IR switch comes back on when that is what Home Assistant stored."""
    mock_restore_cache(hass, [State("switch.living_room_nature_remo_fan", "on")])
    await cloud.setup()

    assert _state(hass, "switch.living_room_nature_remo_fan") == "on"

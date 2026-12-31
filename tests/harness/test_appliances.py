"""Control switches, lights, TVs, and air conditioners through Home Assistant."""

from typing import Any

import pytest
from homeassistant.exceptions import HomeAssistantError

from tests.harness.cloud import Cloud

AC = "climate.living_room_nature_remo_living_ac"
SWITCH = "switch.living_room_nature_remo_fan"
LIGHT = "light.living_room_nature_remo_ceiling"
TV = "media_player.living_room_nature_remo_tv"
AC_PATH = "/appliances/appliance-ac/aircon_settings"
LIGHT_PATH = "/appliances/appliance-light/light"
TV_PATH = "/appliances/appliance-tv/tv"


async def test_switch_sends_its_on_and_off_signals(cloud: Cloud) -> None:
    await cloud.setup()
    cloud.respond("/signals/signal-on/send", {})
    cloud.respond("/signals/signal-off/send", {})

    await cloud.act("switch.turn_on", SWITCH)
    assert cloud.state(SWITCH).state == "on"
    await cloud.act("switch.turn_off", SWITCH)
    assert cloud.state(SWITCH).state == "off"

    assert cloud.commands == [("/signals/signal-on/send", {}), ("/signals/signal-off/send", {})]


async def test_switch_uses_the_signal_id_from_the_latest_poll(cloud: Cloud) -> None:
    """A signal that was learned again has a new ID."""
    await cloud.setup()
    cloud.appliances["appliance-fan"]["signals"][0]["id"] = "signal-on-new"
    await cloud.poll()
    cloud.respond("/signals/signal-on-new/send", {})

    await cloud.act("switch.turn_on", SWITCH)

    assert cloud.commands == [("/signals/signal-on-new/send", {})]


async def test_switch_falls_back_to_the_toggle_signal(cloud: Cloud) -> None:
    cloud.appliances["appliance-fan"]["signals"] = [{"id": "toggle", "image": "ico_io"}]
    await cloud.setup()
    cloud.respond("/signals/toggle/send", {})

    await cloud.act("switch.turn_off", SWITCH)

    assert cloud.commands == [("/signals/toggle/send", {})]


async def test_switch_without_a_signal_for_the_direction(cloud: Cloud) -> None:
    cloud.appliances["appliance-fan"]["signals"].pop()
    await cloud.setup()

    with pytest.raises(HomeAssistantError):
        await cloud.act("switch.turn_off", SWITCH)

    assert cloud.commands == []


async def test_switch_is_unavailable_without_signals(cloud: Cloud) -> None:
    await cloud.setup()
    cloud.appliances["appliance-fan"]["signals"] = []

    await cloud.poll()

    assert cloud.state(SWITCH).state == "unavailable"


async def test_light_follows_the_command_response(cloud: Cloud) -> None:
    await cloud.setup()
    assert cloud.state(LIGHT).state == "on"
    cloud.respond(LIGHT_PATH, {"power": "off", "brightness": "0", "last_button": "off"})

    await cloud.act("light.turn_off", LIGHT)

    assert cloud.commands == [(LIGHT_PATH, {"button": "off"})]
    state = cloud.state(LIGHT)
    assert state.state == "off"
    assert state.attributes["last_button"] == "off"
    assert state.attributes["brightness_percent"] == "0"


async def test_light_with_only_a_toggle_button(cloud: Cloud) -> None:
    cloud.appliances["appliance-light"]["light"] = {
        "buttons": [{"name": "onoff"}],
        "state": {"power": "off"},
    }
    await cloud.setup()
    cloud.respond(LIGHT_PATH, {"power": "on"})

    await cloud.act("light.turn_on", LIGHT)

    assert cloud.commands == [(LIGHT_PATH, {"button": "onoff"})]
    assert cloud.state(LIGHT).state == "on"


async def test_light_without_a_matching_button(cloud: Cloud) -> None:
    cloud.appliances["appliance-light"]["light"] = {"buttons": [{"name": "night"}]}
    await cloud.setup()
    assert cloud.state(LIGHT).state == "unknown"

    with pytest.raises(HomeAssistantError):
        await cloud.act("light.turn_on", LIGHT)


@pytest.mark.parametrize(
    ("action", "data", "button", "state"),
    [
        ("turn_on", {}, "power", "idle"),
        ("media_play", {}, "play", "playing"),
        ("media_pause", {}, "pause", "paused"),
        ("media_stop", {}, "stop", "idle"),
        ("media_next_track", {}, "next", "off"),
        ("media_previous_track", {}, "prev", "off"),
        ("volume_up", {}, "vol-up", "off"),
        ("volume_down", {}, "vol-down", "off"),
        ("volume_mute", {"is_volume_muted": True}, "mute", "off"),
        ("turn_off", {}, "power", "off"),
    ],
)
async def test_tv_buttons(
    cloud: Cloud, action: str, data: dict[str, Any], button: str, state: str
) -> None:
    await cloud.setup()
    cloud.respond(TV_PATH, {"input": "t"})

    await cloud.act(f"media_player.{action}", TV, **data)

    assert cloud.commands == [(TV_PATH, {"button": button})]
    assert cloud.state(TV).state == state


async def test_tv_source(cloud: Cloud) -> None:
    await cloud.setup()
    cloud.respond(TV_PATH, {"input": "t"})
    await cloud.act("media_player.turn_on", TV)
    state = cloud.state(TV)
    assert state.attributes["source"] == "terrestrial"
    assert state.attributes["source_list"] == ["terrestrial", "BS"]

    cloud.serve()
    cloud.respond(TV_PATH, {"input": "bs"})
    await cloud.act("media_player.select_source", TV, source="BS")

    assert cloud.commands == [(TV_PATH, {"button": "input-bs"})]
    assert cloud.state(TV).attributes["source"] == "BS"


async def test_tv_source_without_a_button(cloud: Cloud) -> None:
    await cloud.setup()

    with pytest.raises(HomeAssistantError):
        await cloud.act("media_player.select_source", TV, source="CS")

    assert cloud.commands == []


async def test_air_conditioner_fan_swing_and_power(cloud: Cloud) -> None:
    await cloud.setup()
    settings = cloud.appliances["appliance-ac"]["settings"]
    cloud.respond(AC_PATH, {**settings, "button": "power-off"})

    await cloud.act("climate.set_fan_mode", AC, fan_mode="auto")
    await cloud.act("climate.set_swing_mode", AC, swing_mode="auto")
    await cloud.act("climate.turn_off", AC)
    assert cloud.state(AC).state == "off"
    await cloud.act("climate.turn_on", AC)

    assert cloud.commands == [
        (AC_PATH, {"air_volume": "auto"}),
        (AC_PATH, {"air_direction": "auto"}),
        (AC_PATH, {"button": "power-off"}),
        (AC_PATH, {"operation_mode": "cool", "temperature": "26"}),
    ]


async def test_unexpected_command_response_is_an_error(cloud: Cloud) -> None:
    """The action fails, and the last known state stays."""
    await cloud.setup()
    cloud.respond(AC_PATH, {})

    with pytest.raises(HomeAssistantError):
        await cloud.act("climate.set_fan_mode", AC, fan_mode="auto")

    assert cloud.state(AC).state == "cool"


@pytest.mark.parametrize(
    ("appliance_id", "entity_id"),
    [
        ("appliance-ac", AC),
        ("appliance-fan", SWITCH),
        ("appliance-light", LIGHT),
        ("appliance-tv", TV),
        ("appliance-meter", "sensor.meter_nature_remo_meter_energy_consumed"),
    ],
)
async def test_entity_is_unavailable_when_its_appliance_is_gone(
    cloud: Cloud, appliance_id: str, entity_id: str
) -> None:
    await cloud.setup()
    del cloud.appliances[appliance_id]

    await cloud.poll()

    assert cloud.state(entity_id).state == "unavailable"

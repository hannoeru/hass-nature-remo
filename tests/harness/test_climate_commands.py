"""Check what the air conditioner sends to Nature Remo and what it offers in each mode."""

from typing import Any

import pytest
from homeassistant.components.climate import ClimateEntityFeature
from homeassistant.const import CONF_ACCESS_TOKEN
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components.nature_remo.const import CONF_COOL_TEMP, CONF_HEAT_TEMP, DOMAIN
from tests.harness.payloads import APPLIANCES_URL, DEVICES_URL, sample_appliances_and_devices

ENTITY_ID = "climate.living_room_nature_remo_living_ac"
SETTINGS_URL = f"{APPLIANCES_URL}/appliance-ac/aircon_settings"

CELSIUS_MODES = {
    "cool": {"temp": ["18", "25", "26", "28"], "vol": ["1", "auto"], "dir": ["", "1", "swing"]},
    "warm": {"temp": ["18", "20", "20.5", "22"], "vol": ["auto"], "dir": [""]},
    "dry": {"temp": [""], "vol": [""], "dir": [""]},
}
FAHRENHEIT_MODES = {
    "cool": {"temp": ["70", "78", "82", "86"], "vol": ["auto"], "dir": ["auto"]},
    "warm": {"temp": ["60", "68", "72"], "vol": ["auto"], "dir": ["auto"]},
}


async def _setup(
    hass: HomeAssistant,
    aioclient_mock,
    *,
    modes: dict[str, Any] = CELSIUS_MODES,
    settings: dict[str, str] | None = None,
    temp_unit: str = "c",
) -> State:
    """Load one air conditioner with the default temperatures the settings form stores."""
    appliances, devices = sample_appliances_and_devices()
    air_conditioner = appliances[0]
    air_conditioner["aircon"] = {"range": {"modes": modes}, "tempUnit": temp_unit}
    air_conditioner["settings"].update(settings or {})
    aioclient_mock.get(APPLIANCES_URL, json=appliances)
    aioclient_mock.get(DEVICES_URL, json=devices)
    aioclient_mock.post(SETTINGS_URL, json=air_conditioner["settings"])
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={CONF_ACCESS_TOKEN: "test-token"},
        options={CONF_COOL_TEMP: 28.0, CONF_HEAT_TEMP: 20.0},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return _climate(hass)


def _climate(hass: HomeAssistant) -> State:
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    return state


async def _call(hass: HomeAssistant, service: str, **data: Any) -> None:
    await hass.services.async_call(
        "climate", service, {"entity_id": ENTITY_ID, **data}, blocking=True
    )


def _posts(aioclient_mock) -> list[dict[str, Any]]:
    return [call[2] for call in aioclient_mock.mock_calls if call[0].upper() == "POST"]


async def test_room_temperature_is_known_at_startup(hass: HomeAssistant, aioclient_mock) -> None:
    """The room temperature does not wait for the second poll."""
    state = await _setup(hass, aioclient_mock)

    assert state.attributes["current_temperature"] == 24.0


async def test_default_temperature_is_sent_as_nature_remo_writes_it(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """A mode without a remembered temperature starts at the configured default."""
    await _setup(hass, aioclient_mock)

    await _call(hass, "set_hvac_mode", hvac_mode="heat")

    assert _posts(aioclient_mock) == [{"operation_mode": "warm", "temperature": "20"}]


async def test_mode_without_temperatures_sends_only_the_mode(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Dry mode has no target temperature to send."""
    await _setup(hass, aioclient_mock)

    await _call(hass, "set_hvac_mode", hvac_mode="dry")

    assert _posts(aioclient_mock) == [{"operation_mode": "dry"}]


@pytest.mark.parametrize(
    ("units", "requested", "sent"),
    [
        pytest.param(METRIC_SYSTEM, 26, "26", id="exact"),
        pytest.param(METRIC_SYSTEM, 25.7, "26", id="between-steps"),
        pytest.param(US_CUSTOMARY_SYSTEM, 78, "26", id="fahrenheit-user"),
    ],
)
async def test_target_temperature_is_one_the_air_conditioner_accepts(
    hass: HomeAssistant, aioclient_mock, units, requested: float, sent: str
) -> None:
    """The request uses the nearest temperature in the current mode's range."""
    hass.config.units = units
    await _setup(hass, aioclient_mock)

    await _call(hass, "set_temperature", temperature=requested)

    assert _posts(aioclient_mock) == [{"temperature": sent}]


@pytest.mark.parametrize(
    ("hvac_mode", "requested", "sent"),
    [
        pytest.param("heat", 20.6, {"operation_mode": "warm", "temperature": "20.5"}, id="heat"),
        pytest.param("off", 20, {"button": "power-off"}, id="off"),
    ],
)
async def test_set_temperature_also_sets_the_mode(
    hass: HomeAssistant, aioclient_mock, hvac_mode: str, requested: float, sent: dict[str, str]
) -> None:
    """One action changes the mode and the temperature in one request."""
    await _setup(hass, aioclient_mock)

    await _call(hass, "set_temperature", temperature=requested, hvac_mode=hvac_mode)

    assert _posts(aioclient_mock) == [sent]


async def test_set_temperature_rejects_a_mode_the_air_conditioner_lacks(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """An unsupported mode is an error, not a request."""
    await _setup(hass, aioclient_mock)

    with pytest.raises(ServiceValidationError):
        await _call(hass, "set_temperature", temperature=20, hvac_mode="fan_only")

    assert _posts(aioclient_mock) == []


async def test_controls_follow_the_current_mode(hass: HomeAssistant, aioclient_mock) -> None:
    """Home Assistant offers only the controls that the current mode has."""
    always = ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
    state = await _setup(hass, aioclient_mock)
    assert state.attributes["supported_features"] == (
        always
        | ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.SWING_MODE
    )
    assert state.attributes["fan_modes"] == ["1", "auto"]
    # A blank direction next to real ones is Nature Remo's automatic direction.
    assert state.attributes["swing_modes"] == ["", "1", "swing"]

    aioclient_mock.clear_requests()
    dry = {"mode": "dry", "temp": "", "vol": "", "dir": "", "button": ""}
    aioclient_mock.post(SETTINGS_URL, json=dry)
    await _call(hass, "set_hvac_mode", hvac_mode="dry")

    state = _climate(hass)
    assert state.state == "dry"
    assert state.attributes["supported_features"] == always


async def test_horizontal_swing(hass: HomeAssistant, aioclient_mock) -> None:
    """The horizontal direction has its own control, next to the vertical one."""
    cool = {**CELSIUS_MODES["cool"], "dirh": ["", "left", "swing"]}
    state = await _setup(
        hass,
        aioclient_mock,
        modes={**CELSIUS_MODES, "cool": cool},
        settings={"dir": "1", "dirh": "left"},
    )
    assert state.attributes["supported_features"] & ClimateEntityFeature.SWING_HORIZONTAL_MODE
    assert state.attributes["swing_horizontal_modes"] == ["", "left", "swing"]
    assert state.attributes["swing_horizontal_mode"] == "left"
    assert state.attributes["swing_mode"] == "1"

    aioclient_mock.clear_requests()
    settings = {"mode": "cool", "temp": "26", "vol": "auto", "dir": "1", "dirh": "swing"}
    aioclient_mock.post(SETTINGS_URL, json={**settings, "button": ""})
    await _call(hass, "set_swing_horizontal_mode", swing_horizontal_mode="swing")

    assert _posts(aioclient_mock) == [{"air_direction_h": "swing"}]
    state = _climate(hass)
    assert state.attributes["swing_horizontal_mode"] == "swing"
    assert state.attributes["swing_mode"] == "1"


async def test_fahrenheit_air_conditioner(hass: HomeAssistant, aioclient_mock) -> None:
    """An air conditioner that works in Fahrenheit is read and controlled in Fahrenheit."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    state = await _setup(
        hass, aioclient_mock, modes=FAHRENHEIT_MODES, settings={"temp": "78"}, temp_unit="f"
    )
    assert state.attributes["temperature"] == 78
    assert state.attributes["min_temp"] == 70
    assert state.attributes["max_temp"] == 86
    assert state.attributes["current_temperature"] == 75

    await _call(hass, "set_hvac_mode", hvac_mode="heat")

    assert _posts(aioclient_mock) == [{"operation_mode": "warm", "temperature": "68"}]

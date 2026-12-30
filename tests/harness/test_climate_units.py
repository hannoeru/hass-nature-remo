"""Check the air conditioner's temperatures in Home Assistant."""

import sys
import warnings

import pytest
from homeassistant.components.climate import ClimateEntity
from homeassistant.const import CONF_ACCESS_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM, UnitSystem

from custom_components.nature_remo import CONF_COOL_TEMP, CONF_HEAT_TEMP, DOMAIN
from tests.harness.payloads import APPLIANCES_URL, DEVICES_URL, sample_appliances_and_devices
from tests.harness.plugin import MockConfigEntry

ENTITY_ID = "climate.living_room_nature_remo_living_ac"
SETTINGS_URL = f"{APPLIANCES_URL}/appliance-ac/aircon_settings"
EXPOSES_UNIT = hasattr(ClimateEntity, "native_temperature_unit")


@pytest.mark.parametrize(
    ("units", "unit", "current", "target", "low", "high", "requested"),
    [
        pytest.param(METRIC_SYSTEM, "°C", 24.0, 26.0, 18.0, 28.0, 25, id="celsius"),
        pytest.param(US_CUSTOMARY_SYSTEM, "°F", 75, 79, 64, 82, 77, id="fahrenheit"),
    ],
)
async def test_climate_uses_celsius_without_deprecated_members(
    hass: HomeAssistant,
    aioclient_mock,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    units: UnitSystem,
    unit: str,
    current: float,
    target: float,
    low: float,
    high: float,
    requested: float,
) -> None:
    """Nature Remo stays in Celsius whichever unit the user sees."""
    hass.config.units = units
    appliances, devices = sample_appliances_and_devices()
    aioclient_mock.get(APPLIANCES_URL, json=appliances)
    aioclient_mock.get(DEVICES_URL, json=devices)
    aioclient_mock.post(SETTINGS_URL, json={**appliances[0]["settings"], "temp": "25"})
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_ACCESS_TOKEN: "test-token", CONF_COOL_TEMP: 28, CONF_HEAT_TEMP: 20},
    )
    entry.add_to_hass(hass)
    monkeypatch.delitem(sys.modules, "custom_components.nature_remo.climate", raising=False)

    with warnings.catch_warnings(record=True) as python_warnings:
        warnings.simplefilter("always")
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        state = hass.states.get(ENTITY_ID)
        assert state is not None
        assert state.state == "cool"
        assert state.attributes.get("temperature_unit") == (unit if EXPOSES_UNIT else None)
        assert state.attributes["current_temperature"] == current
        assert state.attributes["temperature"] == target
        assert state.attributes["min_temp"] == low
        assert state.attributes["max_temp"] == high
        assert state.attributes["target_temp_step"] == 1

        await hass.services.async_call(
            "climate",
            "set_temperature",
            {"entity_id": ENTITY_ID, "temperature": requested},
            blocking=True,
        )

    posts = [call[2] for call in aioclient_mock.mock_calls if call[0].upper() == "POST"]
    assert posts == [{"temperature": "25"}]
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes["temperature"] == requested

    assert [
        record.getMessage()
        for record in caplog.records
        if "deprecated" in record.getMessage() and DOMAIN in record.getMessage()
    ] == []
    assert [
        str(warning.message)
        for warning in python_warnings
        if issubclass(warning.category, DeprecationWarning) and DOMAIN in warning.filename
    ] == []

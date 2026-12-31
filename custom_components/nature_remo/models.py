"""Typed Nature Remo API data."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .echonet import parse_echonet_properties

SUPPORTED_AC_MODES = ("auto", "blow", "cool", "dry", "warm")


@dataclass(frozen=True, kw_only=True)
class Account:
    """The user that an access token belongs to."""

    id: str
    title: str


@dataclass(frozen=True, kw_only=True)
class RemoDevice:
    """A Nature Remo and its latest sensor readings by event name."""

    id: str
    name: str
    firmware_version: str | None
    serial_number: str | None
    readings: Mapping[str, float]


@dataclass(frozen=True, kw_only=True)
class Appliance:
    """An appliance that a Nature Remo controls or reads."""

    id: str
    nickname: str
    manufacturer: str | None
    model: str | None
    device: RemoDevice


@dataclass(frozen=True, kw_only=True)
class AirConditionerMode:
    """The options that one air conditioner mode accepts, as Nature Remo writes them."""

    temperatures: tuple[str, ...]
    fan_modes: tuple[str, ...]
    swing_modes: tuple[str, ...]
    horizontal_swing_modes: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class AirConditionerSettings:
    """The current settings. The mode is None when Home Assistant has no equivalent."""

    mode: str | None
    is_off: bool
    temperature: str | None
    fan_mode: str | None
    swing_mode: str | None
    horizontal_swing_mode: str | None


@dataclass(frozen=True, kw_only=True)
class AirConditioner(Appliance):
    """An air conditioner."""

    modes: Mapping[str, AirConditionerMode]
    settings: AirConditionerSettings
    is_fahrenheit: bool


@dataclass(frozen=True, kw_only=True)
class SmartMeter(Appliance):
    """A smart meter with its ECHONET Lite properties by EPC code."""

    properties: Mapping[int, float]


@dataclass(frozen=True, kw_only=True)
class Signal:
    """A learned infrared signal."""

    id: str
    image: str | None


@dataclass(frozen=True, kw_only=True)
class InfraredAppliance(Appliance):
    """A generic infrared appliance."""

    signals: tuple[Signal, ...]


@dataclass(frozen=True, kw_only=True)
class LightState:
    """The light state that Nature Remo assumes."""

    is_on: bool | None
    brightness: str | None
    last_button: str | None


@dataclass(frozen=True, kw_only=True)
class Light(Appliance):
    """A light."""

    buttons: tuple[str, ...]
    state: LightState


@dataclass(frozen=True, kw_only=True)
class Television(Appliance):
    """A TV."""

    buttons: tuple[str, ...]
    input: str | None


@dataclass(frozen=True, kw_only=True)
class NatureRemoData:
    """Everything one poll returns, by ID.

    The IDs include the items that were skipped. They are None when an item has
    no ID, because then it is not known which items are gone.
    """

    appliances: dict[str, Appliance]
    devices: dict[str, RemoDevice]
    ids: frozenset[str] | None

    def has_source_of(self, unique_id: str) -> bool:
        """Return whether the account still has the item that a registry ID belongs to."""
        return self.ids is None or any(
            unique_id == item_id or unique_id.startswith(f"{item_id}-") for item_id in self.ids
        )


def parse_account(raw: Any) -> Account:
    """Parse the user that an access token belongs to."""
    return Account(id=raw["id"], title=raw.get("nickname") or "Nature Remo")


def parse_device(raw: Any) -> RemoDevice:
    """Parse a device from the devices list, or the one inside an appliance."""
    return RemoDevice(
        id=raw["id"],
        name=raw["name"] or "",
        firmware_version=raw.get("firmware_version") or None,
        serial_number=raw.get("serial_number"),
        readings={
            event: reading["val"] for event, reading in (raw.get("newest_events") or {}).items()
        },
    )


def parse_appliance(raw: Any) -> Appliance | None:
    """Parse an appliance, or return None when its type is not supported."""
    model = raw.get("model") or {}
    base = {
        "id": raw["id"],
        "nickname": raw["nickname"] or "",
        "manufacturer": model.get("manufacturer") or None,
        "model": model.get("name") or None,
        "device": parse_device(raw["device"]),
    }
    match raw["type"]:
        case "AC":
            modes = {
                name: _parse_ac_mode(options)
                for name, options in raw["aircon"]["range"]["modes"].items()
                if name in SUPPORTED_AC_MODES
            }
            if not modes:
                raise ValueError("the air conditioner has no supported mode")
            return AirConditioner(
                **base,
                modes=modes,
                settings=parse_ac_settings(raw["settings"], modes),
                is_fahrenheit=raw["aircon"].get("tempUnit") == "f",
            )
        case "EL_SMART_METER":
            return SmartMeter(
                **base,
                properties=parse_echonet_properties(raw["smart_meter"]["echonetlite_properties"]),
            )
        case "IR":
            return InfraredAppliance(
                **base,
                signals=tuple(
                    Signal(id=signal["id"], image=signal.get("image"))
                    for signal in raw.get("signals") or ()
                ),
            )
        case "LIGHT":
            return Light(
                **base,
                buttons=_parse_buttons(raw["light"]),
                state=parse_light_state(raw["light"].get("state") or {}),
            )
        case "TV":
            return Television(
                **base,
                buttons=_parse_buttons(raw["tv"]),
                input=parse_tv_input(raw["tv"].get("state") or {}),
            )
    return None


def parse_ac_settings(raw: Any, modes: Mapping[str, AirConditionerMode]) -> AirConditionerSettings:
    """Parse air conditioner settings from an appliance or a command response."""
    temperature = raw.get("temp") or None
    if temperature is not None:
        float(temperature)
    return AirConditionerSettings(
        mode=raw["mode"] if raw["mode"] in modes else None,
        is_off=raw["button"] == "power-off",
        temperature=temperature,
        fan_mode=raw.get("vol") or None,
        swing_mode=raw.get("dir") or None,
        horizontal_swing_mode=raw.get("dirh") or None,
    )


def parse_light_state(raw: Any) -> LightState:
    """Parse a light state from an appliance or a command response."""
    return LightState(
        is_on={"on": True, "off": False}.get(raw.get("power")),
        brightness=raw.get("brightness") or None,
        last_button=raw.get("last_button") or None,
    )


def parse_tv_input(raw: Any) -> str | None:
    """Parse the TV input from an appliance or a command response."""
    return raw.get("input") or None


def find_ids(raw_items: Iterable[Any]) -> frozenset[str] | None:
    """Return the ID of every item and of its device, or None when an item has no ID."""
    ids: set[str] = set()
    for raw in raw_items:
        if not isinstance(raw, dict) or not raw.get("id"):
            return None
        ids.add(raw["id"])
        if isinstance(device := raw.get("device"), dict) and device.get("id"):
            ids.add(device["id"])
    return frozenset(ids)


def parse_all[T: (Appliance, RemoDevice)](
    raw_items: Iterable[Any], parse: Callable[[Any], T | None], malformed: dict[str, Exception]
) -> dict[str, T]:
    """Parse every item by ID, and collect the ones that do not parse in malformed."""
    items: dict[str, T] = {}
    for raw in raw_items:
        try:
            item = parse(raw)
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            malformed[str(raw.get("id")) if isinstance(raw, dict) else "without an ID"] = err
            continue
        if item is not None:
            items[item.id] = item
    return items


def _parse_ac_mode(raw: Any) -> AirConditionerMode:
    temperatures = tuple(temperature for temperature in raw.get("temp") or () if temperature)
    for temperature in temperatures:
        float(temperature)
    return AirConditionerMode(
        temperatures=temperatures,
        fan_modes=_options(raw.get("vol")),
        swing_modes=_options(raw.get("dir")),
        horizontal_swing_modes=_options(raw.get("dirh")),
    )


def _options(raw: Any) -> tuple[str, ...]:
    """Return the options, or none when every option is blank."""
    options = tuple(raw or ())
    return options if any(options) else ()


def _parse_buttons(raw: Any) -> tuple[str, ...]:
    return tuple(button["name"] for button in raw.get("buttons") or ())

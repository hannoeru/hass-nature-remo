# Home Assistant integration for Nature Remo

[![CI](https://github.com/hannoeru/hass-nature-remo/actions/workflows/ci.yml/badge.svg)](https://github.com/hannoeru/hass-nature-remo/actions/workflows/ci.yml)
[![Release](https://github.com/hannoeru/hass-nature-remo/actions/workflows/release.yml/badge.svg)](https://github.com/hannoeru/hass-nature-remo/actions/workflows/release.yml)
[![GitHub release](https://img.shields.io/github/v/release/hannoeru/hass-nature-remo)](https://github.com/hannoeru/hass-nature-remo/releases)

A custom [Home Assistant](https://www.home-assistant.io) integration for [Nature Remo](https://en.nature.global/en/).

This repository is a fork of [yutoyazaki/hass-nature-remo](https://github.com/yutoyazaki/hass-nature-remo), updated for current Home Assistant and HACS requirements.

> [!WARNING]
> This integration is neither Nature Remo official nor Home Assistant official. **Use at your own risk.**

<img src="https://raw.githubusercontent.com/hannoeru/hass-nature-remo/main/assets/screenshot_1.png" width="600">
<img src="https://raw.githubusercontent.com/hannoeru/hass-nature-remo/main/assets/screenshot_2.png" width="200">

## Features

| Nature Remo appliance/device | Home Assistant platform | Status |
| --- | --- | --- |
| Air conditioner | `climate` | Supported |
| Nature Remo E / E Lite smart meter | `sensor` | Supported, Energy Dashboard compatible |
| Generic IR appliance | `switch` | Supported with assumed state |
| Light | `light` | Supported with assumed state |
| TV | `media_player` | Supported with assumed state |
| Nature Remo environmental sensors | `sensor` | Temperature, humidity, illuminance |

### Air conditioner

- Set HVAC mode, such as cool, heat/warm, dry, fan/blow, and auto
- Set target temperature
- Set fan mode
- Set swing mode, and horizontal swing mode when the air conditioner has one
- Show current temperature from the associated Nature Remo device
- Remember previous target temperatures when switching modes back and forth

### Energy sensors

For Nature Remo E and E Lite:

- Current power usage
- Cumulative consumed energy
- Cumulative returned energy, for solar panels and similar setups
- Home Assistant Energy Dashboard metadata

### IR appliances

- Generic IR appliances are exposed as `switch` entities when on/off/toggle signals are available
- Lights are exposed as `light` entities using Nature Remo light buttons and state
- TVs are exposed as `media_player` entities using Nature Remo TV buttons and input state

## Compatibility and testing status

- Minimum version: **Home Assistant Core 2026.11.0**
- Energy sensor features, including cumulative consumed and returned energy, have been tested against real hardware
- Air conditioner, switch, light, and TV entities are unit-tested but were not verified against physical devices in this update

## Known limitations

- IR-based appliances use **assumed state** because Nature Remo sends infrared commands and may not know the real device state
- Most TV remotes have one power button that toggles. **Turn on** and **Turn off** both send it, so they do the wrong thing when Home Assistant assumes the wrong state. The state is unknown until the first command, and Home Assistant restores it after a restart
- Switch support depends on registered signal icons in the Nature Remo app (`ico_on`, `ico_off`, or `ico_io`)
- Light and TV support depends on the buttons exposed by Nature Remo's Cloud API for the appliance model
- YAML configuration is supported only for backward-compatible import; new setups should use the Home Assistant UI

## Polling and the rate limit

The integration polls Nature Remo every 60 seconds with two requests. Nature Remo allows 30 requests in 5 minutes, so polling uses 10 of them. Commands and other apps on the same account use the rest.

When Nature Remo reports that the limit is reached, the entities become unavailable until the limit resets. This takes at most 5 minutes.

## Devices and names

Each Nature Remo is a device with its room sensors. Each appliance is its own device, connected through its Nature Remo. An appliance device starts in the area of its Nature Remo, and you can move it.

Names come from the Nature Remo app. An air conditioner that you named `Living AC` is `Living AC` in Home Assistant, and the temperature of a Nature Remo that you named `Hall` is `Hall Temperature`.

### Update from version 0.7 or earlier

Before, the entities of an appliance belonged to the device of its Nature Remo, and every name contained `Nature Remo`.

- **Entity IDs do not change.** Dashboards, automations, and history that use entity IDs keep working. Names that you set yourself also stay.
- **Displayed names change**, for example from `Living Room Nature Remo Living AC` to `Living AC`. Check voice assistants, and templates that use names.
- **Appliances move to new devices.** Check automations, scripts, and scenes that target the device of a Nature Remo. Select the appliance device or its entity instead.

## Added and removed appliances

An appliance or Nature Remo that you add in the Nature Remo app appears after the next poll. One that you delete there is removed from Home Assistant. If it comes back, Home Assistant restores its entity ID, name, and area.

## Home Assistant Energy Dashboard support

This integration supports Home Assistant's [Energy Dashboard](https://www.home-assistant.io/docs/energy/).
If you use Nature Remo E or E Lite, cumulative consumed and returned energy sensors are automatically configured with the required device class, state class, and unit metadata so they can be selected in the Energy Dashboard.

## Installation

### Marketplace

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=hannoeru&repository=hass-nature-remo&category=integration)

1. Select the button above, or select **Add from link** in the Marketplace and enter `https://github.com/hannoeru/hass-nature-remo`
2. Install **Nature Remo**

The Marketplace asks you to connect GitHub the first time you add a repository from a link. See [Custom repositories](https://contributors.home-assistant.io/marketplace/guides/catalog/#custom-repositories).

### Manual installation

1. Download this repository
2. Copy `custom_components/nature_remo` into your Home Assistant configuration directory
3. Restart Home Assistant

Expected result:

```text
{path_to_your_config}
├── configuration.yaml
└── custom_components
    └── nature_remo
        ├── __init__.py
        ├── manifest.json
        ├── translations/
        └── ...
```

### Git submodule installation

If you manage your Home Assistant configuration in git, you can install this repository as a submodule and symlink the integration directory:

```sh
git submodule add https://github.com/hannoeru/hass-nature-remo.git vendor/hass-nature-remo
ln -s ../../vendor/hass-nature-remo/custom_components/nature_remo custom_components/nature_remo
```

### Removal

1. Go to **Settings → Devices & services → Nature Remo**
2. Open the menu of the entry and select **Delete**
3. Remove the integration in the Marketplace, or delete `custom_components/nature_remo`
4. Restart Home Assistant
5. Delete the access token at <https://home.nature.global>

## Configuration

1. Go to <https://home.nature.global>
2. Sign in or create an account
3. Generate a Nature Remo access token
4. In Home Assistant, go to **Settings → Devices & services → Add integration**
5. Search for **Nature Remo**
6. Enter your access token

Each Nature Remo account is a separate entry. To add another account, repeat these steps with a token of that account.

### Default temperatures

When an air conditioner changes to cool or heat and Home Assistant does not know the last target temperature of that mode, the integration sends a default. The defaults are 28°C for cool and 20°C for heat. To change them, go to **Settings → Devices & services → Nature Remo** and select **Configure**.

### Legacy YAML import

Existing YAML configuration is imported automatically on startup:

```yaml
nature_remo:
  access_token: YOUR_ACCESS_TOKEN
```

The import runs only while no Nature Remo entry exists. After it, manage the integration from **Settings → Devices & services**, and remove the YAML.

## Troubleshooting

### Enable debug logging

Add this to your Home Assistant `configuration.yaml`, then restart Home Assistant:

```yaml
logger:
  default: info
  logs:
    custom_components.nature_remo: debug
```

### Download diagnostics

Go to **Settings → Devices & services → Nature Remo**, open the menu of the entry, and select **Download diagnostics**. Attach the file when you [report a bug](https://github.com/hannoeru/hass-nature-remo/issues). It contains the latest Nature Remo responses, with your appliance and device names. The access token, serial numbers, MAC addresses, and account users are removed.

### Things to check

- Confirm the Nature Remo access token is valid
- Confirm the appliance is visible in the Nature Remo app
- For IR switches, confirm the appliance has an on/off/toggle signal registered in Nature Remo
- For lights and TVs, confirm the appliance is registered as a Light or TV in Nature Remo, not only as a generic IR appliance
- Check Home Assistant logs for messages from `custom_components.nature_remo`

## Development

### Prerequisites

- Python 3.14.2 or higher
- [uv](https://docs.astral.sh/uv/)

### Setup

```sh
git clone https://github.com/hannoeru/hass-nature-remo.git
cd hass-nature-remo
uv sync --dev
```

### Quality checks

```sh
scripts/verify.sh
```

That command runs ruff, mypy, and pytest on the minimum Home Assistant version, then on the latest release in `uv.lock`. Pytest includes `tests/harness`, which loads the integration in Home Assistant with mocked Nature Remo API responses. Agents should follow `.agents/skills/verify/SKILL.md` (the same text is in `.claude/skills/verify/SKILL.md`).

The individual checks are:

```sh
uv run ruff check
uv run ruff format --check
uv run mypy -p custom_components.nature_remo
uv run pytest --cov
```

### Project structure

```text
hass-nature-remo/
├── .github/workflows/                 # CI, HACS/hassfest validation, and release packaging
├── brand/                             # Brand icons (repo root copy)
├── custom_components/nature_remo/     # HACS integration package
│   ├── __init__.py                    # Main integration setup
│   ├── api.py                         # Nature Remo Cloud API client
│   ├── brand/                         # Home Assistant brand icons
│   ├── climate.py                     # Climate entity implementation
│   ├── config_flow.py                 # Setup, YAML import, reauthentication, and options
│   ├── const.py                       # Shared constants
│   ├── coordinator.py                 # Polling coordinator
│   ├── echonet.py                     # ECHONET Lite smart-meter helpers
│   ├── diagnostics.py                 # Diagnostics download without personal data
│   ├── entity.py                      # Base entities
│   ├── exceptions.py                  # Translated errors
│   ├── light.py                       # Light entity implementation
│   ├── manifest.json                  # Home Assistant integration manifest
│   ├── media_player.py                # TV media player entity implementation
│   ├── models.py                      # Typed API data and its parsers
│   ├── sensor.py                      # Sensor entities implementation
│   ├── switch.py                      # Generic IR switch entity implementation
│   └── translations/                  # Integration translations
├── hacs.json                          # HACS metadata
├── pyproject.toml                     # Project configuration and dependencies
├── README.md                          # This file
└── tests/                             # Tests
```

### Release flow

Releases are handled by GitHub Actions:

1. Update `custom_components/nature_remo/manifest.json`'s `version`
2. Commit and push the version bump
3. Create and push a matching tag, for example `v0.6.2` for version `0.6.2`
4. The release workflow runs CI, and then publishes the GitHub release with `nature_remo.zip`

CI also runs every night with the newest Home Assistant release and dependencies.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run the quality checks
5. Open a pull request

Please include tests for new behavior where practical.

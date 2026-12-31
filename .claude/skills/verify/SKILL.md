---
name: verify
description: >
  Prove the Nature Remo Home Assistant integration the way a user would.

  TRIGGER THIS SKILL WHEN:
  - Changing custom_components/nature_remo, its tests, dependencies, or CI
  - Asked to verify, reproduce, or explain whether Nature Remo works in Home Assistant
  - Preparing a pull request that should show the integration still loads

  SYMPTOMS:
  - Agent only runs a unit test and never loads the integration in Home Assistant
  - Agent mocks entity classes instead of the Nature Remo HTTP API
  - Agent skips ruff, mypy, or pytest before calling a change done
---

# Verify Nature Remo

Run these steps from the repository root. They are the same checks CI runs, plus a Home Assistant harness that creates the entities a user would see.

Requires Python 3.14.2 or newer and [uv](https://docs.astral.sh/uv/).

## 1. Install the project

```sh
uv sync --dev
```

This installs the development tools and the latest Home Assistant release that `uv.lock` holds. `pyproject.toml` has two dependency groups that select a Home Assistant release:

- `ha-minimum` is the minimum version. It must match `hacs.json`, the `homeassistant` dependency in `pyproject.toml`, and `README.md`. `tests/test_minimum_version.py` checks that they match.
- `ha-latest` is the latest release. `uv sync` installs it by default.

Both groups install [`pytest-homeassistant`](https://pypi.org/project/pytest-homeassistant/), which Home Assistant publishes with each release. `uv.lock` pins every dependency of both groups. In `ha-minimum`, the `bluetooth` extra pins the `habluetooth` release that the plugin's fixtures patch. Later plugin releases pin it without the extra.

To move `ha-latest` to a newer release, run `uv lock --upgrade`. To raise the minimum, change the version in all four places, then run `uv lock`.

To install the minimum version, select its group:

```sh
uv sync --no-default-groups --group dev --group ha-minimum
```

Add `--no-sync` to `uv run` after that command. Without it, `uv run` installs `ha-latest` again.

## 2. Lint and type-check

```sh
uv run ruff check
uv run ruff format --check
uv run mypy -p custom_components.nature_remo
```

`ruff format --check` fails when a file would be rewritten. Format with `uv run ruff format` only when that is the change you intend to commit.

## 3. Run the tests

```sh
uv run pytest --cov
```

`--cov` fails when the tests cover less than 95% of the integration. Pytest includes the unit tests and the Home Assistant harness. The harness plugin is installed as a pytest entry point, so it is active for the whole suite. `asyncio_mode` is `auto` in `pyproject.toml` because that plugin's fixtures are async.

`addopts` contains `-p no:respx` so that Home Assistant can install its `httpx` alias before `respx` imports `httpx`.

## 4. Home Assistant harness

`tests/harness/test_setup.py` loads `custom_components/nature_remo` inside a real Home Assistant core test instance. It does not talk to Nature Remo's cloud. `aioclient_mock` answers:

- `GET https://api.nature.global/1/appliances`
- `GET https://api.nature.global/1/devices`
- `GET https://api.nature.global/1/users/me`

Payloads live in `tests/harness/payloads.py`. The sample account has an air conditioner, a smart meter, an IR switch, a light, a TV, and a Remo device that is not attached to an appliance.

The tests then:

1. Create a config entry with an access token, and with the default cool/heat temperatures as options.
2. Wait for the first coordinator refresh.
3. Assert the climate, power, energy, switch, light, media player, and room sensor entities exist and carry the mocked values. Home Assistant builds the entity id from the device name and the entity name, for example `climate.living_room_nature_remo_living_ac`. Assert the id Home Assistant registered. Numeric sensor states are strings such as `450.0`. The climate entity's current temperature comes from the `/devices` payload, because the device inside an appliance has no sensor readings, so the harness asserts it at setup.
4. Assert the request used `Authorization: Bearer <token>`.
5. Unload the config entry and assert it is no longer loaded. Home Assistant may leave the entity id in the state machine as `unavailable`.
6. Walk the setup, YAML import, reauthentication, and options flows, in `tests/harness/test_config_flow.py`.

Run only the harness while iterating:

```sh
uv run pytest tests/harness
```

Unloading the config entry shuts the coordinator down, so the harness does not allow lingering timers.

To cover a new API response, add or override the payload, register it on `aioclient_mock` before setup, and assert the Home Assistant state a user would see. Prefer that over constructing entity classes directly when the bug is in setup, discovery, or config flow.

## 5. One command

```sh
scripts/verify.sh
```

The script runs ruff, mypy, and pytest on `ha-minimum`, then on `ha-latest`. CI runs the same checks for both groups. Use it before opening or merging a change.

## When a check fails

- Ruff or mypy: fix the integration code the diagnostic names. Do not silence a new error with a broad ignore.
- A harness assertion: read the mocked payload and the entity state together. A missing entity usually means setup filtered that appliance or device out.
- `No mock registered for GET https://api.nature.global/...`: the code called an endpoint the test did not stub. Add the stub or stop the extra call.
- An HTTP 401 in the user flow is reported as `invalid_auth` on the form. The flow must not create a config entry.

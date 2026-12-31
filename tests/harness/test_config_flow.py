"""Walk the setup, import, reauthentication, and options flows."""

from http import HTTPStatus
from typing import Any

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_ACCESS_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.nature_remo.const import CONF_COOL_TEMP, CONF_HEAT_TEMP, DOMAIN
from tests.harness.cloud import Cloud
from tests.harness.payloads import ACCOUNT_URL, APPLIANCES_URL

AC = "climate.living_room_nature_remo_living_ac"

FAILURES = [
    pytest.param({"status": HTTPStatus.UNAUTHORIZED}, "invalid_auth", id="rejected-token"),
    pytest.param({"status": HTTPStatus.FORBIDDEN}, "cannot_connect", id="refused"),
    pytest.param({"json": []}, "unknown", id="unexpected-response"),
]


def _fail_account(aioclient_mock, answer: dict[str, Any]) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(ACCOUNT_URL, **answer)


async def _start_user_flow(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    return result["flow_id"]


async def test_user_flow_creates_an_entry_for_the_account(
    hass: HomeAssistant, cloud: Cloud
) -> None:
    """Only the token is needed."""
    cloud.serve()
    flow_id = await _start_user_flow(hass)

    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_ACCESS_TOKEN: "token"})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Han"
    assert result["data"] == {CONF_ACCESS_TOKEN: "token"}
    assert result["result"].unique_id == "account-1"
    assert cloud.state(AC).state == "cool"


@pytest.mark.parametrize(("answer", "error"), FAILURES)
async def test_user_flow_shows_the_error_and_recovers(
    hass: HomeAssistant, cloud: Cloud, aioclient_mock, answer: dict[str, Any], error: str
) -> None:
    _fail_account(aioclient_mock, answer)
    flow_id = await _start_user_flow(hass)

    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_ACCESS_TOKEN: "token"})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    cloud.serve()
    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_ACCESS_TOKEN: "token"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


@pytest.mark.parametrize("token", ["test-token", "second-token-of-the-account"])
async def test_user_flow_rejects_the_same_account(
    hass: HomeAssistant, cloud: Cloud, token: str
) -> None:
    await cloud.setup()
    flow_id = await _start_user_flow(hass)

    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_ACCESS_TOKEN: token})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_user_flow_accepts_another_account(hass: HomeAssistant, cloud: Cloud) -> None:
    cloud.entry.add_to_hass(hass)
    cloud.account["id"] = "account-2"
    cloud.serve()
    flow_id = await _start_user_flow(hass)

    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_ACCESS_TOKEN: "other"})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def _start_reauth(hass: HomeAssistant, cloud: Cloud, aioclient_mock) -> str:
    """Reject the token in a poll, and return the flow that starts."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(APPLIANCES_URL, status=HTTPStatus.UNAUTHORIZED)
    await cloud.entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    (flow,) = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == SOURCE_REAUTH
    return flow["flow_id"]


async def test_reauth_changes_only_the_token(
    hass: HomeAssistant, cloud: Cloud, aioclient_mock
) -> None:
    """The default temperatures of the user stay."""
    await cloud.setup()
    options = {CONF_COOL_TEMP: 25, CONF_HEAT_TEMP: 22}
    hass.config_entries.async_update_entry(cloud.entry, options=options)
    flow_id = await _start_reauth(hass, cloud, aioclient_mock)
    cloud.serve()

    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_ACCESS_TOKEN: "new"})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert cloud.entry.data == {CONF_ACCESS_TOKEN: "new"}
    assert cloud.entry.options == options
    assert cloud.state(AC).state == "cool"


async def test_reauth_shows_an_error_for_another_rejected_token(
    hass: HomeAssistant, cloud: Cloud, aioclient_mock
) -> None:
    await cloud.setup()
    flow_id = await _start_reauth(hass, cloud, aioclient_mock)
    _fail_account(aioclient_mock, {"status": HTTPStatus.UNAUTHORIZED})

    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_ACCESS_TOKEN: "bad"})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_reauth_rejects_a_token_of_another_account(
    hass: HomeAssistant, cloud: Cloud, aioclient_mock
) -> None:
    await cloud.setup()
    flow_id = await _start_reauth(hass, cloud, aioclient_mock)
    cloud.account["id"] = "account-2"
    cloud.serve()

    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_ACCESS_TOKEN: "other"})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    assert cloud.entry.data == {CONF_ACCESS_TOKEN: "test-token"}


async def test_options_change_the_default_temperature(hass: HomeAssistant, cloud: Cloud) -> None:
    """The entry reloads with the new default."""
    cloud.appliances["appliance-ac"]["settings"].update(mode="cool", temp="")
    await cloud.setup()
    result = await hass.config_entries.options.async_init(cloud.entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_COOL_TEMP: 25, CONF_HEAT_TEMP: 22}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY

    path = "/appliances/appliance-ac/aircon_settings"
    cloud.respond(path, cloud.appliances["appliance-ac"]["settings"])
    await cloud.act("climate.set_hvac_mode", AC, hvac_mode="cool")
    assert cloud.commands == [(path, {"operation_mode": "cool", "temperature": "25"})]


async def test_yaml_is_imported_once(hass: HomeAssistant, cloud: Cloud) -> None:
    """The temperatures in YAML become options. A later start does not import again."""
    cloud.serve()
    config = {DOMAIN: {CONF_ACCESS_TOKEN: "yaml-token", CONF_COOL_TEMP: 26}}
    assert await async_setup_component(hass, DOMAIN, config)
    await hass.async_block_till_done()

    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert entry.data == {CONF_ACCESS_TOKEN: "yaml-token"}
    assert entry.options == {CONF_COOL_TEMP: 26, CONF_HEAT_TEMP: 20}
    assert entry.unique_id == "account-1"

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "import"}, data=config[DOMAIN]
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(("answer", "reason"), FAILURES)
async def test_yaml_import_reports_why_it_failed(
    hass: HomeAssistant, aioclient_mock, answer: dict[str, Any], reason: str
) -> None:
    _fail_account(aioclient_mock, answer)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "import"}, data={CONF_ACCESS_TOKEN: "yaml-token"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason


def _version_1_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id=DOMAIN,
        data={CONF_ACCESS_TOKEN: "test-token", CONF_COOL_TEMP: 25.0, CONF_HEAT_TEMP: 22.0},
    )


async def test_version_1_entry_is_migrated(hass: HomeAssistant, cloud: Cloud) -> None:
    """The temperatures move to the options, and the entry gets the account ID."""
    cloud.entry = _version_1_entry()
    await cloud.setup()

    assert cloud.entry.version == 2
    assert cloud.entry.data == {CONF_ACCESS_TOKEN: "test-token"}
    assert cloud.entry.options == {CONF_COOL_TEMP: 25.0, CONF_HEAT_TEMP: 22.0}
    assert cloud.entry.unique_id == "account-1"


async def test_version_1_entry_works_without_the_account_id(
    hass: HomeAssistant, cloud: Cloud, aioclient_mock
) -> None:
    """The setup continues, and a later reauthentication sets the account ID."""
    cloud.entry = _version_1_entry()
    cloud.account.clear()
    await cloud.setup()
    assert cloud.entry.state is ConfigEntryState.LOADED
    assert cloud.entry.unique_id == DOMAIN

    flow_id = await _start_reauth(hass, cloud, aioclient_mock)
    cloud.account["id"] = "account-1"
    cloud.serve()
    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_ACCESS_TOKEN: "new"})
    await hass.async_block_till_done()

    assert result["reason"] == "reauth_successful"
    assert cloud.entry.unique_id == "account-1"


async def test_entry_of_a_newer_version_is_not_loaded(hass: HomeAssistant, cloud: Cloud) -> None:
    entry = MockConfigEntry(domain=DOMAIN, version=3, data={CONF_ACCESS_TOKEN: "test-token"})
    entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.MIGRATION_ERROR

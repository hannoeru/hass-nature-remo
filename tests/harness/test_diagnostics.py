"""Check what a diagnostics download shows."""

import json

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from tests.harness.cloud import Cloud


async def test_diagnostics_show_the_responses_without_personal_data(
    hass: HomeAssistant, cloud: Cloud, hass_client
) -> None:
    """A malformed appliance is included, because that is what a report is about."""
    assert await async_setup_component(hass, "diagnostics", {})
    cloud.devices[1].update(
        serial_number="1W000000000001",
        mac_address="aa:bb:cc:00:00:01",
        bt_mac_address="aa:bb:cc:00:00:02",
        users=[{"id": "user-1", "nickname": "Private name"}],
    )
    del cloud.appliances["appliance-tv"]["tv"]
    await cloud.setup()

    client = await hass_client()
    response = await client.get(f"/api/diagnostics/config_entry/{cloud.entry.entry_id}")
    data = (await response.json())["data"]

    assert data["last_update_success"] is True
    assert "appliance-tv" in [item["id"] for item in data["responses"]["/appliances"]]
    assert data["responses"]["/devices"][1]["newest_events"]["te"]["val"] == 21.5
    text = json.dumps(data)
    for private in (
        "test-token",
        "account-1",
        "1W000000000001",
        "aa:bb:cc:00:00",
        "Private name",
    ):
        assert private not in text

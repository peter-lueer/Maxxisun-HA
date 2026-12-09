import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maxxisun.const import API_BASE_URL, DOMAIN


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


async def test_setup_entry_v1(hass: HomeAssistant, aioclient_mock):
    """A v1 entry (without api_version) sets up sensor, number and select entities."""
    aioclient_mock.get(
        f"{API_BASE_URL}/api/device/last",
        json={"deviceId": "maxxi-1", "SOC": 50, "Pccu": 100, "PV_power_total": 200, "batteriesInfo": []},
    )
    aioclient_mock.get(f"{API_BASE_URL}/api/device/config", json={"minSOC": 10, "powerMeter": 8})
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"email": "user@example.com", "ccu": "CCU-1", "token": "test-token", "API_POLL_INTERVAL": 30},
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    data = hass.data[DOMAIN][entry.entry_id]
    assert data["token"] == "test-token"
    assert data["API_POLL_INTERVAL"] == 30
    assert hass.states.get("sensor.maxxi_1_state_of_charge").state == "50"
    assert hass.states.get("number.maxxi_1_minimum_soc").state == "10"
    assert hass.states.get("select.maxxi_1_power_meter_type").state == "shelly_3em"

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_v1_relogin_on_401(hass: HomeAssistant, aioclient_mock):
    """An expired v1 JWT is renewed with the stored email + CCU id."""
    calls = {"n": 0}
    from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

    async def last(method, url, data):
        calls["n"] += 1
        auth = aioclient_mock.mock_calls[-1][3]["Authorization"]
        if auth != "Bearer new-token":
            return AiohttpClientMockResponse(method, url, status=401)
        return AiohttpClientMockResponse(method, url, json={"deviceId": "maxxi-1", "SOC": 60})

    aioclient_mock.get(f"{API_BASE_URL}/api/device/last", side_effect=last)
    aioclient_mock.get(f"{API_BASE_URL}/api/device/config", json={})
    aioclient_mock.post(f"{API_BASE_URL}/api/authentication/log-in", json={"jwt": "new-token"})
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"email": "a@b.de", "ccu": "maxxi-1", "token": "old", "API_POLL_INTERVAL": 30, "ignoreSSL": False},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.data["token"] == "new-token"
    assert hass.states.get("sensor.maxxi_1_state_of_charge").state == "60"


async def test_v1_relogin_backoff(hass: HomeAssistant, aioclient_mock):
    """A rejected re-login is not repeated on every poll."""
    from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

    state = {"expired": False, "logins": 0}

    async def last(method, url, data):
        if state["expired"]:
            return AiohttpClientMockResponse(method, url, status=401)
        return AiohttpClientMockResponse(method, url, json={"deviceId": "maxxi-1", "SOC": 60})

    async def login(method, url, data):
        state["logins"] += 1
        return AiohttpClientMockResponse(method, url, status=401)

    aioclient_mock.get(f"{API_BASE_URL}/api/device/last", side_effect=last)
    aioclient_mock.get(f"{API_BASE_URL}/api/device/config", json={})
    aioclient_mock.post(f"{API_BASE_URL}/api/authentication/log-in", side_effect=login)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"email": "a@b.de", "ccu": "maxxi-1", "token": "old", "API_POLL_INTERVAL": 30, "ignoreSSL": False},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]

    state["expired"] = True
    for _ in range(3):
        await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert state["logins"] == 1


async def test_v1_write_relogin_on_401(hass: HomeAssistant, aioclient_mock):
    """Writing a setting with an expired JWT logs in again and repeats the write."""
    from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

    puts = []

    async def put(method, url, data):
        if aioclient_mock.mock_calls[-1][3]["Authorization"] != "Bearer new-token":
            return AiohttpClientMockResponse(method, url, status=401)
        puts.append(data)
        return AiohttpClientMockResponse(method, url, json=data)

    aioclient_mock.get(f"{API_BASE_URL}/api/device/last", json={"deviceId": "maxxi-1", "SOC": 60})
    aioclient_mock.get(f"{API_BASE_URL}/api/device/config", json={"minSOC": 10, "maxSOC": 95})
    aioclient_mock.put(f"{API_BASE_URL}/api/device/config", side_effect=put)
    aioclient_mock.post(f"{API_BASE_URL}/api/authentication/log-in", json={"jwt": "new-token"})
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"email": "a@b.de", "ccu": "maxxi-1", "token": "old", "API_POLL_INTERVAL": 30, "ignoreSSL": False},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        "number", "set_value", {"entity_id": "number.maxxi_1_minimum_soc", "value": 20}, blocking=True
    )
    assert entry.data["token"] == "new-token"
    assert len(puts) == 1
    assert puts[0]["minSOC"] == 20 and puts[0]["maxSOC"] == 95 and puts[0]["deviceId"] == "maxxi-1"
    assert hass.states.get("number.maxxi_1_minimum_soc").state == "20"


async def test_v1_entities_metadata(hass: HomeAssistant, aioclient_mock):
    """Limits of the v1 numbers, statistics metadata of SoC and the last update sensor."""
    aioclient_mock.get(
        f"{API_BASE_URL}/api/device/last",
        json={"deviceId": "maxxi-1", "SOC": 50, "wifiStrength": -60, "date": 1796670944153},
    )
    aioclient_mock.get(f"{API_BASE_URL}/api/device/config", json={"minSOC": 10, "maxOutputPower": 600})
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"email": "user@example.com", "ccu": "CCU-1", "token": "test-token", "API_POLL_INTERVAL": 30},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    min_soc = hass.states.get("number.maxxi_1_minimum_soc")
    assert min_soc.attributes["min"] == 0 and min_soc.attributes["max"] == 100
    assert hass.states.get("number.maxxi_1_micro_inverter_max_power").attributes["max"] == 1000

    soc = hass.states.get("sensor.maxxi_1_state_of_charge")
    assert soc.attributes["device_class"] == "battery"
    assert soc.attributes["state_class"] == "measurement"
    assert "last_update" not in soc.attributes
    assert hass.states.get("sensor.maxxi_1_wi_fi_signal").attributes["device_class"] == "signal_strength"

    last_update = hass.states.get("sensor.maxxi_1_last_update")
    assert last_update.attributes["device_class"] == "timestamp"
    assert last_update.state.startswith("2026-12-")


async def test_v1_unusable_timestamp_and_missing_device_id(hass: HomeAssistant, aioclient_mock):
    """A timestamp that is not a number does not break the sensors; without deviceId the CCU ID is used."""
    aioclient_mock.get(f"{API_BASE_URL}/api/device/last", json={"SOC": 50, "date": "n/a"})
    aioclient_mock.get(f"{API_BASE_URL}/api/device/config", json={})
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"email": "user@example.com", "ccu": "maxxi-9", "token": "test-token", "API_POLL_INTERVAL": 30},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.maxxi_9_state_of_charge").state == "50"
    assert hass.states.get("sensor.maxxi_9_last_update").state == "unknown"

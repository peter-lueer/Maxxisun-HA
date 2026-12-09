"""Tests for the CCUv2 (command API) support, backend mocked."""

import json

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maxxisun.const import API_V2_BASE_URL, API_V2_KEY, DOMAIN

DEVICE = {
    "name": "ccu2-abc123",
    "type": 2,
    "firmwareVersion": "2.16.0",
    "smartMeterType": 9,
    "smartMeterIP": "192.168.0.12",
    "limitBatteryDischarge": 10,
    "limitBatteryCharge": 95,
    "offlinePowerOutput": 300,
    "limitCCUPowerOut": 100,
    "upsMode": False,
    "autoCal": True,
    "chargePlan": "none",
    "r2pLic": "none",
    "inverterVariant": "X",
}


V1_DEVICE = {"name": "maxxi-3ecbf0-816", "type": 1, "firmwareVersion": 0.48}


class FakeBackend:
    """Dispatch on the `cmd` header like the real backend."""

    def __init__(self):
        self.calls = []
        self.device = dict(DEVICE)
        self.extra_devices = []
        self.batteries = [
            [5222, 3864, 74, 0, 147, 52820, 643, "6.7.1"],
            [5376, 3763, 70, 0, 183, 52860, 307, "6.7.1"],
        ]

    def handle(self, cmd, body, headers):
        self.calls.append((cmd, body, headers))
        assert headers["api"] == API_V2_KEY
        if cmd == "LOGIN":
            if headers["token"] != "":
                return {"error": 2}
            return {"error": 0, "token": "session-token"}
        if cmd == "CONFIRM":
            assert headers["token"] == "session-token"
            if body["code"] != "123456":
                return {"error": 8}
            # real backend: no new token on CONFIRM, the LOGIN token becomes the session token
            return {"error": 0, "confirmed": True, "user": {"devices": [self.device, V1_DEVICE, *self.extra_devices]}}
        assert headers["token"] in ("session-token", "rotated-token")
        if cmd == "GET_USER":
            return {"error": 0, "token": "rotated-token", "user": {"devices": [self.device]}}
        if cmd == "DATA" and body["requestType"] == "live":
            return {"error": 0, "data": [850, 400, 72.5, None, 300, 41.5]}
        if cmd == "DATA" and body["requestType"] == "liveBttr":
            return {"error": 0, "data": self.batteries}
        if cmd == "DATA" and body["requestType"] == "today":
            return {"error": 0, "data": [5.2, 3.1, 1.0, 0.8, 0.5, 2.0]}
        if cmd == "UPDATE_DEVICE":
            self.device = dict(body)
            return {"error": 0, "user": {"devices": [self.device]}}
        if cmd == "STATUS_DEVICE":
            return {
                "error": 0,
                "data": {
                    body["name"]: {
                        "texts": [{"header": "Offline Leistungsmodus", "info": "..."}],
                        "timestamp": 1796670944153,
                    }
                },
            }
        return {"error": 1}


@pytest.fixture
def backend(aioclient_mock):
    fb = FakeBackend()

    from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

    async def side_effect(method, url, data=None):
        # the mock records (method, url, data, headers) right before calling the side effect
        headers = aioclient_mock.mock_calls[-1][3]
        body = json.loads(data) if data else {}
        result = fb.handle(headers["cmd"], body, headers)
        return AiohttpClientMockResponse(method, url, json=result)

    aioclient_mock.post(API_V2_BASE_URL, side_effect=side_effect)
    return fb


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


async def test_config_flow_v2(hass: HomeAssistant, backend):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] == FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "v2"})
    assert result["step_id"] == "v2"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"email": "a@b.de", "API_POLL_INTERVAL": 30, "ignoreSSL": False}
    )
    assert result["step_id"] == "v2_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"code": "000", "clear_tokens": False})
    assert result["errors"] == {"base": "invalid_code"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": "123456", "clear_tokens": False}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"]["token"] == "session-token"
    assert result["data"]["device_name"] == "ccu2-abc123"
    assert result["data"]["api_version"] == "v2"
    login = backend.calls[0]
    assert login[0] == "LOGIN" and login[1] == {"email": "a@b.de", "lpv": 2}


async def test_setup_and_write_v2(hass: HomeAssistant, backend):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "api_version": "v2",
            "email": "a@b.de",
            "token": "session-token",
            "API_POLL_INTERVAL": 30,
            "ignoreSSL": False,
            "device_name": "ccu2-abc123",
            "device_type": 2,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # rotated token persisted
    assert entry.data["token"] == "rotated-token"

    states = {s.entity_id: s.state for s in hass.states.async_all()}
    assert states["sensor.ccu2_abc123_pv_power"] == "850"
    assert states["sensor.ccu2_abc123_state_of_charge"] == "72.5"
    assert states["sensor.ccu2_abc123_grid_power"] == "unknown"
    assert states["sensor.ccu2_abc123_status"] == "Offline Leistungsmodus"
    assert states["sensor.ccu2_abc123_battery_2_soc"] == "70"
    assert states["sensor.ccu2_abc123_battery_1_voltage"] == "52.82"
    assert states["sensor.ccu2_abc123_battery_1_software_version"] == "6.7.1"
    assert states["sensor.ccu2_abc123_battery_capacity_total"] == "10598.0"
    assert states["sensor.ccu2_abc123_battery_power"] == "-330.0"
    assert states["sensor.ccu2_abc123_ccu_temperature"] == "41.5"
    assert states["sensor.ccu2_abc123_grid_feed_in_today"] == "2.0"
    assert states["sensor.ccu2_abc123_firmware_version"] == "2.16.0"
    assert states["number.ccu2_abc123_maximum_soc"] == "95"
    assert states["select.ccu2_abc123_power_meter_type"] == "shelly_3em_pro"
    assert states["select.ccu2_abc123_charge_plan"] == "none"
    assert states["switch.ccu2_abc123_ups_mode"] == "off"
    assert states["switch.ccu2_abc123_automatic_calibration"] == "on"

    await hass.services.async_call(
        "number", "set_value", {"entity_id": "number.ccu2_abc123_maximum_soc", "value": 90}, blocking=True
    )
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.ccu2_abc123_charge_plan", "option": "time"}, blocking=True
    )
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.ccu2_abc123_ups_mode"}, blocking=True)
    updates = [c for c in backend.calls if c[0] == "UPDATE_DEVICE"]
    assert len(updates) == 3
    last = updates[-1][1]
    assert last["limitBatteryCharge"] == 90 and last["chargePlan"] == "time" and last["upsMode"] is True
    assert last["name"] == "ccu2-abc123"
    assert hass.states.get("switch.ccu2_abc123_ups_mode").state == "on"

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_options_flow_and_duplicate_v2(hass: HomeAssistant, backend):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="v2_ccu2-abc123",
        data={
            "api_version": "v2",
            "email": "a@b.de",
            "token": "session-token",
            "API_POLL_INTERVAL": 30,
            "ignoreSSL": False,
            "device_name": "ccu2-abc123",
            "device_type": 2,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # options: change interval -> entry reloads with the new interval
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"API_POLL_INTERVAL": 60, "ignoreSSL": False}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    assert coordinator.update_interval.total_seconds() == 60

    # duplicate: setting up the same CCUv2 again aborts
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "v2"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"email": "a@b.de", "API_POLL_INTERVAL": 30, "ignoreSSL": False}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": "123456", "clear_tokens": False}
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_v2_fewer_requests(hass: HomeAssistant, backend):
    """Battery and status data are not requested on every poll."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "api_version": "v2",
            "email": "a@b.de",
            "token": "session-token",
            "API_POLL_INTERVAL": 30,
            "ignoreSSL": False,
            "device_name": "ccu2-abc123",
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    await coordinator.async_refresh()
    await coordinator.async_refresh()
    kinds = [c[1].get("requestType", c[0]) for c in backend.calls if c[0] in ("DATA", "STATUS_DEVICE")]
    assert kinds.count("live") == 3
    assert kinds.count("liveBttr") == 1
    assert kinds.count("STATUS_DEVICE") == 1
    assert kinds.count("today") == 1
    # energy dashboard: house energy uses state_class total with a daily last_reset
    state = hass.states.get("sensor.ccu2_abc123_house_energy_today")
    assert state.attributes["state_class"] == "total"
    assert state.attributes["last_reset"] is not None
    assert hass.states.get("sensor.ccu2_abc123_grid_feed_in_today").attributes["state_class"] == "total_increasing"


async def test_battery_energy_trapezoidal(hass: HomeAssistant, backend, freezer):
    """Charge/discharge energy per battery: trapezoidal integral of the battery power, restored on restart."""
    from homeassistant.components.sensor import SensorExtraStoredData
    from homeassistant.core import State
    from pytest_homeassistant_custom_component.common import mock_restore_cache_with_extra_data

    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State("sensor.ccu2_abc123_battery_1_discharge_energy", "1.5"),
                SensorExtraStoredData(1.5, "kWh").as_dict(),
            )
        ],
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "api_version": "v2",
            "email": "a@b.de",
            "token": "session-token",
            "API_POLL_INTERVAL": 30,
            "ignoreSSL": False,
            "device_name": "ccu2-abc123",
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]

    discharge1 = "sensor.ccu2_abc123_battery_1_discharge_energy"
    charge2 = "sensor.ccu2_abc123_battery_2_charge_energy"
    assert float(hass.states.get(discharge1).state) == 1.5  # restored
    assert float(hass.states.get(charge2).state) == 0
    state = hass.states.get(discharge1)
    assert state.attributes["state_class"] == "total_increasing"
    assert state.attributes["unit_of_measurement"] == "kWh"

    # 30 s later: battery data is cached -> no new sample, no change
    freezer.tick(30)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert float(hass.states.get(discharge1).state) == 1.5

    # 60 s after the first sample: battery 1 discharges 253 W, battery 2 charges 400 W
    backend.batteries = [
        [5222, 3860, 74, 0, 253, 52820, 643, "6.7.1"],
        [5376, 3770, 70, 400, 0, 52860, 307, "6.7.1"],
    ]
    freezer.tick(30)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    # trapezoid: (147 + 253) / 2 W * 60 s = 12000 J = 0.003333 kWh
    assert float(hass.states.get(discharge1).state) == pytest.approx(1.5 + 200 * 60 / 3600 / 1000, abs=1e-6)
    # (0 + 400) / 2 W * 60 s
    assert float(hass.states.get(charge2).state) == pytest.approx(200 * 60 / 3600 / 1000, abs=1e-6)

    # a gap of 20 minutes (e.g. outage) is not integrated
    freezer.tick(1200)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert float(hass.states.get(charge2).state) == pytest.approx(200 * 60 / 3600 / 1000, abs=1e-6)


V2_ENTRY_DATA = {
    "api_version": "v2",
    "email": "a@b.de",
    "token": "session-token",
    "API_POLL_INTERVAL": 30,
    "ignoreSSL": False,
    "device_name": "ccu2-abc123",
}


async def test_v2_write_uses_current_device(hass: HomeAssistant, backend):
    """A setting changed in the app since the last poll is not written back with its old value."""
    entry = MockConfigEntry(domain=DOMAIN, data=dict(V2_ENTRY_DATA))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    backend.device["limitBatteryDischarge"] = 25  # changed in the app
    await hass.services.async_call(
        "number", "set_value", {"entity_id": "number.ccu2_abc123_maximum_soc", "value": 90}, blocking=True
    )
    sent = [c for c in backend.calls if c[0] == "UPDATE_DEVICE"][-1][1]
    assert sent["limitBatteryCharge"] == 90
    assert sent["limitBatteryDischarge"] == 25
    assert hass.states.get("number.ccu2_abc123_minimum_soc").state == "25"


async def test_v2_batteries_added_later(hass: HomeAssistant, backend, freezer):
    """Battery sensors appear without a reload when the batteries are only reported after setup."""
    batteries = backend.batteries
    backend.batteries = []
    entry = MockConfigEntry(domain=DOMAIN, data=dict(V2_ENTRY_DATA))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    assert hass.states.get("sensor.ccu2_abc123_battery_1_soc") is None

    backend.batteries = batteries[:1]
    freezer.tick(61)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.ccu2_abc123_battery_1_soc").state == "74"
    assert hass.states.get("sensor.ccu2_abc123_battery_capacity_total").state == "5222.0"
    assert hass.states.get("sensor.ccu2_abc123_battery_2_soc") is None

    backend.batteries = batteries
    freezer.tick(61)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.ccu2_abc123_battery_2_soc").state == "70"
    assert hass.states.get("sensor.ccu2_abc123_battery_capacity_total").state == "10598.0"

    assert await hass.config_entries.async_unload(entry.entry_id)


async def _start_v2_flow(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "v2"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"email": "a@b.de", "API_POLL_INTERVAL": 30, "ignoreSSL": False}
    )
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"code": "123456", "clear_tokens": False})


async def test_config_flow_v2_device_selection(hass: HomeAssistant, backend):
    """With several CCUv2 devices in the account the user chooses one (CCUv1 devices are not offered)."""
    backend.extra_devices = [{**DEVICE, "name": "ccu2-second"}]
    result = await _start_v2_flow(hass)
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "v2_device"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"device_name": "ccu2-second"})
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"]["device_name"] == "ccu2-second"
    assert result["result"].unique_id == "v2_ccu2-second"


async def _setup_v2_entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="v2_ccu2-abc123", data=dict(V2_ENTRY_DATA))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_reauth_v2(hass: HomeAssistant, backend):
    """Re-authentication requests a new code and stores the new token in the existing entry."""
    entry = await _setup_v2_entry(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["step_id"] == "v2_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": "123456", "clear_tokens": False}
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_reauth_v2_other_account(hass: HomeAssistant, backend):
    """A token of an account that does not contain the device is not stored."""
    entry = await _setup_v2_entry(hass)
    token = entry.data["token"]
    backend.device = {**DEVICE, "name": "ccu2-other"}
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": "123456", "clear_tokens": False}
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_device_not_found"
    assert entry.data["token"] == token


async def test_reauth_v2_login_error_stays_in_reauth(hass: HomeAssistant, backend, monkeypatch):
    """A failed code request shows the error on the re-auth dialog, not the setup form with an editable email."""
    entry = await _setup_v2_entry(hass)
    result = await entry.start_reauth_flow(hass)

    handle = backend.handle
    monkeypatch.setattr(
        backend, "handle", lambda cmd, body, headers: {"error": 4} if cmd == "LOGIN" else handle(cmd, body, headers)
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["errors"] == {"base": "user_not_found"}


async def test_v2_cluster_batteries_of_other_device_not_used(hass: HomeAssistant, backend):
    """Cluster answer: an empty list for this device is not replaced by another CCU's batteries."""
    backend.batteries = {"ccu2-abc123": [], "ccu2-other": backend.batteries}
    await _setup_v2_entry(hass)
    assert hass.states.get("sensor.ccu2_abc123_battery_1_soc") is None
    assert hass.states.get("sensor.ccu2_abc123_battery_capacity_total") is None


async def test_v2_last_update_sensor_instead_of_attribute(hass: HomeAssistant, backend):
    """One diagnostic timestamp sensor; the other sensors have no attribute that changes on every poll."""
    await _setup_v2_entry(hass)
    assert hass.states.get("sensor.ccu2_abc123_last_update").attributes["device_class"] == "timestamp"
    assert hass.states.get("sensor.ccu2_abc123_last_update").state not in ("unknown", "unavailable")
    assert "last_update" not in hass.states.get("sensor.ccu2_abc123_pv_power").attributes
    # status timestamp is timezone aware (UTC)
    assert hass.states.get("sensor.ccu2_abc123_status").attributes["timestamp"].endswith("+00:00")


async def test_battery_energy_with_long_poll_interval(hass: HomeAssistant, backend, freezer):
    """With the maximum polling interval (600 s) two regular samples are still integrated."""
    entry = MockConfigEntry(domain=DOMAIN, data={**V2_ENTRY_DATA, "API_POLL_INTERVAL": 600})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]

    freezer.tick(601)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    # battery 1 discharges constantly with 147 W
    state = hass.states.get("sensor.ccu2_abc123_battery_1_discharge_energy")
    assert float(state.state) == pytest.approx(147 * 601 / 3600 / 1000, abs=1e-6)

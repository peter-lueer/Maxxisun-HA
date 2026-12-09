from typing import Final
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorStateClass,
)

DOMAIN = "maxxisun"
API_BASE_URL = "https://maxxisun.app:3000"
DEFAULT_POLL_INTERVAL: int = 30

# region API version
CONF_API_VERSION: Final = "api_version"
API_VERSION_V1: Final = "v1"
API_VERSION_V2: Final = "v2"

# CCUv2 backend (taken from the Maxxicharge Android app 1.5.0, environment config)
API_V2_BASE_URL: Final = "https://api.maxxisun.app:3000"
API_V2_KEY: Final = "ff83180d-b551-4763-b245-8f08c70f5df3"
API_V2_APP_VERSION: Final = "1.5.0 (e3e6416)"
# The app sends navigator.userAgent of its WebView here
API_V2_PLATFORM: Final = (
    "Mozilla/5.0 (Linux; Android 14; K; wv) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Version/4.0 Chrome/131.0.0.0 Mobile Safari/537.36"
)
API_V2_LOGIN_PROTOCOL_VERSION: Final = 2

# config entry keys for v2
CONF_DEVICE_NAME: Final = "device_name"
CONF_DEVICE_TYPE: Final = "device_type"
# endregion

# region Conf
LANG_DE: Final = "de"


SENSOR_MAP = {
    "SOC": ("state_of_charge", "%", "mdi:battery", False, SensorStateClass.MEASUREMENT, SensorDeviceClass.BATTERY),
    "wifiStrength": (
        "wifi_strength",
        "dBm",
        "mdi:wifi",
        False,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.SIGNAL_STRENGTH,
    ),
    "Pccu": (
        "power_out",
        "W",
        "mdi:power-plug-battery-outline",
        True,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.POWER,
    ),
    "Pr": (
        "power_from_grid",
        "W",
        "mdi:transmission-tower-export",
        True,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.POWER,
    ),
    "PV_power_total": (
        "pv_power_total",
        "W",
        "mdi:solar-power-variant",
        False,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.POWER,
    ),
    "firmwareVersion": ("firmware_version", None, "mdi:information-outline", False, None, None),
}
# field -> (translation_key, unit, icon, writable, min, max)
CONTROL_NUMBER_MAP = {
    "numberOfBatteries": ("number_of_batteries", None, "mdi:battery-plus-outline", True, 0, 16),
    "minSOC": ("min_soc", "%", "mdi:percent", True, 0, 100),
    "maxSOC": ("max_soc", "%", "mdi:percent", True, 0, 100),
    "maxOutputPower": ("max_output_power", "W", "mdi:power-plug-outline", True, 0, 1000),
    "baseLoad": ("base_load", "W", None, True, 0, 1000),
    "threshold": ("threshold", "W", None, True, 0, 1000),
    "offlineOutput": ("offline_output", "W", "mdi:power-plug-outline", True, 0, 1000),
}
CONTROL_SELECT_MAP = {
    "powerMeter": (
        "power_meter",
        None,
        "mdi:gauge",
        True,
        [
            {"Key": "none", "Value": 99},
            {"Key": "poweropti", "Value": 1},
            {"Key": "ecotracker", "Value": 4},
            {"Key": "shelly_3em", "Value": 8},
            {"Key": "shelly_3em_pro", "Value": 9},
        ],
    ),
    "ccuSpeed": (
        "ccu_speed",
        None,
        "mdi:speedometer",
        True,
        [
            {"Key": "slow", "Value": 1},
            {"Key": "normal", "Value": 2},
            {"Key": "fast", "Value": 3},
        ],
    ),
    "dcAlgorithm": (
        "dc_algorithm",
        None,
        "mdi:chip",
        True,
        [
            {"Key": "basic", "Value": 1},
            {"Key": "forced", "Value": 2},
        ],
    ),
}
CONTROL_DIAGNOSTIC_MAP = {
    "meterIp": ("meter_ip", None, "mdi:ip-network-outline", False),
}


# region CCUv2
# Index of the values in the "live" data array (DATA / requestType "live", v3)
V2_LIVE_INDEX = {"PV": 0, "CONS": 1, "CAP": 2, "GRD": 3, "CCU": 4, "TEMP": 5}
# Index of the values in the "today" data array (DATA / requestType "today", v3), unit kWh
V2_TODAY_INDEX = {"PV": 0, "CONS": 1, "CCUCONS": 2, "CCUFEED": 3, "GRDCONS": 4, "GRDFEED": 5}

# key: (translation_key, unit, icon, force_int, state_class, device_class)
V2_SENSOR_MAP = {
    "live_PV": (
        "v2_pv_power",
        "W",
        "mdi:solar-power-variant",
        True,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.POWER,
    ),
    "live_CONS": (
        "v2_house_power",
        "W",
        "mdi:home-lightning-bolt-outline",
        True,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.POWER,
    ),
    "live_CAP": ("state_of_charge", "%", "mdi:battery", False, SensorStateClass.MEASUREMENT, SensorDeviceClass.BATTERY),
    "live_GRD": (
        "v2_grid_power",
        "W",
        "mdi:transmission-tower",
        True,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.POWER,
    ),
    "live_CCU": (
        "v2_ccu_power",
        "W",
        "mdi:power-plug-battery-outline",
        True,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.POWER,
    ),
    "live_TEMP": (
        "v2_ccu_temperature",
        "°C",
        "mdi:thermometer",
        False,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.TEMPERATURE,
    ),
    "today_PV": (
        "v2_pv_energy_today",
        "kWh",
        "mdi:solar-power-variant",
        False,
        SensorStateClass.TOTAL_INCREASING,
        SensorDeviceClass.ENERGY,
    ),
    "today_CONS": (
        "v2_house_energy_today",
        "kWh",
        "mdi:home-lightning-bolt-outline",
        False,
        SensorStateClass.TOTAL,
        SensorDeviceClass.ENERGY,
    ),
    "today_CCUCONS": (
        "v2_ccu_consumption_today",
        "kWh",
        "mdi:battery-arrow-up-outline",
        False,
        SensorStateClass.TOTAL_INCREASING,
        SensorDeviceClass.ENERGY,
    ),
    "today_CCUFEED": (
        "v2_ccu_feed_today",
        "kWh",
        "mdi:battery-arrow-down-outline",
        False,
        SensorStateClass.TOTAL_INCREASING,
        SensorDeviceClass.ENERGY,
    ),
    "today_GRDCONS": (
        "v2_grid_consumption_today",
        "kWh",
        "mdi:transmission-tower-import",
        False,
        SensorStateClass.TOTAL_INCREASING,
        SensorDeviceClass.ENERGY,
    ),
    "today_GRDFEED": (
        "v2_grid_feed_today",
        "kWh",
        "mdi:transmission-tower-export",
        False,
        SensorStateClass.TOTAL_INCREASING,
        SensorDeviceClass.ENERGY,
    ),
}

# Per battery values from DATA liveBttr (index in the battery array, labels from the app's battery page)
# key: (index, translation_key, unit, icon, factor, state_class, device_class, diagnostic)
V2_BATTERY_MAP = {
    "capacity": (0, "v2_battery_capacity", "Wh", "mdi:battery-high", 1, None, SensorDeviceClass.ENERGY_STORAGE, False),
    "stored": (
        1,
        "v2_battery_stored",
        "Wh",
        "mdi:battery-medium",
        1,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.ENERGY_STORAGE,
        False,
    ),
    "soc": (2, "v2_battery_soc", "%", "mdi:battery", 1, SensorStateClass.MEASUREMENT, SensorDeviceClass.BATTERY, False),
    "power_in": (
        3,
        "v2_battery_power_in",
        "W",
        "mdi:battery-arrow-up-outline",
        1,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.POWER,
        False,
    ),
    "power_out": (
        4,
        "v2_battery_power_out",
        "W",
        "mdi:battery-arrow-down-outline",
        1,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.POWER,
        False,
    ),
    "voltage": (
        5,
        "v2_battery_voltage",
        "V",
        "mdi:flash-triangle-outline",
        0.001,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.VOLTAGE,
        False,
    ),
    "sw_version": (7, "v2_battery_sw_version", None, "mdi:information-outline", None, None, None, True),
}

# Device attributes shown as diagnostic sensors: field -> (translation_key, unit, icon, writable)
V2_DIAGNOSTIC_MAP = {
    "firmwareVersion": ("firmware_version", None, "mdi:information-outline", False),
    "smartMeterIP": ("meter_ip", None, "mdi:ip-network-outline", False),
    "inverterVariant": ("v2_inverter_variant", None, "mdi:information-outline", False),
    "r2pLic": ("v2_r2p_license", None, "mdi:license", False),
}

# field -> (translation_key, unit, icon, writable, min, max)  (limits from the app, type V2)
V2_CONTROL_NUMBER_MAP = {
    "limitBatteryDischarge": ("min_soc", "%", "mdi:percent", True, 0, 100),
    "limitBatteryCharge": ("max_soc", "%", "mdi:percent", True, 20, 100),
    "offlinePowerOutput": ("offline_output", "W", "mdi:power-plug-outline", True, 65, 800),
    "limitCCUPowerOut": ("v2_limit_ccu_power_out", "%", "mdi:percent", True, 0, 100),
}

V2_CONTROL_SELECT_MAP = {
    "smartMeterType": (
        "power_meter",
        None,
        "mdi:gauge",
        True,
        [
            {"Key": "none", "Value": 99},
            {"Key": "poweropti", "Value": 1},
            {"Key": "ecotracker", "Value": 4},
            {"Key": "iometer", "Value": 6},
            {"Key": "shelly_3em", "Value": 8},
            {"Key": "shelly_3em_pro", "Value": 9},
            {"Key": "shelly_3em_pro_3ct63", "Value": 10},
        ],
    ),
    "chargePlan": (
        "v2_charge_plan",
        None,
        "mdi:calendar-clock",
        True,
        [
            {"Key": "none", "Value": "none"},
            {"Key": "time", "Value": "time"},
            {"Key": "price", "Value": "price"},
        ],
    ),
}

# field -> (translation_key, icon, writable)
V2_CONTROL_SWITCH_MAP = {
    "upsMode": ("v2_ups_mode", "mdi:power-plug-battery", True),
    # app setting "Automatische Kalibrierung" for V2 devices (shown from firmware 2.16.0)
    "autoCal": ("v2_auto_calibration", "mdi:battery-sync-outline", True),
}
# endregion

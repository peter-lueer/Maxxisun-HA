import logging
from datetime import datetime
from typing import Optional

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util


from .const import (
    API_VERSION_V2,
    CONF_API_VERSION,
    CONTROL_DIAGNOSTIC_MAP,
    DOMAIN,
    SENSOR_MAP,
    V2_BATTERY_MAP,
    V2_DIAGNOSTIC_MAP,
    V2_SENSOR_MAP,
)
from .coordinator import APICoordinator

_LOGGER = logging.getLogger(__name__)


def _ms_to_datetime(ts) -> Optional[datetime]:
    """Backend timestamp (ms since epoch) -> timezone aware datetime, None if it is not usable."""
    if not ts or isinstance(ts, bool):
        return None
    try:
        return dt_util.utc_from_timestamp(float(ts) / 1000)
    except (TypeError, ValueError, OverflowError, OSError):
        return None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    """Set up sensors from config entry using DataUpdateCoordinator."""
    data = hass.data[DOMAIN][entry.entry_id]
    if data.get(CONF_API_VERSION) == API_VERSION_V2:
        _async_setup_entry_v2(entry, data["coordinator"], async_add_entities)
        return

    # coordinator is created and refreshed in __init__.async_setup_entry
    coordinator: APICoordinator = data["coordinator"]

    device_id = (coordinator.data or {}).get("deviceId") or entry.data.get("ccu") or "unknown"
    entities = [LastUpdateSensor(coordinator, device_id)]

    # einfache Werte
    for key, (translation_key, unit, icon, force_int, stateClass, deviceClass) in SENSOR_MAP.items():
        _LOGGER.debug("Create ValueSensor %s", key)
        entities.append(
            DeviceValueSensor(
                coordinator, key, translation_key, unit, device_id, icon, force_int, stateClass, deviceClass
            )
        )

    # converter array
    for i, _ in enumerate(coordinator.data.get("convertersInfo", []) if coordinator.data else [], start=1):
        entities.append(
            DeviceArraySensor(
                coordinator,
                "converter_version",
                "convertersInfo",
                i - 1,
                "version",
                device_id,
                icon="mdi:information-outline",
                translation_placeholders={"index": str(i)},
            )
        )

    # battery array
    for i, _ in enumerate(coordinator.data.get("batteriesInfo", []) if coordinator.data else [], start=1):
        entities.append(
            DeviceArraySensor(
                coordinator,
                "battery_capacity",
                "batteriesInfo",
                i - 1,
                "batteryCapacity",
                device_id,
                unit="Wh",
                icon="mdi:battery",
                translation_placeholders={"index": str(i)},
            )
        )

    # calced Sensors
    _LOGGER.debug("Create CalcedValueSensor BatteryCharging")
    entity_BatteryCharging = DeviceCalcedValueSensor(
        coordinator,
        "BatteryCharging",
        "battery_charging",
        None,
        device_id,
        "mdi:battery-outline",
        False,
    )
    entities.append(entity_BatteryCharging)

    _LOGGER.debug("Create CalcedValueSensor PowerBattery")
    entity_PowerBattery = DeviceCalcedValueSensor(
        coordinator,
        "PowerBattery",
        "power_battery",
        "W",
        device_id,
        "mdi:battery-outline",
        True,
        SensorStateClass.MEASUREMENT,
        SensorDeviceClass.POWER,
    )
    entities.append(entity_PowerBattery)

    _LOGGER.debug("Create CalcedValueSensor BatteryCapacity")
    entity_BatteryCapacity = DeviceCalcedValueSensor(
        coordinator,
        "BatteryCapacity",
        "battery_capacity_total",
        "Wh",
        device_id,
        "mdi:battery-outline",
        True,
    )
    entities.append(entity_BatteryCapacity)

    # diagnostic config sensors
    for field, (translation_key, unit, icon, _is_writable) in CONTROL_DIAGNOSTIC_MAP.items():
        _LOGGER.debug("Create DiagnosticSensor %s", field)
        entities.append(
            DeviceConfigDiagnosticSensor(
                coordinator,
                translation_key,
                field,
                device_id,
                unit=unit,
                icon=icon,
            )
        )

    async_add_entities(entities)


def _async_setup_entry_v2(entry, coordinator, async_add_entities):
    """Create the sensors for a CCUv2 device (coordinator already refreshed in __init__)."""
    device_id = coordinator.device_name
    entities = [LastUpdateSensor(coordinator, device_id)]
    for key, (translation_key, unit, icon, force_int, state_class, device_class) in V2_SENSOR_MAP.items():
        entities.append(
            DeviceValueSensor(
                coordinator, key, translation_key, unit, device_id, icon, force_int, state_class, device_class
            )
        )
    for field, (translation_key, unit, icon, _is_writable) in V2_DIAGNOSTIC_MAP.items():
        entities.append(
            DeviceConfigDiagnosticSensor(coordinator, translation_key, field, device_id, unit=unit, icon=icon)
        )
    entities.append(V2StatusSensor(coordinator, device_id))
    async_add_entities(entities)

    # Battery sensors are added as soon as the batteries are known: the battery request is
    # non-fatal, so the list can be missing at setup, and batteries can be added later.
    known_batteries = 0

    @callback
    def _async_add_battery_entities() -> None:
        nonlocal known_batteries
        batteries = (coordinator.data or {}).get("batteries") or []
        if len(batteries) <= known_batteries:
            return
        new_entities = []
        for idx in range(known_batteries, len(batteries)):
            for key, spec in V2_BATTERY_MAP.items():
                new_entities.append(V2BatterySensor(coordinator, device_id, idx, key, spec))
            for direction in ("charge", "discharge"):
                new_entities.append(V2BatteryEnergySensor(coordinator, device_id, idx, direction))
        if known_batteries == 0:
            for key in ("capacity", "stored", "power"):
                new_entities.append(V2BatteryTotalSensor(coordinator, device_id, key))
        known_batteries = len(batteries)
        async_add_entities(new_entities)

    _async_add_battery_entities()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_battery_entities))


class _V2DeviceMixin:
    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=f"{self._device_id}",
            manufacturer="Maxxisun",
            model=f"{self._device_id}".upper(),
        )


class V2BatterySensor(_V2DeviceMixin, CoordinatorEntity, SensorEntity):
    """One value of one battery (DATA liveBttr)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, device_id, index, key, spec):
        super().__init__(coordinator)
        pos, translation_key, unit, icon, factor, state_class, device_class, diagnostic = spec
        self._device_id = device_id
        self._index = index
        self._pos = pos
        self._factor = factor
        self._attr_translation_key = translation_key
        self._attr_translation_placeholders = {"index": str(index + 1)}
        self._attr_unique_id = f"{device_id}_battery_{index + 1}_{key}"
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        if state_class is not None:
            self._attr_state_class = state_class
        if device_class is not None:
            self._attr_device_class = device_class
        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        batteries = (self.coordinator.data or {}).get("batteries") or []
        if self._index >= len(batteries) or self._pos >= len(batteries[self._index]):
            return None
        value = batteries[self._index][self._pos]
        if self._factor in (None, 1) or value is None:
            return value
        try:
            value = float(value) * self._factor
        except (TypeError, ValueError):
            return None
        return round(value, 2)


class V2BatteryEnergySensor(_V2DeviceMixin, CoordinatorEntity, RestoreSensor):
    """Charge / discharge energy of one battery in kWh.

    Riemann sum with the trapezoidal rule over the battery power samples (like HA's
    integral helper with method "trapezoidal"). The value survives restarts.
    """

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = "kWh"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_suggested_display_precision = 3

    # Do not integrate over gaps (e.g. backend outage); the next sample starts a new interval.
    MAX_GAP_SECONDS = 600

    def __init__(self, coordinator, device_id, index, direction):
        super().__init__(coordinator)
        self._device_id = device_id
        self._index = index
        # liveBttr index 3 = power in (charge), 4 = power out (discharge)
        self._pos = 3 if direction == "charge" else 4
        self._attr_translation_key = f"v2_battery_{direction}_energy"
        self._attr_translation_placeholders = {"index": str(index + 1)}
        self._attr_unique_id = f"{device_id}_battery_{index + 1}_{direction}_energy"
        self._attr_icon = "mdi:battery-arrow-up" if direction == "charge" else "mdi:battery-arrow-down"
        self._energy_kwh = 0.0
        self._last_power: Optional[float] = None
        self._last_ts = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_sensor_data()
        if last is not None and last.native_value is not None:
            try:
                self._energy_kwh = float(last.native_value)
            except (TypeError, ValueError):
                self._energy_kwh = 0.0
        self._handle_sample()

    def _handle_sample(self) -> None:
        data = self.coordinator.data or {}
        batteries = data.get("batteries") or []
        ts = data.get("batteries_ts")
        if ts is None or self._index >= len(batteries) or self._pos >= len(batteries[self._index]):
            return
        if ts == self._last_ts:
            return  # no new battery sample (cached between polls)
        try:
            power = abs(float(batteries[self._index][self._pos] or 0))
        except (TypeError, ValueError):
            return
        if self._last_ts is not None and self._last_power is not None:
            seconds = (ts - self._last_ts).total_seconds()
            # two regular samples must always be inside the allowed gap, also with a long polling interval
            max_gap = self.MAX_GAP_SECONDS
            interval = self.coordinator.update_interval
            if interval is not None:
                max_gap = max(max_gap, 2 * interval.total_seconds())
            if 0 < seconds <= max_gap:
                self._energy_kwh += (self._last_power + power) / 2 * seconds / 3600 / 1000
        self._last_power = power
        self._last_ts = ts

    def _handle_coordinator_update(self) -> None:
        self._handle_sample()
        super()._handle_coordinator_update()

    @property
    def native_value(self):
        return round(self._energy_kwh, 6)


class V2BatteryTotalSensor(_V2DeviceMixin, CoordinatorEntity, SensorEntity):
    """Sum over all batteries: capacity, stored energy, net battery power (in - out)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, device_id, key):
        super().__init__(coordinator)
        self._device_id = device_id
        self._key = key
        self._attr_unique_id = f"{device_id}_battery_total_{key}"
        if key == "power":
            self._attr_translation_key = "v2_battery_power_total"
            self._attr_native_unit_of_measurement = "W"
            self._attr_device_class = SensorDeviceClass.POWER
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_icon = "mdi:battery-charging"
        else:
            self._attr_translation_key = f"v2_battery_{key}_total"
            self._attr_native_unit_of_measurement = "Wh"
            self._attr_device_class = SensorDeviceClass.ENERGY_STORAGE
            if key == "stored":
                self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_icon = "mdi:battery-high"

    @property
    def native_value(self):
        batteries = (self.coordinator.data or {}).get("batteries") or []
        if not batteries:
            return None
        try:
            if self._key == "capacity":
                return sum(float(b[0] or 0) for b in batteries)
            if self._key == "stored":
                return sum(float(b[1] or 0) for b in batteries)
            # positive = charging, negative = discharging
            return sum(float(b[3] or 0) - float(b[4] or 0) for b in batteries)
        except (TypeError, ValueError, IndexError):
            return None


class V2StatusSensor(CoordinatorEntity, SensorEntity):
    """Status messages of the CCUv2 (STATUS_DEVICE), e.g. 'Offline Leistungsmodus'."""

    _attr_has_entity_name = True
    _attr_translation_key = "v2_status"
    _attr_icon = "mdi:message-alert-outline"

    def __init__(self, coordinator, device_id):
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_status"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=f"{self._device_id}",
            manufacturer="Maxxisun",
            model=f"{self._device_id}".upper(),
        )

    def _texts(self) -> list:
        texts = (self.coordinator.data or {}).get("status_texts")
        return texts if isinstance(texts, list) else []

    @property
    def native_value(self):
        if (self.coordinator.data or {}).get("status_texts") is None:
            return None
        headers = [str(t.get("header", "")) for t in self._texts() if isinstance(t, dict)]
        value = ", ".join(h for h in headers if h) or "OK"
        return value[:255]

    @property
    def extra_state_attributes(self):
        attrs = {"messages": self._texts()}
        ts = _ms_to_datetime((self.coordinator.data or {}).get("status_timestamp"))
        if ts is not None:
            attrs["timestamp"] = ts.isoformat()
        return attrs


class BaseDeviceSensor(CoordinatorEntity, SensorEntity):
    """Basisklasse mit Device-Zuordnung (Updates kommen vom Coordinator)."""

    def __init__(
        self,
        coordinator,
        translation_key,
        unique_id,
        device_id,
        unit=None,
        icon=None,
        stateClass=None,
        deviceClass=None,
        name=None,
        translation_placeholders=None,
    ):
        super().__init__(coordinator)
        if name is not None:
            self._attr_name = name
        if translation_key is not None:
            self._attr_translation_key = translation_key
        if translation_placeholders is not None:
            self._attr_translation_placeholders = translation_placeholders
        self._attr_unique_id = f"{device_id}_{unique_id}"
        self._attr_has_entity_name = True
        self._attr_suggested_object_id = f"{device_id}_{unique_id}".lower()
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._device_id = device_id
        if deviceClass is not None:
            self._attr_device_class = deviceClass
        if stateClass is not None:
            self._attr_state_class = stateClass
        self._state = None

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=f"{self._device_id}",
            manufacturer="Maxxisun",
            model=f"{self._device_id}".upper(),
        )


class LastUpdateSensor(BaseDeviceSensor):
    """Time of the last data sample.

    Replaces the former "last_update" attribute of every sensor: an attribute that changes on
    every poll makes the recorder store a new row per sensor and poll, even for unchanged values.
    """

    def __init__(self, coordinator, device_id):
        super().__init__(
            coordinator,
            "last_update",
            "last_update",
            device_id,
            deviceClass=SensorDeviceClass.TIMESTAMP,
        )
        self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        return _ms_to_datetime((self.coordinator.data or {}).get("date"))


class DeviceValueSensor(BaseDeviceSensor):
    """Sensor für einfache Werte."""

    def __init__(
        self,
        coordinator,
        key,
        translation_key,
        unit,
        device_id,
        icon=None,
        force_int=False,
        stateClass=None,
        deviceClass=None,
    ):
        super().__init__(coordinator, translation_key, key, device_id, unit, icon, stateClass, deviceClass)
        self._key = key
        self._force_int = force_int

    @property
    def native_value(self):
        data = self.coordinator.data
        if not data:
            return None
        value = data.get(self._key)
        if value is not None and self._force_int:
            try:
                value = int(round(float(value)))
            except (ValueError, TypeError):
                value = None
        return value

    @property
    def last_reset(self):
        """CCUv2 'today' values restart at local midnight (needed for state_class total)."""
        if self._key.startswith("today_") and getattr(self, "_attr_state_class", None) == SensorStateClass.TOTAL:
            return dt_util.start_of_local_day()
        return None

    @property
    def icon(self):
        if self._key not in ("SOC", "live_CAP"):
            return self._attr_icon
        data = self.coordinator.data or {}
        try:
            soc = float(data.get(self._key, 0) or 0)
        except (ValueError, TypeError):
            soc = 0.0
            return "mdi:battery-remove"
        d = round(soc / 10) * 10
        if d == 0:
            return "mdi:battery-outline"
        elif d == 100:
            return "mdi:battery"
        return "mdi:battery-" + str(d)


class DeviceCalcedValueSensor(BaseDeviceSensor):
    """Sensor für einfache Werte."""

    def __init__(
        self,
        coordinator,
        key,
        translation_key,
        unit,
        device_id,
        icon=None,
        force_int=True,
        stateClass=None,
        deviceClass=None,
    ):
        super().__init__(coordinator, translation_key, key, device_id, unit, icon, stateClass, deviceClass)
        self._key = key
        self._force_int = force_int

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        if self._key == "BatteryCapacity":
            array = data.get("batteriesInfo", [])
            calcCapacity = 0.0
            try:
                for index in range(len(array)):
                    capacity = float(array[index].get("batteryCapacity", 0) or 0)
                    calcCapacity += capacity
            except (ValueError, TypeError):
                calcCapacity += 0.0
            val = round(calcCapacity)
            return int(val) if self._force_int else val

        try:
            pv = float(data.get("PV_power_total", 0) or 0)
            pccu = float(data.get("Pccu", 0) or 0)
        except (ValueError, TypeError):
            pv, pccu = 0.0, 0.0
        diff = pv - pccu

        if self._key == "BatteryCharging":
            d = round(diff)
            if d == 0:
                return "Idle"
            return "Charging" if d > 0 else "Discharging"

        # Default: PowerBattery -> round to zero decimals
        val = round(diff)
        return int(val) if self._force_int else val

    @property
    def icon(self):
        data = self.coordinator.data or {}
        if self._key == "BatteryCharging" or self._key == "PowerBattery":
            try:
                pv = float(data.get("PV_power_total", 0) or 0)
                pccu = float(data.get("Pccu", 0) or 0)
            except (ValueError, TypeError):
                pv, pccu = 0.0, 0.0
            d = round(pv - pccu)
            if d == 0:
                return "mdi:battery-outline"
            return "mdi:battery-arrow-up-outline" if d > 0 else "mdi:battery-arrow-down-outline"
        elif self._key == "BatteryCapacity":
            try:
                soc = float(data.get("SOC", 0) or 0)
            except (ValueError, TypeError):
                soc = 0.0
                return "mdi:battery-remove"
            d = round(soc / 10) * 10
            if d == 0:
                return "mdi:battery-outline"
            elif d == 100:
                return "mdi:battery"
            return "mdi:battery-" + str(d)
        return self._attr_icon


class DeviceArraySensor(BaseDeviceSensor):
    """Sensor für Werte in Arrays (Converter / Battery)."""

    def __init__(
        self,
        coordinator,
        translation_key,
        array_key,
        index,
        value_key,
        device_id,
        unit=None,
        icon=None,
        translation_placeholders=None,
    ):
        super().__init__(
            coordinator,
            translation_key,
            f"{array_key}_{index}_{value_key}",
            device_id,
            unit,
            icon,
            translation_placeholders=translation_placeholders,
        )
        self._array_key = array_key
        self._index = index
        self._value_key = value_key

    @property
    def native_value(self):
        data = self.coordinator.data
        if not data:
            return None
        array = data.get(self._array_key, [])
        if len(array) > self._index:
            return array[self._index].get(self._value_key)
        return None

    @property
    def icon(self):
        if self._value_key != "batteryCapacity":
            return self._attr_icon
        data = self.coordinator.data or {}
        try:
            soc = float(data.get("SOC", 0) or 0)
        except (ValueError, TypeError):
            soc = 0.0
        d = round(soc / 10) * 10
        if d == 0:
            return "mdi:battery-outline"
        elif d == 100:
            return "mdi:battery"
        return "mdi:battery-" + str(d)


class DeviceConfigDiagnosticSensor(CoordinatorEntity, SensorEntity):
    """Diagnostic sensor bound to a config field from CONTROL_DIAGNOSTIC_MAP."""

    def __init__(
        self,
        coordinator: APICoordinator,
        translation_key: str,
        field: str,
        device_id: str,
        unit=None,
        icon=None,
    ):
        super().__init__(coordinator)
        self._attr_translation_key = translation_key
        self._field = field
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_{field}"
        self._attr_suggested_object_id = f"{device_id}_{field}".lower()
        self._attr_has_entity_name = True
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=f"{self._device_id}",
            manufacturer="Maxxisun",
            model=f"{self._device_id}".upper(),
        )

    @property
    def native_value(self):
        cfg = self.coordinator.config or {}
        if isinstance(cfg, dict) and "data" in cfg and isinstance(cfg["data"], dict):
            cfg = cfg["data"]

        if not isinstance(cfg, dict):
            return None

        value = cfg.get(self._field)
        # Backward/alternate key naming
        if value is None and self._field == "meterIp":
            value = cfg.get("meterIP")
        return value

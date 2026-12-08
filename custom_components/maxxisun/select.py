import logging
from typing import Optional

import aiohttp
from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import API_VERSION_V2, CONF_API_VERSION, CONTROL_SELECT_MAP, DOMAIN, V2_CONTROL_SELECT_MAP
from .coordinator import APICoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    """Set up select entities using the shared APICoordinator."""
    data = hass.data[DOMAIN][entry.entry_id]
    if data.get(CONF_API_VERSION) == API_VERSION_V2:
        coordinator_v2 = data["coordinator"]
        async_add_entities(
            [
                DeviceConfigSelect(
                    coordinator=coordinator_v2,
                    translation_key=translation_key,
                    field=field,
                    device_id=coordinator_v2.device_name,
                    icon=icon,
                    read_only=not bool(is_writable),
                    options=options,
                )
                for field, (translation_key, _unit, icon, is_writable, options) in V2_CONTROL_SELECT_MAP.items()
            ]
        )
        return

    # coordinator is created and refreshed in __init__.async_setup_entry
    coordinator: APICoordinator = data["coordinator"]

    device_id = coordinator.data.get("deviceId", "unknown") if coordinator.data else "unknown"

    entities: list[SelectEntity] = []
    for field, (translation_key, _unit, icon, is_writable, options) in CONTROL_SELECT_MAP.items():
        entities.append(
            DeviceConfigSelect(
                coordinator=coordinator,
                translation_key=translation_key,
                field=field,
                device_id=device_id,
                icon=icon,
                read_only=not bool(is_writable),
                options=options,
            )
        )

    async_add_entities(entities)


class DeviceConfigSelect(CoordinatorEntity, SelectEntity):
    """Select entity bound to a config field from CONTROL_SELECT_MAP."""

    def __init__(
        self,
        coordinator: APICoordinator,
        translation_key: str,
        field: str,
        device_id: str,
        icon: Optional[str],
        read_only: bool,
        options: list[dict],
    ):
        super().__init__(coordinator)
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{device_id}_{field}"
        self._attr_suggested_object_id = f"{device_id}_{field}".lower()
        self._attr_has_entity_name = True
        self._attr_icon = icon
        self._attr_entity_category = EntityCategory.CONFIG

        self._field = field
        self._device_id = device_id
        self._read_only = read_only

        # Map display label <-> stored value (int values, or strings e.g. CCUv2 chargePlan)
        self._value_by_label: dict[str, int | str] = {}
        self._label_by_value: dict[int | str, str] = {}
        for item in options or []:
            label = str(item.get("Key"))
            value = item.get("Value")
            if not isinstance(value, str):
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    continue
            self._value_by_label[label] = value
            self._label_by_value[value] = label

        self._attr_options = list(self._value_by_label.keys())

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=f"{self._device_id}",
            manufacturer="Maxxisun",
            model=f"{self._device_id}".upper(),
        )

    @property
    def current_option(self) -> Optional[str]:
        cfg = self.coordinator.config or {}
        if isinstance(cfg, dict) and "data" in cfg and isinstance(cfg["data"], dict):
            cfg = cfg["data"]

        raw_value = cfg.get(self._field) if isinstance(cfg, dict) else None
        if raw_value is None:
            return None
        if isinstance(raw_value, str) and raw_value in self._label_by_value:
            return self._label_by_value[raw_value]
        try:
            value_int = int(raw_value)
        except (TypeError, ValueError):
            return None
        return self._label_by_value.get(value_int)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.last_update_success

    async def async_select_option(self, option: str) -> None:
        if self._read_only:
            _LOGGER.warning("%s is read-only, ignoring select", self._field)
            return

        if option not in self._value_by_label:
            _LOGGER.warning("Unknown option '%s' for %s", option, self._field)
            return

        value = self._value_by_label[option]
        try:
            await self.coordinator.async_set_config_field(self._field, value)
            self.async_write_ha_state()
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.error("Failed updating %s: %s", self._field, err)

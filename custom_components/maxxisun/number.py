import logging
from typing import Optional

import aiohttp
from homeassistant.components.number import NumberEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import (
    DeviceInfo,
    EntityCategory,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import API_VERSION_V2, CONF_API_VERSION, DOMAIN, CONTROL_NUMBER_MAP, V2_CONTROL_NUMBER_MAP
from .coordinator import APICoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    """Set up number entities using the shared APICoordinator."""
    data = hass.data[DOMAIN][entry.entry_id]
    if data.get(CONF_API_VERSION) == API_VERSION_V2:
        coordinator_v2 = data["coordinator"]
        async_add_entities(
            [
                DeviceConfigNumber(
                    coordinator_v2,
                    translation_key,
                    field,
                    coordinator_v2.device_name,
                    unit=unit,
                    icon=icon,
                    read_only=not is_writable,
                    min_value=min_value,
                    max_value=max_value,
                )
                for field, (
                    translation_key,
                    unit,
                    icon,
                    is_writable,
                    min_value,
                    max_value,
                ) in V2_CONTROL_NUMBER_MAP.items()
            ]
        )
        return

    # coordinator is created and refreshed in __init__.async_setup_entry
    coordinator: APICoordinator = data["coordinator"]

    device_id = coordinator.data.get("deviceId", "unknown") if coordinator.data else "unknown"
    entities = []

    for field, (translation_key, unit, icon, is_writable) in CONTROL_NUMBER_MAP.items():
        _LOGGER.debug("Create ControlNumber %s", field)
        entities.append(
            DeviceConfigNumber(
                coordinator,
                translation_key,
                field,
                device_id,
                unit=unit,
                icon=icon,
                read_only=not is_writable,
            )
        )

    async_add_entities(entities)


class DeviceConfigNumber(CoordinatorEntity, NumberEntity):
    """Number entity bound to a config field from CONTROL_NUMBER_MAP."""

    def __init__(
        self,
        coordinator: APICoordinator,
        translation_key: str,
        field: str,
        device_id: str,
        unit: Optional[str] = None,
        icon: Optional[str] = None,
        read_only: bool = False,
        min_value: float = 0,
        max_value: float = 1000,
    ):
        super().__init__(coordinator)
        self._attr_translation_key = translation_key
        self._field = field
        self._device_id = device_id
        self._attr_has_entity_name = True
        self._attr_unique_id = f"{device_id}_{field}"
        self._attr_suggested_object_id = f"{device_id}_{field}".lower()
        self._attr_icon = icon or "mdi:numeric"
        self._attr_entity_category = EntityCategory.CONFIG
        self._attr_native_unit_of_measurement = unit
        # Reasonable bounds for numeric inputs (0-100 for percentages, 0-1000 for W, etc.)
        self._attr_native_min_value = min_value
        self._attr_native_max_value = max_value
        self._attr_native_step = 1
        self._read_only = read_only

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

        value = cfg.get(self._field) if isinstance(cfg, dict) else None
        if value is None:
            return None
        try:
            return int(round(float(value)))
        except (ValueError, TypeError):
            return None

    @property
    def read_only(self) -> bool:
        """Return True if entity is read-only."""
        return self._read_only

    async def async_set_native_value(self, value: float) -> None:
        """Update the config field via API and refresh cached config."""
        if self._read_only:
            _LOGGER.warning("%s is read-only, ignoring set attempt", self._field)
            return
        try:
            await self.coordinator.async_set_config_field(self._field, int(round(value)))
            # # await self.coordinator.async_get_config()  # refresh
            self.async_write_ha_state()
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.error("Failed updating %s: %s", self._field, err)

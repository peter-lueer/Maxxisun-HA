"""Switch entities (CCUv2 only), e.g. UPS mode."""

import logging
from typing import Any, Optional

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import API_VERSION_V2, CONF_API_VERSION, DOMAIN, V2_CONTROL_SWITCH_MAP

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    data = hass.data[DOMAIN][entry.entry_id]
    if data.get(CONF_API_VERSION) != API_VERSION_V2:
        return
    coordinator = data["coordinator"]
    device = coordinator.config or {}
    async_add_entities(
        [
            DeviceConfigSwitch(coordinator, translation_key, field, coordinator.device_name, icon, not writable)
            for field, (translation_key, icon, writable) in V2_CONTROL_SWITCH_MAP.items()
            # only offer settings the device actually reports (e.g. autoCal needs firmware >= 2.16.0)
            if field in device
        ]
    )


class DeviceConfigSwitch(CoordinatorEntity, SwitchEntity):
    """Boolean device setting."""

    def __init__(
        self, coordinator, translation_key: str, field: str, device_id: str, icon: Optional[str], read_only: bool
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

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=f"{self._device_id}",
            manufacturer="Maxxisun",
            model=f"{self._device_id}".upper(),
        )

    @property
    def is_on(self) -> Optional[bool]:
        cfg = self.coordinator.config or {}
        value = cfg.get(self._field) if isinstance(cfg, dict) else None
        return None if value is None else bool(value)

    async def _set(self, value: bool) -> None:
        if self._read_only:
            _LOGGER.warning("%s is read-only, ignoring", self._field)
            return
        await self.coordinator.async_set_config_field(self._field, value)
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)

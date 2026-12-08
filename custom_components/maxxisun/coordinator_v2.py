"""DataUpdateCoordinator for the CCUv2 command API."""

from __future__ import annotations

import asyncio
import copy
import logging
from datetime import timedelta
from typing import Any, Optional

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api_v2 import MaxxiApiError, MaxxiApiV2, MaxxiAuthError, find_device
from .const import V2_LIVE_INDEX, V2_TODAY_INDEX

_LOGGER = logging.getLogger(__name__)

# The app refreshes "today" every 60 s and the user/device object on page enter.
# To keep the load on the backend low only the live values are fetched on every poll;
# everything else is cached and refreshed less often.
TODAY_REFRESH = timedelta(seconds=60)
BATTERY_REFRESH = timedelta(seconds=60)
STATUS_REFRESH = timedelta(minutes=2)
USER_REFRESH = timedelta(minutes=5)


class APICoordinatorV2(DataUpdateCoordinator):
    """Polls live/today data and the device settings of one CCUv2 device."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: MaxxiApiV2,
        device_name: str,
        api_poll_interval: int,
    ):
        self._entry = entry
        self.api = api
        self.device_name = device_name
        # device settings object as delivered by GET_USER (user.devices[i])
        self.config: Optional[dict] = None
        self._today: dict[str, Any] = {}
        self._last_today = None
        self._last_user = None
        self._batteries: Optional[list] = None
        self._batteries_ts = None
        self._last_batteries = None
        self._status: dict[str, Any] = {}
        self._last_status = None
        # serializes setting changes (read-modify-write of the whole device object)
        self._write_lock = asyncio.Lock()

        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name="Maxxisun CCUv2 Coordinator",
            update_interval=timedelta(seconds=api_poll_interval),
        )

    async def _refresh_user(self) -> None:
        user = await self.api.get_user()
        device = find_device(user, self.device_name)
        if device is None:
            raise UpdateFailed(f"Device {self.device_name} not found in account")
        self.config = device
        self._last_user = dt_util.utcnow()

    async def _refresh_today(self) -> None:
        start = dt_util.start_of_local_day()
        end = start + timedelta(days=1)
        values = await self.api.get_today(self.device_name, int(start.timestamp() * 1000), int(end.timestamp() * 1000))
        if values and len(values) == len(V2_TODAY_INDEX):
            self._today = {f"today_{k}": values[i] for k, i in V2_TODAY_INDEX.items()}
        self._last_today = dt_util.utcnow()

    async def _refresh_status(self) -> None:
        try:
            status = await self.api.get_status(self.device_name)
        except MaxxiAuthError:
            raise
        except MaxxiApiError as err:
            _LOGGER.debug("Status data failed: %s", err)
            return
        if isinstance(status, dict):
            entry = status.get(self.device_name, status)
            texts = entry.get("texts") if isinstance(entry, dict) else None
            if isinstance(texts, list):
                self._status = {"status_texts": texts, "status_timestamp": entry.get("timestamp")}

    async def _async_update_data(self) -> dict:
        now = dt_util.utcnow()
        try:
            if self.config is None or self._last_user is None or now - self._last_user >= USER_REFRESH:
                await self._refresh_user()

            live = await self.api.get_live(self.device_name)
            data: dict[str, Any] = {}
            if live and len(live) == len(V2_LIVE_INDEX):
                data = {f"live_{k}": live[i] for k, i in V2_LIVE_INDEX.items()}
            else:
                _LOGGER.debug("No valid live data for %s: %s", self.device_name, live)

            if self._last_today is None or now - self._last_today >= TODAY_REFRESH:
                try:
                    await self._refresh_today()
                except MaxxiAuthError:
                    raise
                except MaxxiApiError as err:
                    _LOGGER.debug("Today data failed: %s", err)
            data.update(self._today)

            # DATA liveBttr: per battery values (non-fatal, cached)
            if self._last_batteries is None or now - self._last_batteries >= BATTERY_REFRESH:
                try:
                    self._batteries = await self.api.get_batteries(self.device_name)
                    self._batteries_ts = now
                except MaxxiAuthError:
                    raise
                except MaxxiApiError as err:
                    _LOGGER.debug("Battery data failed: %s", err)
                self._last_batteries = now
            if self._batteries is not None:
                data["batteries"] = self._batteries
                # time of the battery sample, used by the energy (integral) sensors
                data["batteries_ts"] = self._batteries_ts

            # STATUS_DEVICE: {deviceName: {"texts": [{"header", "info"}], "timestamp"}} (non-fatal, cached)
            if self._last_status is None or now - self._last_status >= STATUS_REFRESH:
                await self._refresh_status()
                self._last_status = now
            data.update(self._status)

            data["deviceId"] = self.device_name
            data["date"] = int(now.timestamp() * 1000)
            return data
        except MaxxiAuthError as err:
            raise ConfigEntryAuthFailed("CCUv2 token invalid, please re-authenticate") from err
        except MaxxiApiError as err:
            raise UpdateFailed(str(err)) from err

    async def async_set_config_field(self, field: str, value: Any) -> Optional[dict]:
        """Change one setting. The app sends the full device object via UPDATE_DEVICE."""
        # One write at a time, and always based on the current device object: the cached one
        # can be minutes old, sending it back would undo changes made in the app meanwhile.
        async with self._write_lock:
            try:
                await self._refresh_user()
                device = copy.deepcopy(self.config)
                device[field] = value
                _LOGGER.debug("UPDATE_DEVICE %s: %s=%s", self.device_name, field, value)
                user = await self.api.update_device(device)
            except MaxxiAuthError as err:
                self._entry.async_start_reauth(self.hass)
                raise HomeAssistantError("CCUv2 token invalid, please re-authenticate") from err
            except MaxxiApiError as err:
                raise HomeAssistantError(f"Updating {field} failed: {err}") from err

            updated = find_device(user, self.device_name) if user else None
            if updated is not None:
                self.config = updated
            else:
                self.config = device
            self._last_user = dt_util.utcnow()
        self.async_update_listeners()
        return self.config

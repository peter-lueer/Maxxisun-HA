import asyncio
import logging
import time
from datetime import timedelta

import aiohttp
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import API_BASE_URL, CONTROL_NUMBER_MAP, CONTROL_SELECT_MAP, CONTROL_DIAGNOSTIC_MAP

# The aiohttp default is 5 minutes, far longer than the polling interval.
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0"


# After a failed re-login wait before the next attempt (doubled on every further failure).
RELOGIN_BACKOFF_MIN = 60
RELOGIN_BACKOFF_MAX = 3600


class AuthExpired(Exception):
    """HTTP 401/403 from the v1 API."""


_LOGGER = logging.getLogger(__name__)


class APICoordinator(DataUpdateCoordinator):
    """Koordiniert API-Zugriffe: Device-Daten und Config-GET/PUT."""

    def __init__(
        self,
        hass,
        session,
        token,
        api_poll_interval: int,
        ignoreSSL: bool = False,
        config_entry=None,
    ):
        self._session = session
        self._token = token
        self._entry = config_entry
        self.config = None
        self._device_id = None
        # When ignoreSSL=True, disable certificate verification for aiohttp requests
        # by passing ssl=False to calls. Otherwise, leave default verification behavior.
        self._ssl = False if ignoreSSL else None
        # serializes config writes (read-modify-write of the whole config object)
        self._write_lock = asyncio.Lock()
        self._relogin_delay = 0
        self._relogin_blocked_until = 0.0

        _LOGGER.debug("API Coordinator initialized: api_poll_interval=%s", api_poll_interval)

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name="Maxxisun API Coordinator",
            update_interval=timedelta(seconds=api_poll_interval),
        )

    async def _async_relogin(self) -> bool:
        """Get a new JWT with the stored email + CCU id (v1 login needs no code)."""
        if self._entry is None:
            return False
        email = self._entry.data.get("email")
        ccu = self._entry.data.get("ccu")
        if not email or not ccu:
            return False
        try:
            async with self._session.post(
                f"{API_BASE_URL}/api/authentication/log-in",
                json={"email": email, "ccu": ccu},
                headers={"user-agent": USER_AGENT, "Accept": "application/json, text/plain, */*"},
                ssl=self._ssl,
                timeout=REQUEST_TIMEOUT,
            ) as resp:
                if resp.status not in (200, 202):
                    return False
                token = (await resp.json()).get("jwt")
        except (aiohttp.ClientError, TimeoutError):
            return False
        if not token:
            return False
        _LOGGER.info("Maxxisun v1 token renewed")
        self._token = token
        self.hass.config_entries.async_update_entry(self._entry, data={**self._entry.data, "token": token})
        return True

    def _headers(self, with_body: bool = False) -> dict:
        headers = {
            "user-agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Authorization": f"Bearer {self._token}",
        }
        if with_body:
            headers["Content-Type"] = "application/json"
        return headers

    def _relogin_failed(self) -> None:
        """Block further re-logins for a while so a rejected login is not repeated on every poll."""
        self._relogin_delay = min(max(self._relogin_delay * 2, RELOGIN_BACKOFF_MIN), RELOGIN_BACKOFF_MAX)
        self._relogin_blocked_until = time.monotonic() + self._relogin_delay
        _LOGGER.warning("Maxxisun v1 re-login failed, next attempt in %s s", self._relogin_delay)

    def _relogin_succeeded(self) -> None:
        self._relogin_delay = 0
        self._relogin_blocked_until = 0.0

    async def _async_relogin_throttled(self) -> bool:
        """Re-login unless a previous failure is still in its backoff period."""
        if time.monotonic() < self._relogin_blocked_until:
            return False
        if not await self._async_relogin():
            self._relogin_failed()
            return False
        return True

    async def _async_with_relogin(self, func):
        """Run func(); on HTTP 401/403 log in again once and retry. Raises AuthExpired if that does not help."""
        try:
            return await func()
        except AuthExpired:
            if not await self._async_relogin_throttled():
                raise
        try:
            result = await func()
        except AuthExpired:
            # fresh token rejected as well -> back off instead of logging in again on every call
            self._relogin_failed()
            raise
        self._relogin_succeeded()
        return result

    async def _async_update_data(self):
        """Ruft periodisch Device-Daten und Config von der REST-API ab (mit einmaliger Neuanmeldung bei 401)."""
        try:
            return await self._async_with_relogin(self._async_fetch)
        except AuthExpired as err:
            raise UpdateFailed("Authentication failed (token expired, re-login not possible)") from err

    async def _async_fetch(self):
        _LOGGER.debug("Requesting data from Maxxisun API")
        headers = self._headers()

        try:
            # Fetch device telemetry
            url_device = f"{API_BASE_URL}/api/device/last"
            async with self._session.get(url_device, headers=headers, ssl=self._ssl, timeout=REQUEST_TIMEOUT) as resp:
                if resp.status in (401, 403):
                    raise AuthExpired
                if resp.status not in (200, 202):
                    raise UpdateFailed(f"HTTP {resp.status}")
                data = await resp.json()
                self._device_id = data.get("deviceId", self._device_id)

            # Fetch device config (for number entities)
            url_config = f"{API_BASE_URL}/api/device/config"
            async with self._session.get(url_config, headers=headers, ssl=self._ssl, timeout=REQUEST_TIMEOUT) as resp:
                if resp.status not in (200, 202):
                    _LOGGER.warning("Config fetch failed with status %s", resp.status)
                else:
                    self.config = await self._normalize_config_response(resp)

            return data
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailed(f"API request error: {err}") from err

    async def async_set_config_field(self, field: str, value):
        """Aktualisiert einzelnes Config-Feld via PUT (mit einmaliger Neuanmeldung bei 401)."""
        # One write at a time: the whole config object is read, changed and sent back.
        async with self._write_lock:
            try:
                return await self._async_with_relogin(lambda: self._async_put_config_field(field, value))
            except AuthExpired as err:
                raise HomeAssistantError(f"Updating {field} failed: authentication failed") from err
            except (aiohttp.ClientError, TimeoutError) as err:
                raise HomeAssistantError(f"Updating {field} failed: {err}") from err

    async def _async_put_config_field(self, field: str, value):
        url = f"{API_BASE_URL}/api/device/config"
        # Read the current config right before writing so settings changed elsewhere
        # (app) since the last poll are not written back with their old values.
        await self._async_load_config()

        # Build payload with all known control fields and the updated value
        control_keys = (
            set(CONTROL_NUMBER_MAP.keys()) | set(CONTROL_SELECT_MAP.keys()) | set(CONTROL_DIAGNOSTIC_MAP.keys())
        )
        current = self.config or {}
        if isinstance(current, dict) and "data" in current and isinstance(current.get("data"), dict):
            current = current["data"]

        merged = {k: v for k, v in current.items() if k in control_keys}
        merged[field] = value

        device_id = current.get("deviceId") if isinstance(current, dict) else None
        if not device_id:
            device_id = self._device_id
        if device_id:
            merged["deviceId"] = device_id

        _LOGGER.debug("Updating device config field %s=%s with merged payload", field, value)
        async with self._session.put(
            url, headers=self._headers(with_body=True), json=merged, ssl=self._ssl, timeout=REQUEST_TIMEOUT
        ) as resp:
            if resp.status in (401, 403):
                raise AuthExpired
            if resp.status not in (200, 202):
                raise HomeAssistantError(f"Updating {field} failed: HTTP {resp.status}")
            self.config = await self._normalize_config_response(resp, fallback_device_id=device_id)
        self.async_update_listeners()
        return self.config

    async def _async_load_config(self):
        """Fetch the current config; keep the cached one if the backend returns nothing usable."""
        url_config = f"{API_BASE_URL}/api/device/config"
        async with self._session.get(
            url_config, headers=self._headers(), ssl=self._ssl, timeout=REQUEST_TIMEOUT
        ) as resp:
            if resp.status in (401, 403):
                raise AuthExpired
            if resp.status not in (200, 202):
                raise HomeAssistantError(f"Reading the device config failed: HTTP {resp.status}")
            config = await self._normalize_config_response(resp)
        if config is not None:
            self.config = config

    async def _normalize_config_response(self, resp, fallback_device_id=None):
        """Normalize config response into a flat dict with deviceId if available."""
        raw = await resp.json()
        cfg = raw.get("data") if isinstance(raw, dict) and "data" in raw else raw
        if isinstance(cfg, dict):
            if self._device_id and not cfg.get("deviceId"):
                cfg["deviceId"] = self._device_id
            if fallback_device_id and not cfg.get("deviceId"):
                cfg["deviceId"] = fallback_device_id
            return cfg
        return None

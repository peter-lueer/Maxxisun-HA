"""Client for the Maxxisun CCUv2 backend (command based API used by the Maxxicharge app).

All information in this module was derived from the Maxxicharge Android app (v1.5.0):
every request is a POST to the API root URL. The command is passed in the ``cmd`` header,
the session token in the ``token`` header and the payload as JSON body. Every response is
JSON with an ``error`` field (0 = success) and optionally ``token``, ``data`` and ``user``.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional
from collections.abc import Callable

import aiohttp

from .const import (
    API_V2_APP_VERSION,
    API_V2_BASE_URL,
    API_V2_KEY,
    API_V2_LOGIN_PROTOCOL_VERSION,
    API_V2_PLATFORM,
)

_LOGGER = logging.getLogger(__name__)

# Error codes as used by the app (RequestService / UserService)
ERR_OK = 0
ERR_UNKNOWN = 1
ERR_ALREADY_EXISTS = 3
ERR_NOT_FOUND = 4
ERR_DEVICE_TAKEN = 7
ERR_8 = 8
ERR_MAX_LOGINS = 90
ERR_TOKEN_INVALID = 91

# requestType values for cmd "DATA"
REQ_LIVE = "live"
REQ_LIVE_BATTERIES = "liveBttr"
REQ_LIVE_CONSUMPTION = "liveCons"
REQ_LIVE_TEMPERATURE = "liveTemp"
REQ_LIVE_CCU_POWER = "liveCCUPower"
REQ_TODAY = "today"
REQ_HISTORY = "history"

# protocol versions ("v") as sent by the app
LIVE_DATA_PROTOCOL_VERSION = 3
TODAY_DATA_PROTOCOL_VERSION = 3


class MaxxiApiError(Exception):
    """Generic API error."""

    def __init__(self, message: str, code: Optional[int] = None):
        super().__init__(message)
        self.code = code


class MaxxiAuthError(MaxxiApiError):
    """Token invalid / expired (error 91)."""


class MaxxiApiV2:
    """Minimal async client for the CCUv2 command API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token: str = "",
        ignore_ssl: bool = False,
        token_updated_cb: Optional[Callable[[str], None]] = None,
    ):
        self._session = session
        self.token = token or ""
        self._ssl = False if ignore_ssl else None
        self._token_updated_cb = token_updated_cb

    def _headers(self, cmd: str) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json, text/plain, */*",
            "api": API_V2_KEY,
            "token": self.token or "",
            "app-version": API_V2_APP_VERSION,
            "platform": API_V2_PLATFORM,
            "cmd": cmd,
        }

    async def request(self, cmd: str, payload: Any = None, raise_on_error: bool = True) -> dict:
        """Send a command and return the decoded response dict."""
        body = json.dumps(payload if payload is not None else {})
        _LOGGER.debug("CCUv2 request cmd=%s", cmd)
        try:
            async with self._session.post(
                API_V2_BASE_URL,
                headers=self._headers(cmd),
                data=body,
                ssl=self._ssl,
                timeout=aiohttp.ClientTimeout(total=50),
            ) as resp:
                if resp.status != 200:
                    raise MaxxiApiError(f"HTTP {resp.status} for cmd {cmd}")
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MaxxiApiError(f"Connection error for cmd {cmd}: {err}") from err

        if not isinstance(data, dict):
            raise MaxxiApiError(f"Unexpected response for cmd {cmd}: {data!r}")

        # The backend may hand out a new token with any response -> keep it.
        new_token = data.get("token")
        if isinstance(new_token, str) and new_token and new_token != self.token:
            _LOGGER.debug("CCUv2 token updated by backend (cmd=%s)", cmd)
            self.token = new_token
            if self._token_updated_cb:
                self._token_updated_cb(new_token)

        code = data.get("error")
        if code == ERR_TOKEN_INVALID:
            raise MaxxiAuthError("Token invalid", code)
        if raise_on_error and code != ERR_OK:
            raise MaxxiApiError(f"cmd {cmd} returned error {code}", code)
        return data

    # ---- authentication -------------------------------------------------

    async def login(self, email: str) -> int:
        """Step 1: request a confirmation code by email. Returns the error code (0 = ok).

        The token header must be sent empty for LOGIN, otherwise the backend answers error 2.
        """
        self.token = ""
        data = await self.request(
            "LOGIN",
            {"email": email, "lpv": API_V2_LOGIN_PROTOCOL_VERSION},
            raise_on_error=False,
        )
        return data.get("error", ERR_UNKNOWN)

    async def confirm(self, code: str, clear_tokens: bool = False) -> dict:
        """Step 2: confirm the emailed code. Returns the full response (contains user)."""
        data = await self.request(
            "CONFIRM",
            {"code": code, "clearTokens": clear_tokens, "lpv": API_V2_LOGIN_PROTOCOL_VERSION},
            raise_on_error=False,
        )
        return data

    async def resend_code(self) -> None:
        await self.request("RESEND", {}, raise_on_error=False)

    # ---- data -------------------------------------------------------------

    async def get_user(self) -> dict:
        data = await self.request("GET_USER", {})
        return data.get("user") or {}

    async def get_live(self, device_name: str) -> Optional[list]:
        data = await self.request(
            "DATA",
            {"deviceName": device_name, "requestType": REQ_LIVE, "v": LIVE_DATA_PROTOCOL_VERSION},
        )
        values = data.get("data")
        return values if isinstance(values, list) else None

    async def get_today(self, device_name: str, min_ts: int, max_ts: int) -> Optional[list]:
        data = await self.request(
            "DATA",
            {
                "deviceName": device_name,
                "requestType": REQ_TODAY,
                "minTimestamp": min_ts,
                "maxTimestamp": max_ts,
                "v": TODAY_DATA_PROTOCOL_VERSION,
            },
        )
        values = data.get("data")
        return values if isinstance(values, list) else None

    async def get_batteries(self, device_name: str) -> list:
        """Per battery: [capacity Wh, stored Wh, SoC %, power in W, power out W, voltage mV, ?, sw version]."""
        data = await self.request("DATA", {"deviceName": device_name, "requestType": REQ_LIVE_BATTERIES, "v": 1})
        values = data.get("data")
        if isinstance(values, dict):  # cluster: {ccuId: [[...], ...]}
            # only fall back to the first entry if this device is not listed at all;
            # an empty list for this device must not be replaced by another CCU's batteries
            values = values[device_name] if device_name in values else next(iter(values.values()), [])
        return [b for b in values if isinstance(b, list)] if isinstance(values, list) else []

    async def get_status(self, device_name: str) -> Any:
        data = await self.request("STATUS_DEVICE", {"name": device_name}, raise_on_error=False)
        return data.get("data") if data.get("error") == ERR_OK else None

    async def update_device(self, device: dict) -> dict:
        """Write device settings. The app always sends the complete device object."""
        data = await self.request("UPDATE_DEVICE", device)
        return data.get("user") or {}


def find_device(user: dict, name: str) -> Optional[dict]:
    """Find a device (also inside clusters / subDevices) by name in a user object."""
    for dev in user.get("devices") or []:
        if dev.get("name") == name:
            return dev
        for sub in dev.get("subDevices") or []:
            if sub.get("name") == name:
                return sub
    return None

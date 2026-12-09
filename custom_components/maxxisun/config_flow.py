import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import aiohttp

from .api_v2 import (
    ERR_MAX_LOGINS,
    ERR_NOT_FOUND,
    ERR_OK,
    MaxxiApiError,
    MaxxiApiV2,
    find_device,
)
from .const import (
    API_BASE_URL,
    API_VERSION_V1,
    API_VERSION_V2,
    CONF_API_VERSION,
    CONF_DEVICE_NAME,
    CONF_DEVICE_TYPE,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
)
from .coordinator import REQUEST_TIMEOUT

_LOGGER = logging.getLogger(__name__)

DATA_SCHEMA = vol.Schema(
    {
        vol.Required("email"): str,
        vol.Required("ccu"): str,
        vol.Required("API_POLL_INTERVAL", default=DEFAULT_POLL_INTERVAL): vol.All(
            vol.Coerce(int), vol.Range(min=5, max=600)
        ),
        vol.Required("ignoreSSL"): bool,
    }
)

DATA_SCHEMA_V2 = vol.Schema(
    {
        vol.Required("email"): str,
        vol.Required("API_POLL_INTERVAL", default=DEFAULT_POLL_INTERVAL): vol.All(
            vol.Coerce(int), vol.Range(min=5, max=600)
        ),
        vol.Required("ignoreSSL", default=False): bool,
    }
)

CONFIRM_SCHEMA_V2 = vol.Schema(
    {
        vol.Required("code"): str,
        vol.Required("clear_tokens", default=False): bool,
    }
)


class RestConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> "MaxxisunOptionsFlow":
        return MaxxisunOptionsFlow()

    def __init__(self) -> None:
        self._v2_input: dict[str, Any] = {}
        self._v2_api: MaxxiApiV2 | None = None
        self._v2_devices: list[dict] = []
        self._v2_token: str = ""
        self._reauth_entry: config_entries.ConfigEntry | None = None

    async def async_step_user(self, user_input=None):
        """Let the user choose between the CCUv1 and the CCUv2 API."""
        return self.async_show_menu(step_id="user", menu_options=["v1", "v2"])

    # ------------------------------------------------------------------ CCUv1

    async def async_step_v1(self, user_input=None):
        if user_input is not None:
            session = async_get_clientsession(self.hass)
            login_url = f"{API_BASE_URL}/api/authentication/log-in"
            headers = {
                "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
                "Accept": "application/json, text/plain, */*",
                "Accept-Encoding": "gzip, deflate, br, zstd",
                "Content-Type": "application/json",
            }

            try:
                ssL = False if user_input["ignoreSSL"] else None
                async with session.post(
                    login_url,
                    json={"email": user_input["email"], "ccu": user_input["ccu"]},
                    headers=headers,
                    ssl=ssL,
                    timeout=REQUEST_TIMEOUT,
                ) as resp:
                    if resp.status not in (200, 202):
                        return self.async_show_form(
                            step_id="v1",
                            data_schema=DATA_SCHEMA,
                            errors={"base": "auth_failed"},
                        )
                    data = await resp.json()
                    token = data.get("jwt")
                    if not token:
                        return self.async_show_form(
                            step_id="v1",
                            data_schema=DATA_SCHEMA,
                            errors={"base": "no_token"},
                        )
            except (aiohttp.ClientError, TimeoutError):
                return self.async_show_form(
                    step_id="v1",
                    data_schema=DATA_SCHEMA,
                    errors={"base": "cannot_connect"},
                )

            await self.async_set_unique_id(f"v1_{user_input['ccu'].strip().lower()}")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=f"{user_input['ccu']}",
                data={
                    CONF_API_VERSION: API_VERSION_V1,
                    "email": user_input["email"],
                    "ccu": user_input["ccu"],
                    "API_POLL_INTERVAL": user_input["API_POLL_INTERVAL"],
                    "token": token,
                    "ignoreSSL": user_input["ignoreSSL"],
                },
            )

        return self.async_show_form(step_id="v1", data_schema=DATA_SCHEMA)

    # ------------------------------------------------------------------ CCUv2

    async def async_step_v2(self, user_input=None):
        """CCUv2 step 1: email -> backend sends a confirmation code by email."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._v2_input = dict(user_input)
            self._v2_api = MaxxiApiV2(async_get_clientsession(self.hass), ignore_ssl=bool(user_input.get("ignoreSSL")))
            try:
                code = await self._v2_api.login(user_input["email"])
            except MaxxiApiError as err:
                _LOGGER.warning("CCUv2 login failed: %s", err)
                errors["base"] = "cannot_connect"
            else:
                if code == ERR_OK:
                    return await self.async_step_v2_confirm()
                errors["base"] = "user_not_found" if code == ERR_NOT_FOUND else "auth_failed"

        if errors and self._reauth_entry is not None:
            # Re-authentication must stay on the account of the entry: show the error on the
            # re-auth dialog (retry) instead of the setup form with an editable email address.
            return self._show_reauth_form(errors)

        return self.async_show_form(
            step_id="v2",
            data_schema=self.add_suggested_values_to_schema(DATA_SCHEMA_V2, self._v2_input or user_input or {}),
            errors=errors,
        )

    async def async_step_v2_confirm(self, user_input=None):
        """CCUv2 step 2: enter the code from the email."""
        errors: dict[str, str] = {}
        if user_input is not None and self._v2_api is not None:
            try:
                resp = await self._v2_api.confirm(
                    user_input["code"].strip(), clear_tokens=bool(user_input.get("clear_tokens"))
                )
            except MaxxiApiError as err:
                _LOGGER.warning("CCUv2 confirm failed: %s", err)
                errors["base"] = "cannot_connect"
            else:
                code = resp.get("error")
                if code == ERR_OK and resp.get("confirmed"):
                    self._v2_token = self._v2_api.token
                    user = resp.get("user") or {}
                    if not user.get("devices"):
                        try:
                            user = await self._v2_api.get_user()
                        except MaxxiApiError:
                            user = {}
                    # Only CCUv2 devices (type 2 / "ccu2-..."). A CCUv1 on the same account
                    # returns empty DATA lists via this API and keeps using the v1 flow.
                    self._v2_devices = [
                        d
                        for d in user.get("devices") or []
                        if d.get("type") == 2 or str(d.get("name", "")).lower().startswith("ccu2-")
                    ]
                    if self._reauth_entry is not None:
                        # Never store a token that does not belong to the account of this device.
                        # (If the device list could not be read, the check is skipped.)
                        device_name = self._reauth_entry.data.get(CONF_DEVICE_NAME)
                        if user.get("devices") and find_device(user, device_name) is None:
                            return self.async_abort(reason="reauth_device_not_found")
                        return self.async_update_reload_and_abort(
                            self._reauth_entry,
                            data={**self._reauth_entry.data, "token": self._v2_token},
                        )
                    if not self._v2_devices:
                        return self.async_abort(reason="no_devices")
                    if len(self._v2_devices) == 1:
                        return await self._v2_create_entry(self._v2_devices[0])
                    return await self.async_step_v2_device()
                errors["base"] = "max_logins" if code == ERR_MAX_LOGINS else "invalid_code"

        return self.async_show_form(
            step_id="v2_confirm",
            data_schema=CONFIRM_SCHEMA_V2,
            errors=errors,
            description_placeholders={"email": self._v2_input.get("email", "")},
        )

    async def async_step_v2_device(self, user_input=None):
        """CCUv2 step 3: choose the device if the account has several."""
        names = [d.get("name") for d in self._v2_devices if d.get("name")]
        if user_input is not None:
            device = next(d for d in self._v2_devices if d.get("name") == user_input[CONF_DEVICE_NAME])
            return await self._v2_create_entry(device)
        return self.async_show_form(
            step_id="v2_device",
            data_schema=vol.Schema({vol.Required(CONF_DEVICE_NAME): vol.In(names)}),
        )

    async def _v2_create_entry(self, device: dict):
        name = device.get("name")
        await self.async_set_unique_id(f"v2_{name}")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=name,
            data={
                CONF_API_VERSION: API_VERSION_V2,
                "email": self._v2_input["email"],
                "API_POLL_INTERVAL": self._v2_input["API_POLL_INTERVAL"],
                "ignoreSSL": bool(self._v2_input.get("ignoreSSL")),
                "token": self._v2_token,
                CONF_DEVICE_NAME: name,
                CONF_DEVICE_TYPE: device.get("type"),
            },
        )

    # ------------------------------------------------------------------ reauth (CCUv2)

    async def async_step_reauth(self, entry_data):
        self._reauth_entry = self._get_reauth_entry()
        if entry_data.get(CONF_API_VERSION) != API_VERSION_V2:
            return self.async_abort(reason="reauth_not_supported")
        return await self.async_step_reauth_confirm()

    def _show_reauth_form(self, errors: dict[str, str] | None = None):
        return self.async_show_form(
            step_id="reauth_confirm",
            errors=errors,
            description_placeholders={"email": self._reauth_entry.data.get("email", "")},
        )

    async def async_step_reauth_confirm(self, user_input=None):
        if user_input is None:
            return self._show_reauth_form()
        data = self._reauth_entry.data
        return await self.async_step_v2(
            {
                "email": data["email"],
                "API_POLL_INTERVAL": data.get("API_POLL_INTERVAL", DEFAULT_POLL_INTERVAL),
                "ignoreSSL": bool(data.get("ignoreSSL")),
            }
        )


class MaxxisunOptionsFlow(config_entries.OptionsFlow):
    """Change polling interval and SSL handling without setting the integration up again."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        entry = self.config_entry
        current_interval = entry.options.get(
            "API_POLL_INTERVAL", entry.data.get("API_POLL_INTERVAL", DEFAULT_POLL_INTERVAL)
        )
        current_ssl = entry.options.get("ignoreSSL", entry.data.get("ignoreSSL", False))
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required("API_POLL_INTERVAL", default=current_interval): vol.All(
                        vol.Coerce(int), vol.Range(min=5, max=600)
                    ),
                    vol.Required("ignoreSSL", default=bool(current_ssl)): bool,
                }
            ),
        )

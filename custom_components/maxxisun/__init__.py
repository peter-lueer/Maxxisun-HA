from homeassistant.core import HomeAssistant, callback
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    API_VERSION_V1,
    API_VERSION_V2,
    CONF_API_VERSION,
    CONF_DEVICE_NAME,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
)

PLATFORMS_V1 = ["sensor", "number", "select"]
PLATFORMS_V2 = ["sensor", "number", "select", "switch"]


def _platforms(entry: ConfigEntry) -> list[str]:
    return PLATFORMS_V2 if entry.data.get(CONF_API_VERSION, API_VERSION_V1) == API_VERSION_V2 else PLATFORMS_V1


def get_option(entry: ConfigEntry, key: str, default=None):
    """Options (set in the options dialog) win over the values from the initial setup."""
    if key in entry.options:
        return entry.options[key]
    return entry.data.get(key, default)


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload only when the options changed (token updates also trigger this listener)."""
    stored = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    if stored.get("options") != dict(entry.options):
        await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry):
    hass.data.setdefault(DOMAIN, {})
    api_version = entry.data.get(CONF_API_VERSION, API_VERSION_V1)
    poll_interval = int(get_option(entry, "API_POLL_INTERVAL", DEFAULT_POLL_INTERVAL))
    ignore_ssl = bool(get_option(entry, "ignoreSSL", False))
    hass.data[DOMAIN][entry.entry_id] = {
        "email": entry.data.get("email"),
        "ccu": entry.data.get("ccu"),
        "token": entry.data.get("token"),
        "API_POLL_INTERVAL": poll_interval,
        "ignoreSSL": ignore_ssl,
        CONF_API_VERSION: api_version,
        "options": dict(entry.options),
    }
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    if api_version != API_VERSION_V2:
        from .coordinator import APICoordinator

        coordinator_v1 = APICoordinator(
            hass=hass,
            session=async_get_clientsession(hass),
            token=entry.data.get("token"),
            api_poll_interval=poll_interval,
            ignoreSSL=ignore_ssl,
            config_entry=entry,
        )
        await coordinator_v1.async_config_entry_first_refresh()
        hass.data[DOMAIN][entry.entry_id]["coordinator"] = coordinator_v1
    else:
        from .api_v2 import MaxxiApiV2
        from .coordinator_v2 import APICoordinatorV2

        @callback
        def _store_token(token: str) -> None:
            hass.config_entries.async_update_entry(entry, data={**entry.data, "token": token})

        api = MaxxiApiV2(
            async_get_clientsession(hass),
            token=entry.data.get("token", ""),
            ignore_ssl=ignore_ssl,
            token_updated_cb=_store_token,
        )
        coordinator = APICoordinatorV2(
            hass,
            entry,
            api,
            entry.data[CONF_DEVICE_NAME],
            poll_interval,
        )
        await coordinator.async_config_entry_first_refresh()
        hass.data[DOMAIN][entry.entry_id]["coordinator"] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, _platforms(entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry):
    unload_ok = await hass.config_entries.async_unload_platforms(entry, _platforms(entry))
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok

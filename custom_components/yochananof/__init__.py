"""The Yochananof integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import YochananofAPI
from .const import CONF_TOKEN, CONF_TOKEN_TYPE, TOKEN_TYPE_LOYALTY
from .coordinator import YochananofCoordinator

PLATFORMS: list[Platform] = [Platform.TODO]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Yochananof from a config entry."""
    api = YochananofAPI(
        session=async_get_clientsession(hass),
        token=entry.data[CONF_TOKEN],
        token_type=entry.data.get(CONF_TOKEN_TYPE, TOKEN_TYPE_LOYALTY),
    )
    coordinator = YochananofCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

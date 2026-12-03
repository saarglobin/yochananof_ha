"""DataUpdateCoordinator for the Yochananof integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ShoppingListItem, YochananofAPI, YochananofAuthError, YochananofError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class YochananofCoordinator(DataUpdateCoordinator[list[ShoppingListItem]]):
    """Coordinator to poll Yochananof's shopping list."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        api: YochananofAPI,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.api = api

    async def _async_update_data(self) -> list[ShoppingListItem]:
        """Fetch the latest shopping list items from Yochananof."""
        try:
            return await self.api.async_get_shopping_list()
        except YochananofAuthError as err:
            raise ConfigEntryAuthFailed(f"Authentication failed: {err}") from err
        except YochananofError as err:
            raise UpdateFailed(f"Error fetching Yochananof shopping list: {err}") from err

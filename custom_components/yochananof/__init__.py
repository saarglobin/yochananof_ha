"""The Yochananof integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import YochananofAPI, YochananofAuthError, YochananofError
from .const import CONF_TOKEN, CONF_TOKEN_TYPE, DOMAIN, TOKEN_TYPE_LOYALTY
from .coordinator import YochananofCoordinator
from .frontend import async_register_frontend

PLATFORMS: list[Platform] = [Platform.TODO]

SERVICE_SEARCH_PRODUCTS = "search_products"
SERVICE_ADD_ITEM = "add_item"
SERVICE_UPDATE_ITEM = "update_item"
SERVICE_SYNC_LIST = "sync_list"

SCHEMA_SEARCH_PRODUCTS = vol.Schema(
    {
        vol.Required("query"): cv.string,
        vol.Optional("limit", default=10): vol.All(vol.Coerce(int), vol.Range(min=1, max=25)),
    }
)

SCHEMA_ADD_ITEM = vol.Schema(
    {
        vol.Optional("sku"): cv.string,
        vol.Optional("name"): cv.string,
        vol.Optional("quantity", default=1): vol.All(vol.Coerce(float), vol.Range(min=0.01)),
        vol.Optional("note"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)

SCHEMA_UPDATE_ITEM = vol.Schema(
    {
        vol.Required("item_id"): cv.string,
        vol.Optional("quantity"): vol.All(vol.Coerce(float), vol.Range(min=0)),
        vol.Optional("name"): cv.string,
        vol.Optional("note"): cv.string,
        vol.Optional("entry_id"): cv.string,
    }
)

SCHEMA_SYNC_LIST = vol.Schema(
    {
        vol.Required("source_entry_id"): cv.string,
        vol.Required("target_entry_id"): cv.string,
        vol.Optional("mode", default="replace"): vol.In(["replace", "merge"]),
    }
)


def _get_target_coordinator(
    hass: HomeAssistant, entry_id: str | None
) -> YochananofCoordinator:
    """Resolve the loaded YochananofCoordinator for a service call."""
    loaded_entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    if not loaded_entries:
        raise ServiceValidationError("No Yochananof integration is currently loaded")

    if entry_id is not None:
        for entry in loaded_entries:
            if entry.entry_id == entry_id:
                return entry.runtime_data
        raise ServiceValidationError(f"Yochananof config entry '{entry_id}' not found")

    if len(loaded_entries) > 1:
        raise ServiceValidationError(
            "Multiple Yochananof accounts are configured; specify 'entry_id'"
        )
    return loaded_entries[0].runtime_data


def _async_register_services(hass: HomeAssistant) -> None:
    """Register domain services once."""
    if not hass.services.has_service(DOMAIN, SERVICE_SEARCH_PRODUCTS):

        async def handle_search_products(call: ServiceCall) -> ServiceResponse:
            query = call.data["query"].strip()
            if not query:
                raise ServiceValidationError("Search query cannot be empty")
            limit = call.data["limit"]
            api = YochananofAPI(async_get_clientsession(hass))
            try:
                products = await api.async_search_products(query, limit=limit)
            except YochananofError as err:
                raise HomeAssistantError(str(err)) from err
            return {"products": products}

        hass.services.async_register(
            DOMAIN,
            SERVICE_SEARCH_PRODUCTS,
            handle_search_products,
            schema=SCHEMA_SEARCH_PRODUCTS,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_ADD_ITEM):

        async def handle_add_item(call: ServiceCall) -> ServiceResponse:
            sku = (call.data.get("sku") or "").strip() or None
            name = (call.data.get("name") or "").strip() or None
            if not sku and not name:
                raise ServiceValidationError("Provide at least 'sku' or 'name'")

            coordinator = _get_target_coordinator(hass, call.data.get("entry_id"))
            try:
                updated = await coordinator.api.async_add_item(
                    name=name,
                    quantity=call.data["quantity"],
                    note=call.data.get("note"),
                    sku=sku,
                )
            except YochananofAuthError as err:
                coordinator.config_entry.async_start_reauth(hass)
                raise HomeAssistantError(str(err)) from err
            except YochananofError as err:
                raise HomeAssistantError(str(err)) from err

            coordinator.async_set_updated_data(updated)
            return {"items": [item.to_dict() for item in updated]}

        hass.services.async_register(
            DOMAIN,
            SERVICE_ADD_ITEM,
            handle_add_item,
            schema=SCHEMA_ADD_ITEM,
            supports_response=SupportsResponse.OPTIONAL,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_UPDATE_ITEM):

        async def handle_update_item(call: ServiceCall) -> ServiceResponse:
            item_id = call.data["item_id"].strip()
            quantity = call.data.get("quantity")
            coordinator = _get_target_coordinator(hass, call.data.get("entry_id"))
            try:
                if quantity is not None and quantity <= 0:
                    updated = await coordinator.api.async_delete_items({item_id})
                else:
                    updated = await coordinator.api.async_update_item(
                        item_id=item_id,
                        name=call.data.get("name"),
                        quantity=quantity,
                        note=call.data.get("note"),
                    )
            except YochananofAuthError as err:
                coordinator.config_entry.async_start_reauth(hass)
                raise HomeAssistantError(str(err)) from err
            except YochananofError as err:
                raise HomeAssistantError(str(err)) from err

            coordinator.async_set_updated_data(updated)
            return {"items": [item.to_dict() for item in updated]}

        hass.services.async_register(
            DOMAIN,
            SERVICE_UPDATE_ITEM,
            handle_update_item,
            schema=SCHEMA_UPDATE_ITEM,
            supports_response=SupportsResponse.OPTIONAL,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SYNC_LIST):

        async def handle_sync_list(call: ServiceCall) -> ServiceResponse:
            source_id = call.data["source_entry_id"].strip()
            target_id = call.data["target_entry_id"].strip()
            if source_id == target_id:
                raise ServiceValidationError("Source and target accounts must be different")

            source_coordinator = _get_target_coordinator(hass, source_id)
            target_coordinator = _get_target_coordinator(hass, target_id)
            mode = call.data["mode"]

            try:
                source_items = await source_coordinator.api.async_get_shopping_list()
            except YochananofAuthError as err:
                source_coordinator.config_entry.async_start_reauth(hass)
                raise HomeAssistantError(str(err)) from err
            except YochananofError as err:
                raise HomeAssistantError(str(err)) from err

            source_coordinator.async_set_updated_data(source_items)

            try:
                updated = await target_coordinator.api.async_sync_from(
                    source_items, mode=mode
                )
            except YochananofAuthError as err:
                target_coordinator.config_entry.async_start_reauth(hass)
                raise HomeAssistantError(str(err)) from err
            except YochananofError as err:
                raise HomeAssistantError(str(err)) from err

            target_coordinator.async_set_updated_data(updated)
            return {"items": [item.to_dict() for item in updated]}

        hass.services.async_register(
            DOMAIN,
            SERVICE_SYNC_LIST,
            handle_sync_list,
            schema=SCHEMA_SYNC_LIST,
            supports_response=SupportsResponse.OPTIONAL,
        )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Yochananof from a config entry."""
    await async_register_frontend(hass)

    api = YochananofAPI(
        session=async_get_clientsession(hass),
        token=entry.data[CONF_TOKEN],
        token_type=entry.data.get(CONF_TOKEN_TYPE, TOKEN_TYPE_LOYALTY),
    )
    coordinator = YochananofCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    _async_register_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    remaining = [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.entry_id != entry.entry_id and e.state is ConfigEntryState.LOADED
    ]
    if unload_ok and not remaining:
        hass.services.async_remove(DOMAIN, SERVICE_SEARCH_PRODUCTS)
        hass.services.async_remove(DOMAIN, SERVICE_ADD_ITEM)
        hass.services.async_remove(DOMAIN, SERVICE_UPDATE_ITEM)
        hass.services.async_remove(DOMAIN, SERVICE_SYNC_LIST)
    return unload_ok

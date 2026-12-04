"""To-do list platform for the Yochananof integration."""

from __future__ import annotations

import re

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import YochananofAuthError, YochananofError
from .const import CONF_PHONE, DOMAIN
from .coordinator import YochananofCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Yochananof shopping list entity from a config entry."""
    coordinator: YochananofCoordinator = entry.runtime_data
    async_add_entities([YochananofShoppingListEntity(coordinator, entry)])


_BARCODE_RE = re.compile(r"^\d{6,14}$")


class YochananofShoppingListEntity(
    CoordinatorEntity[YochananofCoordinator], TodoListEntity
):
    """Home Assistant To-do list backed by Yochananof's Smart Cart shopping list."""

    _attr_has_entity_name = True
    _attr_name = "Shopping list"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.MOVE_TODO_ITEM
        | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
    )

    def __init__(
        self,
        coordinator: YochananofCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        phone = entry.data[CONF_PHONE]
        self._attr_unique_id = f"{entry.entry_id}_shopping_list"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, phone)},
            name=entry.title or "Yochananof",
            manufacturer="Yochananof",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def todo_items(self) -> list[TodoItem] | None:
        """Return the shopping list items as Home Assistant TodoItems."""
        if self.coordinator.data is None:
            return None
        return [
            TodoItem(
                uid=item.id,
                summary=item.name,
                status=TodoItemStatus.NEEDS_ACTION,
                description=item.note,
            )
            for item in self.coordinator.data
        ]

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Expose rich shopping list metadata (SKU, quantity, image, price) and account info."""
        items = self.coordinator.data or []
        return {
            "items": [item.to_dict() for item in items],
            "yochananof_entry_id": self._entry.entry_id,
            "yochananof_phone": self._entry.data.get(CONF_PHONE),
            "yochananof_account_name": self._entry.title,
        }

    def _handle_api_error(self, err: YochananofError) -> None:
        """Trigger reauth if needed and raise HomeAssistantError."""
        if isinstance(err, YochananofAuthError):
            self.coordinator.config_entry.async_start_reauth(self.hass)
        raise HomeAssistantError(str(err)) from err

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Add an item to Yochananof's shopping list (auto-resolves numeric barcodes)."""
        summary = (item.summary or "").strip()
        if not summary:
            return
        try:
            if _BARCODE_RE.match(summary):
                updated = await self.coordinator.api.async_add_item(
                    sku=summary,
                    note=item.description,
                )
            else:
                updated = await self.coordinator.api.async_add_item(
                    name=summary,
                    note=item.description,
                )
        except YochananofError as err:
            self._handle_api_error(err)
        self.coordinator.async_set_updated_data(updated)

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Update an item, or remove it if marked completed."""
        if not item.uid:
            return
        try:
            if item.status == TodoItemStatus.COMPLETED:
                updated = await self.coordinator.api.async_delete_items({item.uid})
            else:
                updated = await self.coordinator.api.async_update_item(
                    item_id=item.uid,
                    name=item.summary,
                    note=item.description,
                )
        except YochananofError as err:
            self._handle_api_error(err)
        self.coordinator.async_set_updated_data(updated)

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Delete items from Yochananof's shopping list."""
        try:
            updated = await self.coordinator.api.async_delete_items(set(uids))
        except YochananofError as err:
            self._handle_api_error(err)
        self.coordinator.async_set_updated_data(updated)

    async def async_move_todo_item(
        self, uid: str, previous_uid: str | None = None
    ) -> None:
        """Reorder an item in Yochananof's shopping list."""
        try:
            updated = await self.coordinator.api.async_move_item(uid, previous_uid)
        except YochananofError as err:
            self._handle_api_error(err)
        self.coordinator.async_set_updated_data(updated)

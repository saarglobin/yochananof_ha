"""Tests for the Yochananof config flow and todo entity."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.components.todo import TodoItemStatus
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
import pytest

from custom_components.yochananof.api import YochananofAuthError
from custom_components.yochananof.const import (
    CONF_PHONE,
    CONF_TOKEN,
    CONF_TOKEN_TYPE,
    DOMAIN,
    TOKEN_TYPE_LOYALTY,
)


async def test_config_flow_success(hass: HomeAssistant, mock_api) -> None:
    """Test full 2-step SMS OTP setup flow."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PHONE: "050-123-4567"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "otp"
    mock_api.async_send_otp.assert_awaited_once_with("0501234567")

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"otp": "123456"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Yochananof (0501234567)"
    assert result["data"] == {
        CONF_PHONE: "0501234567",
        CONF_TOKEN: "tok_abc",
        CONF_TOKEN_TYPE: TOKEN_TYPE_LOYALTY,
    }


async def test_config_flow_invalid_otp(hass: HomeAssistant, mock_api) -> None:
    """Test invalid OTP displays an error on the OTP form."""
    mock_api.async_verify_otp.side_effect = YochananofAuthError("Invalid OTP")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PHONE: "0501234567"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"otp": "000000"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "otp"
    assert result["errors"] == {"base": "invalid_auth"}


async def test_todo_entity_crud(hass: HomeAssistant, mock_api) -> None:
    """Test reading, adding, completing, and deleting todo items."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PHONE: "0501234567"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"otp": "123456"}
    )
    await hass.async_block_till_done()

    state = hass.states.get("todo.yochananof_shopping_list")
    assert state is not None
    assert state.state == "2"

    await hass.services.async_call(
        "todo",
        "add_item",
        {"entity_id": "todo.yochananof_shopping_list", "item": "לחם"},
        blocking=True,
    )
    mock_api.async_add_item.assert_awaited_once_with(name="לחם", note=None)
    assert hass.states.get("todo.yochananof_shopping_list").state == "3"

    await hass.services.async_call(
        "todo",
        "update_item",
        {
            "entity_id": "todo.yochananof_shopping_list",
            "item": "1",
            "status": TodoItemStatus.COMPLETED,
        },
        blocking=True,
    )
    mock_api.async_delete_items.assert_awaited_once_with({"1"})
    assert hass.states.get("todo.yochananof_shopping_list").state == "1"


async def test_services_search_and_add_by_sku(hass: HomeAssistant, mock_api) -> None:
    """Test yochananof.search_products and yochananof.add_item services + barcode todo."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PHONE: "0501234567"}
    )
    await hass.config_entries.flow.async_configure(result["flow_id"], {"otp": "123456"})
    await hass.async_block_till_done()

    search_resp = await hass.services.async_call(
        DOMAIN,
        "search_products",
        {"query": "במבה", "limit": 5},
        blocking=True,
        return_response=True,
    )
    assert search_resp["products"][0]["sku"] == "7290000066318"
    mock_api.async_search_products.assert_awaited_once_with("במבה", limit=5)

    add_resp = await hass.services.async_call(
        DOMAIN,
        "add_item",
        {"sku": "7290000066318", "quantity": 2},
        blocking=True,
        return_response=True,
    )
    mock_api.async_add_item.assert_awaited_with(
        name=None, quantity=2.0, note=None, sku="7290000066318"
    )
    assert len(add_resp["items"]) == 3

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "add_item", {}, blocking=True)

    await hass.services.async_call(
        "todo",
        "add_item",
        {"entity_id": "todo.yochananof_shopping_list", "item": "7290000066318"},
        blocking=True,
    )
    mock_api.async_add_item.assert_awaited_with(sku="7290000066318", note=None)

    state = hass.states.get("todo.yochananof_shopping_list")
    assert "items" in state.attributes
    assert state.attributes["items"][0]["sku"] == "7290000066318"

    await hass.services.async_call(
        DOMAIN,
        "update_item",
        {"item_id": "1", "quantity": 3},
        blocking=True,
    )
    mock_api.async_update_item.assert_awaited_once_with(
        item_id="1", name=None, quantity=3.0, note=None
    )

    await hass.services.async_call(
        DOMAIN,
        "update_item",
        {"item_id": "1", "quantity": 0},
        blocking=True,
    )
    mock_api.async_delete_items.assert_awaited_once_with({"1"})

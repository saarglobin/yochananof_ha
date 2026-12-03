"""Tests for the Yochananof config flow and todo entity."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.components.todo import TodoItemStatus
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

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

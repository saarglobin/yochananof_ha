"""Shared pytest fixtures for Yochananof tests."""

from unittest.mock import AsyncMock, patch

import pytest

from custom_components.yochananof.api import ShoppingListItem

API_PATH = "custom_components.yochananof.api.YochananofAPI"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in Home Assistant test harness."""
    yield


@pytest.fixture
def mock_api():
    """Patch YochananofAPI across config flow and integration setup."""
    items = [
        ShoppingListItem(id="1", name="במבה", quantity=1.0, position=0, sku="7290000066318"),
        ShoppingListItem(id="2", name="חלב", quantity=1.0, position=1, note="3%"),
    ]
    with (
        patch("custom_components.yochananof.YochananofAPI") as mock_init_cls,
        patch("custom_components.yochananof.config_flow.YochananofAPI") as mock_flow_cls,
    ):
        instance = mock_init_cls.return_value
        mock_flow_cls.return_value = instance
        instance.async_send_otp = AsyncMock(return_value="2026-12-03T23:10:00+00:00")
        instance.async_verify_otp = AsyncMock(return_value=("tok_abc", "loyalty"))
        instance.async_get_shopping_list = AsyncMock(return_value=list(items))
        instance.async_add_item = AsyncMock(
            return_value=[*items, ShoppingListItem(id="3", name="לחם", position=2)]
        )
        instance.async_update_item = AsyncMock(return_value=list(items))
        instance.async_delete_items = AsyncMock(return_value=[items[1]])
        instance.async_move_item = AsyncMock(return_value=[items[1], items[0]])
        instance.async_sync_from = AsyncMock(return_value=list(items))
        instance.async_search_products = AsyncMock(
            return_value=[
                {
                    "sku": "7290000066318",
                    "name": "במבה קלאסי 80 ג'",
                    "brand": "במבה",
                    "item_unit": "יח'",
                    "image_url": "https://api.yochananof.co.il/img/bamba.jpg",
                    "price": 5.9,
                    "regular_price": 6.9,
                    "stock_status": "IN_STOCK",
                }
            ]
        )
        yield instance

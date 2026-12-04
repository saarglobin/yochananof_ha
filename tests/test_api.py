"""Tests for the Yochananof GraphQL API client."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.yochananof.api import (
    ShoppingListItem,
    YochananofAPI,
    YochananofAuthError,
    YochananofError,
)
from custom_components.yochananof.const import TOKEN_TYPE_CUSTOMER, TOKEN_TYPE_LOYALTY


def _make_session(responses: list[dict]) -> MagicMock:
    """Create a mock aiohttp.ClientSession returning queued JSON payloads."""
    session = MagicMock()
    queue = iter(responses)

    def _post(*args, **kwargs):
        resp_body = next(queue)
        resp = MagicMock()
        resp.status = 200
        resp.json = AsyncMock(return_value=resp_body)
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=None)
        return cm

    session.post = MagicMock(side_effect=_post)
    return session


SAMPLE_ITEMS = [
    {
        "id": "31546",
        "name": "במבה קלאסי 80 ג'",
        "note": None,
        "position": 0,
        "quantity": 1,
        "sku": "7290000066318",
        "product": {"name": "במבה קלאסי 80 ג'", "sku": "7290000066318"},
    },
    {
        "id": "31547",
        "name": "גבינה לבנה 5%",
        "note": "תנובה",
        "position": 1,
        "quantity": 2,
        "sku": "7290002824640",
        "product": {"name": "גבינה לבנה 5%", "sku": "7290002824640"},
    },
]


async def test_send_otp_success() -> None:
    session = _make_session(
        [
            {
                "data": {
                    "sendGenericLoyaltyOtp": {
                        "success": True,
                        "error": None,
                        "nextSendAllowedAt": "2026-12-03T23:09:33+00:00",
                    }
                }
            }
        ]
    )
    api = YochananofAPI(session)
    res = await api.async_send_otp("0501234567")
    assert res == "2026-12-03T23:09:33+00:00"


async def test_send_otp_failure() -> None:
    session = _make_session(
        [
            {
                "data": {
                    "sendGenericLoyaltyOtp": {
                        "success": False,
                        "error": "Rate limited",
                    }
                }
            }
        ]
    )
    api = YochananofAPI(session)
    with pytest.raises(YochananofError, match="Rate limited"):
        await api.async_send_otp("0501234567")


async def test_verify_otp_loyalty_token() -> None:
    session = _make_session(
        [
            {
                "data": {
                    "verifyGenericLoyaltyOtp": {
                        "success": True,
                        "error": None,
                        "result": {"loyaltyToken": "tok_loyalty_123"},
                    }
                }
            }
        ]
    )
    api = YochananofAPI(session)
    token, token_type = await api.async_verify_otp("0501234567", "123456")
    assert token == "tok_loyalty_123"
    assert token_type == TOKEN_TYPE_LOYALTY


async def test_verify_otp_customer_token() -> None:
    session = _make_session(
        [
            {
                "data": {
                    "verifyGenericLoyaltyOtp": {
                        "success": True,
                        "error": None,
                        "result": {
                            "isLoyaltyMember": True,
                            "customerToken": {"token": "tok_cust_456"},
                        },
                    }
                }
            }
        ]
    )
    api = YochananofAPI(session)
    token, token_type = await api.async_verify_otp("0501234567", "123456")
    assert token == "tok_cust_456"
    assert token_type == TOKEN_TYPE_CUSTOMER


async def test_verify_otp_invalid() -> None:
    session = _make_session(
        [
            {
                "data": {
                    "verifyGenericLoyaltyOtp": {
                        "success": False,
                        "error": "Invalid OTP",
                        "result": None,
                    }
                }
            }
        ]
    )
    api = YochananofAPI(session)
    with pytest.raises(YochananofAuthError, match="Invalid OTP"):
        await api.async_verify_otp("0501234567", "000000")


async def test_get_shopping_list_loyalty() -> None:
    session = _make_session(
        [{"data": {"loyaltyGuest": {"shoppingList": {"items": SAMPLE_ITEMS}}}}]
    )
    api = YochananofAPI(session, token="tok_123", token_type=TOKEN_TYPE_LOYALTY)
    items = await api.async_get_shopping_list()
    assert len(items) == 2
    assert items[0] == ShoppingListItem(
        id="31546",
        name="במבה קלאסי 80 ג'",
        quantity=1.0,
        position=0,
        note=None,
        sku="7290000066318",
    )
    assert items[1].note == "תנובה"


async def test_add_item_preserves_existing_and_appends() -> None:
    new_item = {
        "id": "31548",
        "name": "חלב 3%",
        "note": None,
        "position": 2,
        "quantity": 1,
        "sku": None,
        "product": None,
    }
    session = _make_session(
        [
            {"data": {"loyaltyGuest": {"shoppingList": {"items": SAMPLE_ITEMS}}}},
            {"data": {"updateLoyaltyShoppingList": {"items": [*SAMPLE_ITEMS, new_item]}}},
        ]
    )
    api = YochananofAPI(session, token="tok_123")
    result = await api.async_add_item("חלב 3%")
    assert len(result) == 3
    assert result[2].name == "חלב 3%"

    mutation_call = session.post.call_args_list[1]
    sent_items = mutation_call.kwargs["json"]["variables"]["items"]
    assert sent_items == [
        {"id": "31546", "position": 0},
        {"id": "31547", "position": 1},
        {"name": "חלב 3%", "quantity": 1.0, "position": 2},
    ]


async def test_delete_items_sends_zero_quantity() -> None:
    session = _make_session(
        [
            {
                "data": {
                    "updateLoyaltyShoppingList": {
                        "items": [{**SAMPLE_ITEMS[1], "position": 0}]
                    }
                }
            },
        ]
    )
    api = YochananofAPI(session, token="tok_123")
    result = await api.async_delete_items({"31546"})
    assert [i.id for i in result] == ["31547"]

    sent_items = session.post.call_args_list[0].kwargs["json"]["variables"]["items"]
    assert sent_items == [{"id": "31546", "quantity": 0}]


async def test_move_item_to_top() -> None:
    session = _make_session(
        [
            {"data": {"loyaltyGuest": {"shoppingList": {"items": SAMPLE_ITEMS}}}},
            {
                "data": {
                    "updateLoyaltyShoppingList": {
                        "items": [
                            {**SAMPLE_ITEMS[1], "position": 0},
                            {**SAMPLE_ITEMS[0], "position": 1},
                        ]
                    }
                }
            },
        ]
    )
    api = YochananofAPI(session, token="tok_123")
    result = await api.async_move_item("31547", previous_id=None)
    assert [i.id for i in result] == ["31547", "31546"]

    sent_items = session.post.call_args_list[1].kwargs["json"]["variables"]["items"]
    assert sent_items == [
        {"id": "31547", "position": 0},
        {"id": "31546", "position": 1},
    ]


async def test_add_item_by_sku_resolves_name() -> None:
    new_item = {
        "id": "31549",
        "name": "חלב 3%",
        "note": None,
        "position": 2,
        "quantity": 2,
        "sku": "7290000042442",
        "product": {"name": "חלב 3%", "sku": "7290000042442"},
    }
    session = _make_session(
        [
            {"data": {"product": {"name": "חלב 3%", "sku": "7290000042442"}}},
            {"data": {"loyaltyGuest": {"shoppingList": {"items": SAMPLE_ITEMS}}}},
            {"data": {"updateLoyaltyShoppingList": {"items": [*SAMPLE_ITEMS, new_item]}}},
        ]
    )
    api = YochananofAPI(session, token="tok_123")
    result = await api.async_add_item(sku="7290000042442", quantity=2)
    assert len(result) == 3

    sent_items = session.post.call_args_list[2].kwargs["json"]["variables"]["items"]
    assert sent_items[2] == {
        "name": "חלב 3%",
        "quantity": 2,
        "position": 2,
        "sku": "7290000042442",
    }


async def test_add_item_duplicate_sku_increments_quantity() -> None:
    session = _make_session(
        [
            {"data": {"loyaltyGuest": {"shoppingList": {"items": SAMPLE_ITEMS}}}},
            {
                "data": {
                    "updateLoyaltyShoppingList": {
                        "items": [{**SAMPLE_ITEMS[0], "quantity": 3}, SAMPLE_ITEMS[1]]
                    }
                }
            },
        ]
    )
    api = YochananofAPI(session, token="tok_123")
    result = await api.async_add_item(name="במבה קלאסי 80 ג'", sku="7290000066318", quantity=2)
    assert result[0].quantity == 3.0

    sent_items = session.post.call_args_list[1].kwargs["json"]["variables"]["items"]
    assert sent_items == [
        {"id": "31546", "position": 0, "quantity": 3.0},
        {"id": "31547", "position": 1},
    ]


async def test_search_products_normalizes_fields() -> None:
    session = _make_session(
        [
            {
                "data": {
                    "productSearchWithoutFilters": {
                        "products": [
                            {
                                "name": "במבה קלאסי 80 ג'",
                                "sku": "7290000066318",
                                "brand": "במבה",
                                "item_unit": "יח'",
                                "stock_status": "IN_STOCK",
                                "small_image": {"url": "https://example.com/bamba.jpg"},
                                "price_range": {
                                    "maximum_price": {
                                        "final_price": {"value": 5.9},
                                        "regular_price": {"value": 6.9},
                                    }
                                },
                            }
                        ]
                    }
                }
            }
        ]
    )
    api = YochananofAPI(session)
    products = await api.async_search_products("במבה", limit=5)
    assert products == [
        {
            "sku": "7290000066318",
            "name": "במבה קלאסי 80 ג'",
            "brand": "במבה",
            "item_unit": "יח'",
            "image_url": "https://example.com/bamba.jpg",
            "price": 5.9,
            "regular_price": 6.9,
            "stock_status": "IN_STOCK",
        }
    ]


async def test_sync_from_replace_and_merge() -> None:
    source_items = [
        ShoppingListItem(id="10", name="במבה קלאסי 80 ג'", quantity=3.0, position=0, sku="7290000066318"),
        ShoppingListItem(id="11", name="חלב 3%", quantity=1.0, position=1, sku=None),
    ]
    # Replace mode: matches 31546 by SKU (updates qty->3), adds חלב 3%, deletes 31547 (qty=0)
    session = _make_session(
        [
            {"data": {"loyaltyGuest": {"shoppingList": {"items": SAMPLE_ITEMS}}}},
            {"data": {"updateLoyaltyShoppingList": {"items": [SAMPLE_ITEMS[0]]}}},
        ]
    )
    api = YochananofAPI(session, token="tok_target")
    await api.async_sync_from(source_items, mode="replace")
    sent = session.post.call_args_list[1].kwargs["json"]["variables"]["items"]
    assert sent == [
        {"id": "31546", "quantity": 3.0, "position": 0},
        {"name": "חלב 3%", "quantity": 1.0, "position": 1},
        {"id": "31547", "quantity": 0},
    ]

    # Merge mode: keeps 31547 (does not send quantity=0)
    session_merge = _make_session(
        [
            {"data": {"loyaltyGuest": {"shoppingList": {"items": SAMPLE_ITEMS}}}},
            {"data": {"updateLoyaltyShoppingList": {"items": SAMPLE_ITEMS}}},
        ]
    )
    api_merge = YochananofAPI(session_merge, token="tok_target")
    await api_merge.async_sync_from(source_items, mode="merge")
    sent_merge = session_merge.post.call_args_list[1].kwargs["json"]["variables"]["items"]
    assert sent_merge == [
        {"id": "31546", "quantity": 3.0, "position": 0},
        {"name": "חלב 3%", "quantity": 1.0, "position": 1},
    ]

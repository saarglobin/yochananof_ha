"""GraphQL API client for Yochananof."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import aiohttp

from .const import GRAPHQL_URL, TOKEN_TYPE_CUSTOMER, TOKEN_TYPE_LOYALTY

_PRODUCT_FIELDS = """
name
sku
brand
item_unit
stock_status
small_image {
  url
}
price_range {
  maximum_price {
    final_price {
      value
    }
    regular_price {
      value
    }
  }
}
"""

_SHOPPING_LIST_ITEM_FIELDS = f"""
id
name
note
position
quantity
sku
product {{
  {_PRODUCT_FIELDS}
}}
"""

_MUTATION_SEND_OTP = """
mutation SendGenericOtp($phone: String!) {
  sendGenericLoyaltyOtp(phone: $phone) {
    success
    error
    nextSendAllowedAt
  }
}
"""

_MUTATION_VERIFY_OTP = """
mutation VerifyGenericOtp($phone: String!, $otp: String!) {
  verifyGenericLoyaltyOtp(phone: $phone, otp: $otp) {
    success
    error
    isTooManyAttempts
    isPasswordExpired
    result {
      __typename
      ... on GenericLoyaltyOtpResultLoyaltyMemberExists {
        loyaltyToken
      }
      ... on GenericLoyaltyOtpResultCustomerExists {
        isLoyaltyMember
        customerToken {
          token
        }
      }
    }
  }
}
"""

_QUERY_LOYALTY_SHOPPING_LIST = f"""
query GetLoyaltyShoppingList($token: String!) {{
  loyaltyGuest(token: $token) {{
    shoppingList {{
      items {{
        {_SHOPPING_LIST_ITEM_FIELDS}
      }}
    }}
  }}
}}
"""

_QUERY_CUSTOMER_SHOPPING_LIST = f"""
query GetCustomerShoppingList {{
  customer {{
    loyalty {{
      shoppingList {{
        items {{
          {_SHOPPING_LIST_ITEM_FIELDS}
        }}
      }}
    }}
  }}
}}
"""

_MUTATION_UPDATE_SHOPPING_LIST = f"""
mutation UpdateLoyaltyShoppingList(
  $items: [UpdateLoyaltyShoppingListInput!]!
  $token: String
) {{
  updateLoyaltyShoppingList(items: $items, loyaltyToken: $token) {{
    items {{
      {_SHOPPING_LIST_ITEM_FIELDS}
    }}
  }}
}}
"""

_QUERY_SEARCH_PRODUCTS = f"""
query ProductSearchWithoutFilters($search: String!) {{
  productSearchWithoutFilters(search: $search) {{
    products {{
      {_PRODUCT_FIELDS}
    }}
  }}
}}
"""

_QUERY_PRODUCT_BY_SKU = f"""
query ProductItem($sku: String!) {{
  product(sku: $sku) {{
    {_PRODUCT_FIELDS}
  }}
}}
"""


class YochananofError(Exception):
    """Base exception for Yochananof API errors."""


class YochananofAuthError(YochananofError):
    """Authentication or authorization error."""


class YochananofConnectionError(YochananofError):
    """Network or HTTP connectivity error."""


def _parse_product(product: dict[str, Any]) -> dict[str, Any]:
    """Normalize a Magento ProductInterface dict into a flat dict."""
    price_max = (product.get("price_range") or {}).get("maximum_price") or {}
    final_price = (price_max.get("final_price") or {}).get("value")
    regular_price = (price_max.get("regular_price") or {}).get("value")
    image_url = (product.get("small_image") or {}).get("url")
    return {
        "sku": product.get("sku"),
        "name": product.get("name"),
        "brand": product.get("brand"),
        "item_unit": product.get("item_unit"),
        "image_url": image_url,
        "price": final_price,
        "regular_price": regular_price,
        "stock_status": product.get("stock_status"),
    }


@dataclass
class ShoppingListItem:
    """Representation of an item in Yochananof's shopping list."""

    id: str
    name: str
    quantity: float = 1.0
    position: int = 0
    note: str | None = None
    sku: str | None = None
    brand: str | None = None
    image_url: str | None = None
    price: float | None = None
    item_unit: str | None = None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> ShoppingListItem:
        """Create a ShoppingListItem from a GraphQL response dict."""
        raw_product = data.get("product") or {}
        parsed_product = _parse_product(raw_product) if raw_product else {}
        name = data.get("name") or parsed_product.get("name") or data.get("sku") or ""
        return cls(
            id=str(data["id"]),
            name=name,
            quantity=float(data.get("quantity", 1.0)),
            position=int(data.get("position", 0)),
            note=data.get("note") or None,
            sku=data.get("sku") or None,
            brand=parsed_product.get("brand"),
            image_url=parsed_product.get("image_url"),
            price=parsed_product.get("price"),
            item_unit=parsed_product.get("item_unit"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-friendly dict for service responses."""
        return {
            "id": self.id,
            "name": self.name,
            "quantity": self.quantity,
            "position": self.position,
            "note": self.note,
            "sku": self.sku,
            "brand": self.brand,
            "image_url": self.image_url,
            "price": self.price,
            "item_unit": self.item_unit,
        }


def _is_auth_error(errors: list[dict[str, Any]]) -> bool:
    """Check whether GraphQL errors indicate an expired or invalid token."""
    for err in errors:
        category = (err.get("extensions") or {}).get("category", "")
        msg = (err.get("message") or "").lower()
        if category == "graphql-authorization" or any(
            kw in msg
            for kw in (
                "unauthorized",
                "authorization",
                "invalid token",
                "token is invalid",
                "token expired",
                "not authorized",
                "isn't authorized",
            )
        ):
            return True
    return False


class YochananofAPI:
    """Async GraphQL client for Yochananof."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token: str | None = None,
        token_type: str = TOKEN_TYPE_LOYALTY,
    ) -> None:
        self._session = session
        self._token = token
        self._token_type = token_type

    async def _graphql(
        self,
        query: str,
        variables: dict[str, Any] | None = None,
        operation_name: str | None = None,
        use_bearer: bool = False,
    ) -> dict[str, Any]:
        """Execute a GraphQL request against Yochananof's API."""
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Origin": "https://yochananof.co.il",
            "Referer": "https://yochananof.co.il/",
        }
        if use_bearer and self._token:
            headers["Authorization"] = f"Bearer {self._token}"

        payload: dict[str, Any] = {"query": query}
        if variables is not None:
            payload["variables"] = variables
        if operation_name is not None:
            payload["operationName"] = operation_name

        try:
            async with self._session.post(
                GRAPHQL_URL,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp:
                if resp.status in (401, 403):
                    raise YochananofAuthError(f"HTTP {resp.status} unauthorized")
                if resp.status >= 400:
                    raise YochananofConnectionError(f"HTTP {resp.status} from Yochananof")
                body = await resp.json()
        except (YochananofError,):
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise YochananofConnectionError(f"Connection error: {err}") from err
        except ValueError as err:
            raise YochananofError(f"Invalid JSON response: {err}") from err

        errors = body.get("errors")
        if errors:
            if _is_auth_error(errors):
                raise YochananofAuthError(errors[0].get("message", "Authentication failed"))
            raise YochananofError(errors[0].get("message", "GraphQL error"))

        return body.get("data") or {}

    async def async_send_otp(self, phone: str) -> str | None:
        """Request an SMS OTP for the given phone number."""
        data = await self._graphql(
            _MUTATION_SEND_OTP,
            variables={"phone": phone},
            operation_name="SendGenericOtp",
        )
        res = data.get("sendGenericLoyaltyOtp") or {}
        if not res.get("success"):
            raise YochananofError(res.get("error") or "Failed to send OTP")
        return res.get("nextSendAllowedAt")

    async def async_verify_otp(self, phone: str, otp: str) -> tuple[str, str]:
        """Verify an SMS OTP and return (token, token_type)."""
        data = await self._graphql(
            _MUTATION_VERIFY_OTP,
            variables={"phone": phone, "otp": otp},
            operation_name="VerifyGenericOtp",
        )
        res = data.get("verifyGenericLoyaltyOtp") or {}
        if not res.get("success"):
            raise YochananofAuthError(res.get("error") or "Invalid OTP")

        result = res.get("result") or {}
        if loyalty_token := result.get("loyaltyToken"):
            self._token = loyalty_token
            self._token_type = TOKEN_TYPE_LOYALTY
            return loyalty_token, TOKEN_TYPE_LOYALTY

        customer_token = (result.get("customerToken") or {}).get("token")
        if customer_token:
            self._token = customer_token
            self._token_type = TOKEN_TYPE_CUSTOMER
            return customer_token, TOKEN_TYPE_CUSTOMER

        raise YochananofAuthError("No authentication token returned by Yochananof")

    def _parse_items(self, raw_items: list[dict[str, Any]] | None) -> list[ShoppingListItem]:
        """Parse and sort shopping list items by position."""
        items = [ShoppingListItem.from_api(item) for item in (raw_items or []) if item]
        items.sort(key=lambda item: item.position)
        return items

    async def async_get_shopping_list(self) -> list[ShoppingListItem]:
        """Fetch all items currently in the shopping list."""
        if not self._token:
            raise YochananofAuthError("Missing authentication token")

        if self._token_type == TOKEN_TYPE_CUSTOMER:
            data = await self._graphql(
                _QUERY_CUSTOMER_SHOPPING_LIST,
                operation_name="GetCustomerShoppingList",
                use_bearer=True,
            )
            shopping_list = ((data.get("customer") or {}).get("loyalty") or {}).get("shoppingList")
        else:
            data = await self._graphql(
                _QUERY_LOYALTY_SHOPPING_LIST,
                variables={"token": self._token},
                operation_name="GetLoyaltyShoppingList",
            )
            shopping_list = (data.get("loyaltyGuest") or {}).get("shoppingList")

        if shopping_list is None:
            raise YochananofAuthError("Unable to load shopping list; token may be invalid")

        return self._parse_items(shopping_list.get("items"))

    async def async_update_shopping_list(
        self, items_input: list[dict[str, Any]]
    ) -> list[ShoppingListItem]:
        """Replace the shopping list with the given items payload."""
        if not self._token:
            raise YochananofAuthError("Missing authentication token")

        variables: dict[str, Any] = {"items": items_input}
        use_bearer = self._token_type == TOKEN_TYPE_CUSTOMER
        if not use_bearer:
            variables["token"] = self._token

        data = await self._graphql(
            _MUTATION_UPDATE_SHOPPING_LIST,
            variables=variables,
            operation_name="UpdateLoyaltyShoppingList",
            use_bearer=use_bearer,
        )
        shopping_list = data.get("updateLoyaltyShoppingList") or {}
        return self._parse_items(shopping_list.get("items"))

    async def async_search_products(
        self, search: str, limit: int = 10
    ) -> list[dict[str, Any]]:
        """Search Yochananof's product catalog and return normalized product dicts."""
        data = await self._graphql(
            _QUERY_SEARCH_PRODUCTS,
            variables={"search": search},
            operation_name="ProductSearchWithoutFilters",
        )
        products = (data.get("productSearchWithoutFilters") or {}).get("products") or []
        return [_parse_product(p) for p in products[:limit] if p]

    async def async_get_product(self, sku: str) -> dict[str, Any] | None:
        """Fetch a single product by SKU (barcode)."""
        data = await self._graphql(
            _QUERY_PRODUCT_BY_SKU,
            variables={"sku": sku},
            operation_name="ProductItem",
        )
        product = data.get("product")
        return _parse_product(product) if product else None

    async def async_add_item(
        self,
        name: str | None = None,
        quantity: float = 1.0,
        note: str | None = None,
        sku: str | None = None,
    ) -> list[ShoppingListItem]:
        """Append a new item to the shopping list, or increment quantity if SKU exists."""
        if not sku and not name:
            raise YochananofError("Either 'sku' or 'name' must be provided")

        if sku and not name:
            product = await self.async_get_product(sku)
            name = (product or {}).get("name") or sku

        current = await self.async_get_shopping_list()
        payload: list[dict[str, Any]] = []
        matched_existing = False

        for idx, item in enumerate(current):
            entry: dict[str, Any] = {"id": item.id, "position": idx}
            if sku and item.sku == sku and not matched_existing:
                entry["quantity"] = item.quantity + quantity
                if note is not None:
                    entry["note"] = note
                matched_existing = True
            payload.append(entry)

        if not matched_existing:
            new_item: dict[str, Any] = {
                "name": name,
                "quantity": quantity,
                "position": len(current),
            }
            if note is not None:
                new_item["note"] = note
            if sku is not None:
                new_item["sku"] = sku
            payload.append(new_item)

        return await self.async_update_shopping_list(payload)

    async def async_update_item(
        self,
        item_id: str,
        name: str | None = None,
        quantity: float | None = None,
        note: str | None = None,
    ) -> list[ShoppingListItem]:
        """Update an existing item's name, quantity, or note."""
        entry: dict[str, Any] = {"id": item_id}
        if name is not None:
            entry["name"] = name
        if quantity is not None:
            entry["quantity"] = quantity
        if note is not None:
            entry["note"] = note
        return await self.async_update_shopping_list([entry])

    async def async_delete_items(self, item_ids: set[str]) -> list[ShoppingListItem]:
        """Remove items with the given IDs by setting their quantity to 0."""
        if not item_ids:
            return await self.async_get_shopping_list()
        payload = [{"id": item_id, "quantity": 0} for item_id in sorted(item_ids)]
        return await self.async_update_shopping_list(payload)

    async def async_move_item(
        self, item_id: str, previous_id: str | None
    ) -> list[ShoppingListItem]:
        """Reorder an item to appear right after previous_id (or first if None)."""
        current = await self.async_get_shopping_list()
        moving = next((item for item in current if item.id == item_id), None)
        if moving is None:
            return current

        others = [item for item in current if item.id != item_id]
        if previous_id is None:
            others.insert(0, moving)
        else:
            insert_idx = next(
                (idx + 1 for idx, item in enumerate(others) if item.id == previous_id),
                len(others),
            )
            others.insert(insert_idx, moving)

        payload = [{"id": item.id, "position": idx} for idx, item in enumerate(others)]
        return await self.async_update_shopping_list(payload)

    async def async_sync_from(
        self,
        source_items: list[ShoppingListItem],
        mode: str = "replace",
    ) -> list[ShoppingListItem]:
        """Sync source_items into this account's shopping list ('replace' or 'merge')."""
        target_current = await self.async_get_shopping_list()
        remaining_targets = list(target_current)
        payload: list[dict[str, Any]] = []
        kept_ids: set[str] = set()

        for idx, src in enumerate(source_items):
            match: ShoppingListItem | None = None
            for tgt in remaining_targets:
                if tgt.id in kept_ids:
                    continue
                if src.sku and tgt.sku and src.sku == tgt.sku:
                    match = tgt
                    break
                if not src.sku and not tgt.sku and src.name == tgt.name:
                    match = tgt
                    break

            if match is not None:
                kept_ids.add(match.id)
                entry: dict[str, Any] = {
                    "id": match.id,
                    "quantity": src.quantity,
                    "position": idx,
                }
                if src.note is not None:
                    entry["note"] = src.note
                payload.append(entry)
            else:
                new_entry: dict[str, Any] = {
                    "name": src.name,
                    "quantity": src.quantity,
                    "position": idx,
                }
                if src.sku is not None:
                    new_entry["sku"] = src.sku
                if src.note is not None:
                    new_entry["note"] = src.note
                payload.append(new_entry)

        if mode == "replace":
            for tgt in target_current:
                if tgt.id not in kept_ids:
                    payload.append({"id": tgt.id, "quantity": 0})

        if not payload:
            return target_current

        return await self.async_update_shopping_list(payload)

# Yochananof for Home Assistant

Custom Home Assistant integration for syncing and managing your Yochananof shopping list.

<!-- ha-marketplace:exclude-start -->
## Installation

### Home Assistant 2026.11 and later (Marketplace)

Yochananof is a custom integration. Install it from **Settings → Marketplace**.

[![Open Yochananof in the Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=saarglobin&repository=yochananof_ha&category=integration)

1. Open **Settings → Marketplace** and select **Add from link**.
2. Enter `https://github.com/saarglobin/yochananof_ha`. Connect GitHub if prompted. If asked for a type, select **Integration**.
3. Open **Yochananof** in Marketplace and select **Install**. Restart Home Assistant if prompted.

### Manual installation

1. Download or clone this repository and copy `custom_components/yochananof` into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Setup

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **Yochananof**, enter your Loyalty Club phone number, and enter the SMS verification code.

## Features

* **Bundled Dashboard Card (`custom:yochananof-shopping-list-card`):** Automatically registered—just click **Add card → Yochananof Shopping List** (or add YAML below). Includes live catalog search with product thumbnails, brands, prices, one-tap Smart Cart SKU adding, `+/-` quantity controls, and check-off.
* **To-do list (`todo.yochananof_shopping_list`):** Syncs your Yochananof Smart Cart shopping list (add, edit, reorder, check off / delete). Typing a numeric barcode (e.g. `7290000066318`) automatically resolves the catalog product SKU.
* **Action `yochananof.search_products`:** Searches Yochananof's catalog and returns matching products (`sku`, `name`, `brand`, `item_unit`, `image_url`, `price`, `regular_price`, `stock_status`).
* **Action `yochananof.add_item`:** Adds a catalog product by `sku` (recommended for Smart Cart recognition) or a free-text `name` with optional `quantity` and `note`. Adding an existing SKU increments its quantity.
* **Action `yochananof.update_item`:** Updates an item's `quantity`, `name`, or `note` (setting `quantity: 0` removes it).

### Dashboard Card YAML

```yaml
type: custom:yochananof-shopping-list-card
entity: todo.yochananof_shopping_list
title: יוחננוף - רשימת קניות
```

## License

MIT License — see [LICENSE](LICENSE).

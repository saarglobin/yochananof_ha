# Yochananof for Home Assistant

Custom Home Assistant integration for syncing and managing your **Yochananof Smart Cart shopping list** (*רשימת קניות לעגלה החכמה*), complete with a bundled Lovelace dashboard card for live catalog search, thumbnails, prices, and quantity controls.

Changes sync directly with Yochananof's backend—so items added, updated, or removed in Home Assistant are reflected in both the **Yochananof app/website** and the **in-store Smart Cart**.

<!-- ha-marketplace:exclude-start -->
## Installation

### Home Assistant 2026.11 and later (Marketplace)

Yochananof is a custom integration. Install it from **Settings → Marketplace**.

[![Open Yochananof in the Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=saarglobin&repository=yochananof_ha&category=integration)

1. Open **Settings → Marketplace** and select **Add from link**.
2. Enter `https://github.com/saarglobin/yochananof_ha`. Connect GitHub if prompted, and select **Integration** if asked for a type.
3. Open **Yochananof** in Marketplace and select **Install**.
4. **Restart Home Assistant** so the integration loads.

### Manual installation

1. Download or clone this repository and copy `custom_components/yochananof` into your Home Assistant `config/custom_components/` directory.
2. **Restart Home Assistant**.
<!-- ha-marketplace:exclude-end -->

---

## Setup & Logging In

> **Prerequisite:** You must already be a registered **Yochananof Loyalty Club** member before setting up this integration. The integration only supports signing in to an existing account and does **not** support signing up / registering as a new member—please register first on [yochananof.co.il](https://yochananof.co.il) or in the Yochananof app.

Yochananof uses SMS OTP authentication for Loyalty Club accounts:

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **Yochananof**.
3. **Step 1 — Phone number:** Enter the mobile phone number registered with your Yochananof Loyalty Club account (e.g., `050-123-4567` or `0501234567`). Yochananof will send you an SMS verification code.
4. **Step 2 — Verification code:** Enter the SMS code you received and submit.

Once connected, Home Assistant creates a **Yochananof Shopping list** to-do entity (e.g., `todo.yochananof_shopping_list`, or `todo.<area>_yochananof_shopping_list` if you assign the device to an area).

### Session expiration (Re-authentication)
If your Yochananof session token ever expires, Home Assistant will automatically show a **Reconfigure / Re-authenticate** prompt on the Yochananof integration card. Click it to request a new SMS code and refresh your session without losing your entity or dashboard cards.

---

## Adding the Dashboard Card

This integration bundles a custom Lovelace card (`custom:yochananof-shopping-list-card`) that is **registered automatically** when the integration starts—no manual Lovelace resource configuration is required.

> **Tip:** After installing or updating the integration and restarting Home Assistant, do a hard refresh in your browser (`Cmd + Shift + R` on macOS / `Ctrl + Shift + R` on Windows/Linux, or **Settings → Companion app → Debugging → Reset frontend cache** in the mobile app) so the latest card bundle loads.

### Option 1: Visual Editor (Recommended)

1. Open your dashboard and click **Edit** (pencil icon) → **Add card**.
2. Search for **Yochananof Shopping List**.
3. Select your Yochananof `todo.*` entity, customize the title/direction if desired, and click **Save**.

### Option 2: YAML Configuration

```yaml
type: custom:yochananof-shopping-list-card
entity: todo.yochananof_shopping_list
title: יוחננוף - רשימת קניות
dir: rtl
search_limit: 8
```

#### Card Options

| Option | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `entity` | `string` | `todo.yochananof_shopping_list` | Your Yochananof `todo.*` entity ID. |
| `title` | `string` | `יוחננוף - רשימת קניות` | Card header title. |
| `dir` | `rtl` \| `ltr` | `rtl` | Text/layout direction (`rtl` for Hebrew, `ltr` for English). |
| `search_limit` | `number` | `8` | Maximum number of catalog search results shown in the dropdown (1–25). |

### Using the Custom Card

* **Search & add catalog products:** Type at least 2 characters in the search bar (e.g. `במבה`, `חלב 3%`, `קוטג'`). Click any result (or press **Enter** for the top match) to add it with its real Yochananof **SKU/barcode** so the in-store Smart Cart recognizes it automatically. Adding a SKU that's already in your list increments its quantity.
* **Add free text or barcode:** Click *"הוסף כטקסט חופשי"* at the bottom of the dropdown (or press **Enter** when there are no catalog results). Typing a 6–14 digit barcode automatically resolves the catalog product.
* **Change quantity:** Use the **`+`** and **`−`** buttons on any item. Lowering quantity from `1` to `0` deletes the item from Yochananof.
* **Check off / delete:** Tap the **`✓`** circle next to an item to remove it from the list.
* **Manual refresh:** Tap **`↻`** in the card header to pull remote changes immediately (the integration also polls automatically every **1 minute**).
* **Multi-account switching & sync:** When **2 or more** Yochananof accounts are configured in Home Assistant, the card automatically displays:
  * An **account selector dropdown** to switch between each account's shopping list without syncing.
  * A **"Sync to another account" (`⇄ סנכרן לחשבון אחר`)** button to mirror (**Replace**) or **Merge** the current account's list into another configured account.
* **Header summary:** Shows the current item count and estimated total price (`₪`) based on catalog prices.

### Alternative: Built-in To-do List Card

You can also use Home Assistant's built-in **To-do list** card (useful alongside Assist/voice commands):

```yaml
type: todo-list
entity: todo.yochananof_shopping_list
title: Yochananof Shopping List
```

* Typing a numeric barcode (e.g. `7290000066318`) in the built-in To-do card automatically resolves and adds the catalog SKU.
* Checking off an item removes it from Yochananof's shopping list.

---

## Actions (Services)

The integration exposes three actions for automations, scripts, and custom dashboards:

### `yochananof.search_products`
Searches Yochananof's catalog and returns matching products (`sku`, `name`, `brand`, `item_unit`, `image_url`, `price`, `regular_price`, `stock_status`).

```yaml
action: yochananof.search_products
data:
  query: "במבה"
  limit: 5
response_variable: results
```

### `yochananof.add_item`
Adds a catalog product by `sku` (recommended for Smart Cart recognition) or a free-text `name`. If `name` is omitted when `sku` is provided, the official catalog name is looked up automatically. If the `sku` is already in the list, its quantity is incremented.

```yaml
action: yochananof.add_item
data:
  sku: "7290000066318"
  quantity: 2
  note: "אריזה גדולה"
```

### `yochananof.update_item`
Updates an existing item's `quantity`, `name`, or `note`. Setting `quantity: 0` removes the item.

```yaml
action: yochananof.update_item
data:
  item_id: "31551"
  quantity: 3
```

### `yochananof.sync_list`
Syncs the shopping list from one configured Yochananof account to another (`mode: replace` mirrors the source list exactly; `mode: merge` adds/updates without deleting extra target items).

```yaml
action: yochananof.sync_list
data:
  source_entry_id: "<source_config_entry_id>"
  target_entry_id: "<target_config_entry_id>"
  mode: replace
```

---

## Troubleshooting

* **Custom card doesn't appear after install/update:** Restart Home Assistant, then hard-refresh your browser (`Cmd + Shift + R` / `Ctrl + Shift + R`) or reset the frontend cache in the Home Assistant Companion app.
* **Entity ID not found in card:** Check your exact entity ID under **Settings → Devices & services → Yochananof** (if you assigned the device to an area such as *General*, the entity ID may be `todo.general_yochananof_shopping_list`).
* **Remote changes take a moment to appear:** Home Assistant polls Yochananof every 60 seconds; tap **`↻`** on the card or call `homeassistant.update_entity` to sync immediately.

---

## Support & Contributions

Bug reports and pull requests are welcome on [GitHub Issues](https://github.com/saarglobin/yochananof_ha/issues).

## License

MIT License — see [LICENSE](LICENSE).

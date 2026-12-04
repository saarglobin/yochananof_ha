# Changelog

## [v0.2.0] - 2026-12-04

* **Multi-account switcher:** When 2+ Yochananof accounts are configured, the bundled card automatically shows an account dropdown to switch between shopping lists without syncing.
* **Sync to another account:** Added an inline `⇄ סנכרן לחשבון אחר` button on the card and a `yochananof.sync_list` action supporting **Replace** (mirror) and **Merge** modes.
* **Multi-account safety:** Card actions (`add_item`, `update_item`) now pass the active account's `entry_id`, and frontend registration safely guards headless/multi-entry setups.
* **Documentation:** Expanded `README.md` with full installation, Loyalty Club membership prerequisite, login, card configuration, actions, and troubleshooting instructions.

## [v0.1.1] - 2026-12-04

* **Fix item deletion:** Sending `quantity: 0` in `updateLoyaltyShoppingList` now properly deletes items when lowering quantity to 0 or checking off an item.
* **Faster remote sync:** Lowered polling interval from 5 minutes to 1 minute and added a manual `↻` refresh button to the card header.
* **Brand assets:** Bundled Yochananof's official logo (`brand/icon.png`, `brand/icon@2x.png`, `brand/logo.png`, `brand/logo@2x.png`).
* **Clean logs:** Moved `manifest.json` reading off Home Assistant's event loop.

## [v0.1.0] - 2026-12-04

* Initial Home Assistant Marketplace-ready release of the Yochananof Smart Cart shopping list integration.
* 2-step SMS OTP authentication (`config_flow.py`) with automatic re-authentication support.
* Native `todo` entity with barcode auto-resolution.
* Catalog search (`yochananof.search_products`), SKU-aware `yochananof.add_item`, and `yochananof.update_item` actions.
* Bundled Lovelace card (`custom:yochananof-shopping-list-card`) with live Hebrew catalog search, thumbnails, prices, and `+/-` quantity steppers.

"""Frontend static asset registration for the Yochananof Lovelace card."""

from __future__ import annotations

import json
from pathlib import Path

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

CARD_URL_PATH = "/yochananof/yochananof-shopping-list-card.js"
_FRONTEND_REGISTERED_KEY = f"{DOMAIN}_frontend_registered"


def _get_version() -> str:
    """Read the integration version from manifest.json for cache busting."""
    manifest_path = Path(__file__).parent / "manifest.json"
    try:
        return json.loads(manifest_path.read_text(encoding="utf-8")).get("version", "0.1.0")
    except (OSError, ValueError):
        return "0.1.0"


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Serve and register the bundled Yochananof shopping list Lovelace card."""
    if hass.data.get(_FRONTEND_REGISTERED_KEY):
        return
    if getattr(hass, "http", None) is None:
        return

    card_file = Path(__file__).parent / "frontend" / "yochananof-shopping-list-card.js"
    if not await hass.async_add_executor_job(card_file.is_file):
        return

    version = await hass.async_add_executor_job(_get_version)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL_PATH, str(card_file), cache_headers=False)]
    )
    if DATA_EXTRA_MODULE_URL in hass.data:
        add_extra_js_url(hass, f"{CARD_URL_PATH}?v={version}")
    hass.data[_FRONTEND_REGISTERED_KEY] = True

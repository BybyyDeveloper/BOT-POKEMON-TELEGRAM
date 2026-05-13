"""Persistent shop price overrides — prices stored in shop_prices.json."""
from __future__ import annotations
import json
import logging
import os

logger = logging.getLogger(__name__)

_PRICE_FILE = os.path.join(os.path.dirname(__file__), "..", "shop_prices.json")


def _load_overrides() -> dict[str, int]:
    try:
        if os.path.exists(_PRICE_FILE):
            with open(_PRICE_FILE, "r") as f:
                return json.load(f)
    except Exception as e:
        logger.warning(f"Failed to load shop_prices.json: {e}")
    return {}


def _save_overrides(data: dict[str, int]):
    try:
        with open(_PRICE_FILE, "w") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        logger.warning(f"Failed to save shop_prices.json: {e}")


def apply_price_overrides():
    """Call at startup to patch config.SHOP_ITEMS with saved prices."""
    import config
    overrides = _load_overrides()
    for item, price in overrides.items():
        if item in config.SHOP_ITEMS:
            config.SHOP_ITEMS[item]["price"] = price
    if overrides:
        logger.info(f"Applied {len(overrides)} shop price override(s).")


def set_shop_price(item: str, price: int) -> bool:
    import config
    if item not in config.SHOP_ITEMS:
        return False
    config.SHOP_ITEMS[item]["price"] = price
    overrides = _load_overrides()
    overrides[item] = price
    _save_overrides(overrides)
    return True


def get_shop_price(item: str) -> int:
    import config
    return config.SHOP_ITEMS.get(item, {}).get("price", 0)


def reset_shop_prices():
    """Reset semua harga ke default."""
    if os.path.exists(_PRICE_FILE):
        os.remove(_PRICE_FILE)
    # Reload default from source
    import importlib
    import config
    # Re-apply defaults from hardcoded values
    defaults = {
        "pokeball": 100, "greatball": 300, "ultraball": 600, "masterball": 5000,
        "potion": 150, "superpotion": 400, "maxpotion": 1200, "revive": 800,
        "luckycharm": 2000, "expbooster": 1500,
    }
    for item, price in defaults.items():
        if item in config.SHOP_ITEMS:
            config.SHOP_ITEMS[item]["price"] = price

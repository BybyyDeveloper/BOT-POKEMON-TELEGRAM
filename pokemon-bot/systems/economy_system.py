from __future__ import annotations
import json
import logging
from config import SHOP_ITEMS

logger = logging.getLogger(__name__)


def get_inventory(user) -> dict:
    try:
        return json.loads(user.inventory or "{}")
    except Exception:
        return {}


def set_inventory(user, inv: dict):
    user.inventory = json.dumps(inv)


def add_item(user, item_name: str, quantity: int = 1):
    inv = get_inventory(user)
    inv[item_name] = inv.get(item_name, 0) + quantity
    set_inventory(user, inv)


def remove_item(user, item_name: str, quantity: int = 1) -> bool:
    inv = get_inventory(user)
    if inv.get(item_name, 0) < quantity:
        return False
    inv[item_name] -= quantity
    if inv[item_name] <= 0:
        del inv[item_name]
    set_inventory(user, inv)
    return True


def has_item(user, item_name: str, quantity: int = 1) -> bool:
    inv = get_inventory(user)
    return inv.get(item_name, 0) >= quantity


def buy_item(session, user, item_name: str, quantity: int = 1) -> tuple[bool, str]:
    item = SHOP_ITEMS.get(item_name)
    if not item:
        return False, f"❌ Item *{item_name}* tidak ada di toko."
    total_cost = item["price"] * quantity
    if user.coins < total_cost:
        return False, f"❌ Koin tidak cukup! Butuh *{total_cost:,}*, punya *{user.coins:,}*."
    user.coins -= total_cost
    add_item(user, item_name, quantity)
    return True, (
        f"✅ Berhasil membeli *{quantity}x {item['emoji']} {item_name.capitalize()}*\n"
        f"💰 -{total_cost:,} Koin | Sisa: {user.coins:,}"
    )


def sell_item(session, user, item_name: str, quantity: int = 1) -> tuple[bool, str]:
    item = SHOP_ITEMS.get(item_name)
    if not item:
        return False, f"❌ Item *{item_name}* tidak dapat dijual."
    if not remove_item(user, item_name, quantity):
        return False, f"❌ Kamu tidak punya *{quantity}x {item_name}*."
    sell_price = int(item["price"] * 0.5) * quantity
    user.coins += sell_price
    return True, (
        f"✅ Berhasil menjual *{quantity}x {item_name.capitalize()}*\n"
        f"💰 +{sell_price:,} Koin"
    )


def format_shop() -> str:
    lines = ["🛒 *TOKO POKEMON*\n", "─" * 28 + "\n"]
    categories = {
        "Pokeball": ["pokeball", "greatball", "ultraball", "masterball"],
        "Potion": ["potion", "superpotion", "maxpotion", "revive"],
        "Booster": ["luckycharm", "expbooster"],
    }
    for cat, items in categories.items():
        lines.append(f"*{cat}:*\n")
        for key in items:
            it = SHOP_ITEMS.get(key, {})
            lines.append(f"  {it.get('emoji','❓')} `{key}` — {it.get('price',0):,} 💰\n")
            lines.append(f"    _{it.get('desc','')}_\n")
        lines.append("\n")
    lines.append("_Gunakan /buy <item> <qty> untuk membeli_")
    return "".join(lines)


def format_inventory(user) -> str:
    inv = get_inventory(user)
    if not inv:
        return "🎒 Inventori kosong!\nGunakan /shop untuk membeli item."
    lines = ["🎒 *INVENTORI*\n", "─" * 20 + "\n"]
    for key, qty in sorted(inv.items()):
        item = SHOP_ITEMS.get(key, {})
        emoji = item.get("emoji", "📦")
        desc = item.get("desc", "")
        lines.append(f"{emoji} *{key.capitalize()}* × {qty}\n  _{desc}_\n\n")
    return "".join(lines)

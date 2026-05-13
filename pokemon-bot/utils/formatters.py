import time


def format_duration(seconds: int) -> str:
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    if hours > 0:
        return f"{hours}j {minutes}m {secs}d"
    elif minutes > 0:
        return f"{minutes}m {secs}d"
    return f"{secs}d"


def format_number(n: int) -> str:
    if n >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    elif n >= 1_000:
        return f"{n/1_000:.1f}K"
    return str(n)


def rarity_badge(rarity: str) -> str:
    badges = {
        "legendary": "🌟 LEGENDARY",
        "epic": "💜 EPIC",
        "rare": "💙 RARE",
        "common": "⬜ COMMON",
    }
    return badges.get(rarity, "⬜ COMMON")


def hp_bar(current: int, maximum: int, length: int = 8) -> str:
    if maximum <= 0:
        return "░" * length
    filled = int((current / maximum) * length)
    bar = "█" * filled + "░" * (length - filled)
    pct = int((current / maximum) * 100)
    if pct > 50:
        color = "🟢"
    elif pct > 25:
        color = "🟡"
    else:
        color = "🔴"
    return f"{color} [{bar}] {current}/{maximum}"

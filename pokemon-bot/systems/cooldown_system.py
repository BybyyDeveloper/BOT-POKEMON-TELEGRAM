"""Global cooldown manager for anti-spam protection."""
from __future__ import annotations
import time
from typing import Optional
from collections import defaultdict

_cooldowns: dict[str, dict[int, float]] = defaultdict(dict)


def check_cooldown(action: str, user_id: int, seconds: float) -> Optional[float]:
    """Returns remaining cooldown seconds, or None if ready."""
    last = _cooldowns[action].get(user_id, 0)
    now = time.time()
    remaining = (last + seconds) - now
    if remaining > 0:
        return remaining
    return None


def set_cooldown(action: str, user_id: int):
    """Mark an action as used now."""
    _cooldowns[action][user_id] = time.time()


def reset_cooldown(action: str, user_id: int):
    """Reset/clear a user's cooldown for an action."""
    _cooldowns[action].pop(user_id, None)


def get_cooldown_text(seconds: float) -> str:
    """Format remaining seconds into readable text."""
    if seconds < 60:
        return f"{int(seconds)}s"
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    if minutes < 60:
        return f"{minutes}m {secs}s"
    hours = int(minutes // 60)
    mins = int(minutes % 60)
    return f"{hours}j {mins}m"


COOLDOWNS = {
    "personal_spawn_pokeball":    600,
    "personal_spawn_greatball":   900,
    "personal_spawn_ultraball":  1200,
    "personal_spawn_masterball": 1800,
    "guild_donate":               86400,
    "guild_war_attack":           3600,
    "use_tm":                     60,
    "daily":                      86400,
    "battle":                     10,
    "catch":                      5,
}

from __future__ import annotations
import math


# ─── Trainer Level ─────────────────────────────────────────────────────────────

def exp_for_level(level: int) -> int:
    """
    Trainer EXP curve. Easier 1-20, much harder after 20.
    Level 1-20 : 100 * 1.10^(level-1)
    Level 20+  : base_at_20 * 1.28^(level-20)
    """
    if level <= 20:
        return int(100 * (1.10 ** (level - 1)))
    base_at_20 = int(100 * (1.10 ** 19))
    return int(base_at_20 * (1.28 ** (level - 20)))


def get_rank_title(level: int) -> str:
    if level >= 80:   return "🏆 Pokemon Master"
    if level >= 60:   return "💎 Elite Trainer"
    if level >= 40:   return "🥇 Expert Trainer"
    if level >= 25:   return "🥈 Veteran Trainer"
    if level >= 15:   return "🥉 Skilled Trainer"
    if level >= 8:    return "🌟 Rising Trainer"
    if level >= 3:    return "🌱 Trainer"
    return "🐣 Rookie"


def exp_bar(exp: int, level: int, length: int = 12) -> str:
    needed = exp_for_level(level)
    filled = int((exp / needed) * length) if needed > 0 else 0
    bar = "▰" * filled + "▱" * (length - filled)
    return f"{bar} {exp}/{needed}"


def add_exp_and_coins(session, user, exp_gain: int, coin_gain: int) -> tuple[bool, int]:
    """Add EXP + Coins to trainer. Returns (leveled_up, new_level)."""
    user.exp += exp_gain
    user.coins += coin_gain
    leveled_up = False
    while user.exp >= exp_for_level(user.level):
        user.exp -= exp_for_level(user.level)
        user.level += 1
        leveled_up = True
    return leveled_up, user.level


def add_coins_only(session, user, coin_gain: int) -> None:
    user.coins += coin_gain


# ─── Pokemon Individual Level ──────────────────────────────────────────────────

def pokemon_exp_for_level(level: int) -> int:
    """
    Pokemon individual EXP curve.
    Level 1-20  : easy  — 60 * 1.12^(level-1)
    Level 20+   : seret — base_at_20 * 1.30^(level-20)
    Angka lebih kecil dari trainer agar battle terasa bermakna.
    """
    if level <= 20:
        return int(60 * (1.12 ** (level - 1)))
    base_at_20 = int(60 * (1.12 ** 19))
    return int(base_at_20 * (1.30 ** (level - 20)))


def pokemon_exp_bar(exp: int, level: int, length: int = 10) -> str:
    needed = pokemon_exp_for_level(level)
    filled = int((exp / needed) * length) if needed > 0 else 0
    bar = "▰" * filled + "▱" * (length - filled)
    return f"[{bar}] {exp}/{needed}"


def add_pokemon_exp(session, pokemon, exp_gain: int) -> tuple[bool, int]:
    """
    Add EXP to a Pokemon (individual). Returns (leveled_up, new_level).
    Only called from battle wins — NOT from catching.
    On level-up, recalculates Pokemon stats.
    """
    from services.pokemon_service import calculate_stat
    pokemon.exp += exp_gain
    leveled_up = False
    while pokemon.exp >= pokemon_exp_for_level(pokemon.level):
        pokemon.exp -= pokemon_exp_for_level(pokemon.level)
        pokemon.level += 1
        leveled_up = True
        new_max_hp = calculate_stat(pokemon.base_hp, pokemon.iv_hp, pokemon.level, is_hp=True)
        hp_diff = new_max_hp - pokemon.max_hp
        pokemon.max_hp = new_max_hp
        pokemon.current_hp = min(pokemon.max_hp, pokemon.current_hp + max(0, hp_diff))
    return leveled_up, pokemon.level


# ─── HP Bar (shared) ───────────────────────────────────────────────────────────

def hp_bar(current: int, maximum: int, length: int = 10) -> str:
    if maximum <= 0:
        return "▱" * length
    ratio = current / maximum
    filled = int(ratio * length)
    bar = "▰" * filled + "▱" * (length - filled)
    pct = int(ratio * 100)
    if pct > 60:
        color = "🟢"
    elif pct > 25:
        color = "🟡"
    else:
        color = "🔴"
    return f"{color} [{bar}] {current}/{maximum}"

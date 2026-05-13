from __future__ import annotations
import time
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

# ── Event Definitions ─────────────────────────────────────────────────────────

EVENT_CATALOG: dict[str, dict] = {
    "shiny_event": {
        "name": "✨ Shiny Festival",
        "desc": "Shiny rate meningkat 10x lipat!",
        "emoji": "✨",
        "shiny_mult": 10.0,
        "exp_mult": 1.0,
        "coin_mult": 1.0,
        "spawn_rarity": None,
        "catch_rate_mult": 1.0,
        "battle_mult": 1.0,
    },
    "double_exp": {
        "name": "⭐ Double EXP",
        "desc": "Dapatkan 2x EXP dari semua aktivitas!",
        "emoji": "⭐",
        "shiny_mult": 1.0,
        "exp_mult": 2.0,
        "coin_mult": 1.0,
        "spawn_rarity": None,
        "catch_rate_mult": 1.0,
        "battle_mult": 1.0,
    },
    "double_coins": {
        "name": "💰 Double Coins",
        "desc": "Dapatkan 2x Koin dari semua aktivitas!",
        "emoji": "💰",
        "shiny_mult": 1.0,
        "exp_mult": 1.0,
        "coin_mult": 2.0,
        "spawn_rarity": None,
        "catch_rate_mult": 1.0,
        "battle_mult": 1.0,
    },
    "happy_hour": {
        "name": "🎉 Happy Hour",
        "desc": "2x EXP, 2x Koin, Shiny rate 5x!",
        "emoji": "🎉",
        "shiny_mult": 5.0,
        "exp_mult": 2.0,
        "coin_mult": 2.0,
        "spawn_rarity": None,
        "catch_rate_mult": 1.0,
        "battle_mult": 2.0,
    },
    "legendary_hour": {
        "name": "🌟 Legendary Hour",
        "desc": "Hanya Legendary yang spawn!",
        "emoji": "🌟",
        "shiny_mult": 1.0,
        "exp_mult": 1.5,
        "coin_mult": 1.5,
        "spawn_rarity": "legendary",
        "catch_rate_mult": 1.0,
        "battle_mult": 1.0,
    },
    "mythical_event": {
        "name": "✨ Mythical Invasion",
        "desc": "Hanya Mythical Pokemon yang muncul!",
        "emoji": "✨",
        "shiny_mult": 2.0,
        "exp_mult": 2.0,
        "coin_mult": 2.0,
        "spawn_rarity": "mythical",
        "catch_rate_mult": 1.0,
        "battle_mult": 1.0,
    },
    "ultra_beast_hour": {
        "name": "🔮 Ultra Beast Invasion",
        "desc": "Ultra Beast menyerbu! Hanya UB yang spawn!",
        "emoji": "🔮",
        "shiny_mult": 3.0,
        "exp_mult": 3.0,
        "coin_mult": 3.0,
        "spawn_rarity": "ultra_beast",
        "catch_rate_mult": 1.0,
        "battle_mult": 1.0,
    },
    "shiny_storm": {
        "name": "⚡ Shiny Storm",
        "desc": "50% SEMUA Pokemon yang muncul adalah Shiny!",
        "emoji": "⚡",
        "shiny_mult": 250.0,
        "exp_mult": 1.0,
        "coin_mult": 1.5,
        "spawn_rarity": None,
        "catch_rate_mult": 1.0,
        "battle_mult": 1.0,
    },
    "catch_festival": {
        "name": "🎯 Catch Festival",
        "desc": "100% catch rate! Semua Pokemon pasti tertangkap!",
        "emoji": "🎯",
        "shiny_mult": 1.0,
        "exp_mult": 1.0,
        "coin_mult": 1.0,
        "spawn_rarity": None,
        "catch_rate_mult": 999.0,
        "battle_mult": 1.0,
    },
    "double_spawn": {
        "name": "🌿 Spawn Frenzy",
        "desc": "Pokemon spawn 2x lebih sering (tiap 7 menit)!",
        "emoji": "🌿",
        "shiny_mult": 1.0,
        "exp_mult": 1.0,
        "coin_mult": 1.0,
        "spawn_rarity": None,
        "catch_rate_mult": 1.0,
        "battle_mult": 1.0,
        "spawn_interval_override": 7,
    },
    "battle_bonanza": {
        "name": "⚔️ Battle Bonanza",
        "desc": "3x reward dari semua battle!",
        "emoji": "⚔️",
        "shiny_mult": 1.0,
        "exp_mult": 1.0,
        "coin_mult": 1.0,
        "spawn_rarity": None,
        "catch_rate_mult": 1.0,
        "battle_mult": 3.0,
    },
    "epic_surge": {
        "name": "💜 Epic Surge",
        "desc": "Hanya Epic & Legendary yang spawn!",
        "emoji": "💜",
        "shiny_mult": 2.0,
        "exp_mult": 2.0,
        "coin_mult": 2.0,
        "spawn_rarity": "epic",
        "catch_rate_mult": 1.0,
        "battle_mult": 1.0,
    },
    "world_boss": {
        "name": "👹 World Boss",
        "desc": "Boss raksasa muncul! Pokemon Alpha rate 50x!",
        "emoji": "👹",
        "shiny_mult": 2.0,
        "exp_mult": 5.0,
        "coin_mult": 5.0,
        "spawn_rarity": "legendary",
        "catch_rate_mult": 0.5,
        "battle_mult": 5.0,
        "alpha_mult": 50.0,
    },
}


@dataclass
class ActiveEvent:
    event_type: str
    name: str
    desc: str
    emoji: str
    started_by: int
    started_by_name: str
    duration_minutes: int
    started_at: float = field(default_factory=time.time)
    custom_message: str = ""
    multipliers: dict = field(default_factory=dict)

    @property
    def ends_at(self) -> float:
        return self.started_at + self.duration_minutes * 60

    @property
    def is_expired(self) -> bool:
        return time.time() > self.ends_at

    @property
    def remaining_minutes(self) -> int:
        return max(0, int((self.ends_at - time.time()) / 60))

    @property
    def remaining_seconds(self) -> int:
        return max(0, int(self.ends_at - time.time()))


# ── Global state ─────────────────────────────────────────────────────────────

_current_event: Optional[ActiveEvent] = None
_event_history: list[dict] = []


def get_active_event() -> Optional[ActiveEvent]:
    global _current_event
    if _current_event and _current_event.is_expired:
        _event_history.append({
            "type": _current_event.event_type,
            "name": _current_event.name,
            "started_by": _current_event.started_by_name,
            "duration": _current_event.duration_minutes,
            "ended_at": int(time.time()),
        })
        _current_event = None
    return _current_event


def start_event(
    event_type: str,
    duration_minutes: int,
    started_by: int,
    started_by_name: str,
    custom_message: str = "",
) -> tuple[bool, str]:
    global _current_event
    if _current_event and not _current_event.is_expired:
        return False, f"⚠️ Event *{_current_event.name}* sedang aktif! Stop dulu dengan /owstop."

    catalog = EVENT_CATALOG.get(event_type)
    if not catalog:
        return False, f"❌ Event type *{event_type}* tidak ditemukan."

    _current_event = ActiveEvent(
        event_type=event_type,
        name=catalog["name"],
        desc=catalog["desc"],
        emoji=catalog["emoji"],
        started_by=started_by,
        started_by_name=started_by_name,
        duration_minutes=duration_minutes,
        custom_message=custom_message,
        multipliers=catalog,
    )
    logger.info(f"Event started: {event_type} by {started_by_name} for {duration_minutes}min")
    return True, ""


def stop_event() -> Optional[ActiveEvent]:
    global _current_event
    ev = _current_event
    if ev:
        _event_history.append({
            "type": ev.event_type,
            "name": ev.name,
            "started_by": ev.started_by_name,
            "duration": ev.duration_minutes,
            "ended_at": int(time.time()),
        })
    _current_event = None
    return ev


def get_event_multiplier(key: str, default: float = 1.0) -> float:
    ev = get_active_event()
    if not ev:
        return default
    return ev.multipliers.get(key, default)


def get_event_spawn_rarity() -> Optional[str]:
    ev = get_active_event()
    if not ev:
        return None
    return ev.multipliers.get("spawn_rarity")


def get_event_spawn_interval() -> Optional[int]:
    ev = get_active_event()
    if not ev:
        return None
    return ev.multipliers.get("spawn_interval_override")


def format_event_status() -> str:
    ev = get_active_event()
    if not ev:
        return "🎉 *EVENT*\n\nTidak ada event aktif saat ini.\n_Owner bisa start event dengan /owevent_"
    mins = ev.remaining_minutes
    secs = ev.remaining_seconds % 60
    bar_total = ev.duration_minutes * 60
    bar_elapsed = bar_total - ev.remaining_seconds
    bar_filled = int((bar_elapsed / bar_total) * 12) if bar_total > 0 else 0
    bar = "▰" * bar_filled + "▱" * (12 - bar_filled)
    mults = []
    if ev.multipliers.get("shiny_mult", 1.0) > 1:
        mults.append(f"✨ Shiny x{ev.multipliers['shiny_mult']}")
    if ev.multipliers.get("exp_mult", 1.0) > 1:
        mults.append(f"⭐ EXP x{ev.multipliers['exp_mult']}")
    if ev.multipliers.get("coin_mult", 1.0) > 1:
        mults.append(f"💰 Coin x{ev.multipliers['coin_mult']}")
    if ev.multipliers.get("battle_mult", 1.0) > 1:
        mults.append(f"⚔️ Battle x{ev.multipliers['battle_mult']}")
    if ev.multipliers.get("spawn_rarity"):
        mults.append(f"🌿 Spawn: {ev.multipliers['spawn_rarity'].upper()} only")
    mult_str = "\n  ".join(mults) or "Lihat deskripsi"
    custom = f"\n\n💬 _{ev.custom_message}_" if ev.custom_message else ""
    return (
        f"{ev.emoji} *EVENT AKTIF: {ev.name}*\n"
        f"{'─' * 28}\n"
        f"📋 {ev.desc}{custom}\n\n"
        f"⏳ Sisa waktu: *{mins}m {secs}s*\n"
        f"[{bar}]\n\n"
        f"🎁 *Bonus:*\n  {mult_str}\n\n"
        f"_Diaktifkan oleh: {ev.started_by_name}_"
    )


def get_event_history() -> list[dict]:
    return list(reversed(_event_history[-10:]))

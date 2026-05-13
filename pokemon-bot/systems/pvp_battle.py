"""
PvP Battle System — Player vs Player turn-based battles with optional betting.
No XP rewards — only stats (wins/losses) and coin bets.
"""
from __future__ import annotations
import time
import random
import logging
from dataclasses import dataclass, field
from typing import Optional

from services.pokemon_service import get_type_effectiveness
from systems.level_system import hp_bar

logger = logging.getLogger(__name__)

# ── In-memory state ────────────────────────────────────────────────────────────

# user_id -> 1-based slot number (which pokemon to use in battle)
_battle_slot: dict[int, int] = {}

# battle_key "a_b" -> PvPState (pending challenges + active battles)
_pvp_states: dict[str, "PvPState"] = {}

# user_id -> battle_key (for fast lookup)
_user_to_battle: dict[int, str] = {}


def get_battle_slot(user_id: int) -> int:
    """Returns 1-based slot (0 = not set, use strongest)."""
    return _battle_slot.get(user_id, 0)


def set_battle_slot(user_id: int, slot: int):
    _battle_slot[user_id] = slot


def _make_key(a_id: int, b_id: int) -> str:
    return f"{a_id}_{b_id}"


def get_pvp(key: str) -> Optional["PvPState"]:
    state = _pvp_states.get(key)
    if state and state.status == "active" and state.is_expired():
        # Auto-expire after 10 minutes of inactivity
        _cleanup_pvp(key)
        return None
    return state


def get_pvp_by_user(user_id: int) -> Optional[tuple[str, "PvPState"]]:
    key = _user_to_battle.get(user_id)
    if not key:
        return None
    state = get_pvp(key)
    if not state:
        _user_to_battle.pop(user_id, None)
        return None
    return key, state


def set_pvp(key: str, state: "PvPState"):
    _pvp_states[key] = state
    _user_to_battle[state.a_id] = key
    _user_to_battle[state.b_id] = key


def _cleanup_pvp(key: str):
    state = _pvp_states.pop(key, None)
    if state:
        _user_to_battle.pop(state.a_id, None)
        _user_to_battle.pop(state.b_id, None)


def remove_pvp(key: str):
    _cleanup_pvp(key)


def is_in_pvp(user_id: int) -> bool:
    return user_id in _user_to_battle


# ── Dataclasses ────────────────────────────────────────────────────────────────

@dataclass
class PvPFighter:
    name: str           # Pokemon name/nickname
    trainer: str        # Trainer display name
    max_hp: int
    current_hp: int
    attack: int
    defense: int
    sp_atk: int
    sp_def: int
    speed: int
    types: list[str]
    moves: list[str]
    level: int
    status: Optional[str] = None
    pokemon_db_id: Optional[int] = None
    atk_boost: int = 0

    @property
    def hp_pct(self) -> float:
        return self.current_hp / max(1, self.max_hp)

    @property
    def status_emoji(self) -> str:
        return {"burn": "🔥", "poison": "☠️", "paralysis": "⚡",
                "sleep": "💤", "freeze": "❄️"}.get(self.status or "", "")


@dataclass
class PvPState:
    a_id: int           # Challenger (goes first)
    b_id: int           # Opponent
    a_name: str         # Challenger trainer name
    b_name: str         # Opponent trainer name
    fighter_a: PvPFighter
    fighter_b: PvPFighter
    bet: int            # 0 = no bet; already escrowed from both when status="active"
    status: str         # "pending" | "active" | "finished"
    current_turn: str   # "a" | "b"
    chat_id: int
    message_id: Optional[int]
    turn_count: int = 0
    winner_id: Optional[int] = None
    log: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_action: float = field(default_factory=time.time)

    def is_expired(self) -> bool:
        # Pending challenges expire after 2 min, active battles after 10 min
        timeout = 120 if self.status == "pending" else 600
        return time.time() - self.last_action > timeout

    def current_fighter(self) -> PvPFighter:
        return self.fighter_a if self.current_turn == "a" else self.fighter_b

    def other_fighter(self) -> PvPFighter:
        return self.fighter_b if self.current_turn == "a" else self.fighter_a

    def current_player_id(self) -> int:
        return self.a_id if self.current_turn == "a" else self.b_id

    def other_player_id(self) -> int:
        return self.b_id if self.current_turn == "a" else self.a_id


# ── Damage calc ────────────────────────────────────────────────────────────────

def _calc_pvp_damage(attacker: PvPFighter, defender: PvPFighter) -> tuple[int, str]:
    move_type = random.choice(attacker.types) if attacker.types else "normal"
    base = max(5, attacker.attack - defender.defense // 2)
    variance = random.uniform(0.85, 1.0)
    is_crit = random.random() < 0.08
    crit_mult = 1.5 if is_crit else 1.0
    type_mult = get_type_effectiveness(move_type, defender.types)
    boost = 1.0 + attacker.atk_boost * 0.25
    damage = max(1, int(base * variance * crit_mult * type_mult * boost))

    fx = ""
    if is_crit:
        fx += " 💥 *Critical!*"
    if type_mult >= 2.0:
        fx += " 🔥 *Super Effective!*"
    elif type_mult == 0.0:
        damage = 0
        fx += " 🚫 *No Effect!*"
    elif type_mult < 1.0:
        fx += " 💨 *Not Very Effective*"
    return damage, fx


def _apply_status(fighter: PvPFighter) -> tuple[int, str]:
    if not fighter.status:
        return 0, ""
    if fighter.status == "burn":
        dmg = max(1, fighter.max_hp // 16)
        fighter.current_hp = max(0, fighter.current_hp - dmg)
        return dmg, f"🔥 {fighter.name} terbakar! (-{dmg} HP)"
    if fighter.status == "poison":
        dmg = max(1, fighter.max_hp // 8)
        fighter.current_hp = max(0, fighter.current_hp - dmg)
        return dmg, f"☠️ {fighter.name} keracunan! (-{dmg} HP)"
    if fighter.status == "paralysis" and random.random() < 0.25:
        return 0, f"⚡ {fighter.name} lumpuh dan tidak bisa bergerak!"
    if fighter.status == "sleep":
        if random.random() < 0.4:
            fighter.status = None
            return 0, f"💤 {fighter.name} terbangun!"
        return -1, f"💤 {fighter.name} sedang tidur..."
    if fighter.status == "freeze":
        if random.random() < 0.25:
            fighter.status = None
            return 0, f"❄️ {fighter.name} mencair!"
        return -1, f"❄️ {fighter.name} masih membeku!"
    return 0, ""


def _maybe_status(attacker: PvPFighter, defender: PvPFighter) -> str:
    if defender.status or random.random() > 0.12:
        return ""
    for t in attacker.types:
        if t == "fire":
            defender.status = "burn"
            return f"\n🔥 {defender.name} terkena *Burn!*"
        if t == "electric":
            defender.status = "paralysis"
            return f"\n⚡ {defender.name} terkena *Paralysis!*"
        if t == "poison":
            defender.status = "poison"
            return f"\n☠️ {defender.name} terkena *Poison!*"
        if t == "ice":
            defender.status = "freeze"
            return f"\n❄️ {defender.name} terkena *Freeze!*"
    return ""


# ── Battle actions ─────────────────────────────────────────────────────────────

def pvp_attack(state: PvPState) -> dict:
    """Process one attack from the current player. Returns result dict."""
    attacker = state.current_fighter()
    defender = state.other_fighter()
    state.last_action = time.time()

    # Status effect before move
    status_dmg, status_msg = _apply_status(attacker)
    if status_dmg == -1:
        # Skipped turn
        _switch_turn(state)
        return {"log": status_msg, "battle_over": False}

    # Attack
    move = random.choice(attacker.moves) if attacker.moves else "tackle"
    hit = random.random() < 0.9
    if hit:
        dmg, fx = _calc_pvp_damage(attacker, defender)
        defender.current_hp = max(0, defender.current_hp - dmg)
        status_inflict = _maybe_status(attacker, defender)
        log = (
            (status_msg + "\n" if status_msg else "") +
            f"⚔️ *{attacker.trainer}*'s *{attacker.name}* pakai *{move.replace('-',' ').title()}!*\n"
            f"💢 -{dmg} HP ke {defender.name}{fx}{status_inflict}"
        )
    else:
        log = (status_msg + "\n" if status_msg else "") + f"😅 {attacker.name} meleset!"
        dmg = 0

    state.turn_count += 1

    if defender.current_hp <= 0:
        state.status = "finished"
        state.winner_id = state.current_player_id()
        return {"log": log, "battle_over": True, "winner_id": state.winner_id}

    _switch_turn(state)
    return {"log": log, "battle_over": False}


def pvp_heal(state: PvPState) -> dict:
    """Current player uses heal (30% HP restore)."""
    fighter = state.current_fighter()
    state.last_action = time.time()
    heal = int(fighter.max_hp * 0.30)
    old = fighter.current_hp
    fighter.current_hp = min(fighter.max_hp, old + heal)
    actual = fighter.current_hp - old
    log = f"💊 *{fighter.trainer}*'s *{fighter.name}* pulihkan +{actual} HP!"
    state.turn_count += 1
    _switch_turn(state)
    return {"log": log, "battle_over": False}


def pvp_surrender(state: PvPState) -> dict:
    """Current player surrenders."""
    surrendering = state.current_player_id()
    state.status = "finished"
    state.winner_id = state.other_player_id()
    log = f"🏳️ *{state.current_fighter().trainer}* menyerah!"
    return {"log": log, "battle_over": True, "winner_id": state.winner_id}


def _switch_turn(state: PvPState):
    state.current_turn = "b" if state.current_turn == "a" else "a"


# ── UI ─────────────────────────────────────────────────────────────────────────

def build_pvp_ui(state: PvPState, last_log: str = "") -> str:
    a = state.fighter_a
    b = state.fighter_b
    current_name = (state.a_name if state.current_turn == "a" else state.b_name)

    bet_line = f"\n💰 *Taruhan:* {state.bet:,} koin per orang" if state.bet > 0 else ""
    turn_indicator = f"\n\n🎮 *Giliran:* {current_name}" if state.status == "active" else ""

    return (
        f"⚔️ *BATTLE PvP — Turn {state.turn_count + 1}*{bet_line}\n"
        f"{'─' * 30}\n"
        f"🔵 *{a.trainer}*\n"
        f"   {a.name} (Lv.{a.level}){a.status_emoji}\n"
        f"   {hp_bar(a.current_hp, a.max_hp)}\n"
        f"   HP: {a.current_hp}/{a.max_hp}\n\n"
        f"🔴 *{b.trainer}*\n"
        f"   {b.name} (Lv.{b.level}){b.status_emoji}\n"
        f"   {hp_bar(b.current_hp, b.max_hp)}\n"
        f"   HP: {b.current_hp}/{b.max_hp}\n"
        f"{'─' * 30}"
        + (f"\n\n📋 {last_log}" if last_log else "")
        + turn_indicator
    )


def pvp_action_keyboard(state: PvPState) -> "InlineKeyboardMarkup":
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    a_id = state.a_id
    b_id = state.b_id
    cur = state.current_turn  # "a" or "b"
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⚔️ Serang",    callback_data=f"pvpb_atk_{a_id}_{b_id}"),
            InlineKeyboardButton("💊 Heal",      callback_data=f"pvpb_hl_{a_id}_{b_id}"),
        ],
        [
            InlineKeyboardButton("🏳️ Menyerah",  callback_data=f"pvpb_sur_{a_id}_{b_id}"),
        ],
    ])


def pvp_challenge_keyboard(a_id: int, b_id: int) -> "InlineKeyboardMarkup":
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Terima",  callback_data=f"pvp_acc_{a_id}_{b_id}"),
            InlineKeyboardButton("❌ Tolak",   callback_data=f"pvp_dec_{a_id}_{b_id}"),
        ],
    ])

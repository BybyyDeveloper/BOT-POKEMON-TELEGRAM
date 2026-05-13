from __future__ import annotations
import json
import random
import logging
import time
from dataclasses import dataclass, field
from typing import Optional

from services.pokemon_service import get_type_effectiveness
from config import RARITY_EXP, RARITY_COIN

logger = logging.getLogger(__name__)

STATUS_EFFECTS = ["burn", "poison", "paralysis", "sleep", "freeze"]
STATUS_EMOJI = {
    "burn": "🔥", "poison": "☠️", "paralysis": "⚡",
    "sleep": "💤", "freeze": "❄️",
}

# ─── Dataclasses ──────────────────────────────────────────────────────────────

@dataclass
class Fighter:
    name: str
    max_hp: int
    current_hp: int
    attack: int
    defense: int
    sp_atk: int
    sp_def: int
    speed: int
    types: list[str]
    moves: list[str]
    level: int = 1
    status: Optional[str] = None
    atk_boost: int = 0
    def_boost: int = 0
    evasion: float = 0.0
    accuracy: float = 1.0
    is_player: bool = True
    pokemon_db_id: Optional[int] = None


@dataclass
class BattleState:
    fighter_a: Fighter
    fighter_b: Fighter
    turn: int = 1
    log: list[str] = field(default_factory=list)
    finished: bool = False
    winner: Optional[str] = None
    chat_id: Optional[int] = None
    message_id: Optional[int] = None
    battle_type: str = "wild"
    started_at: int = field(default_factory=lambda: int(time.time()))


_active_battles: dict[int, BattleState] = {}


def get_battle(user_id: int) -> Optional[BattleState]:
    return _active_battles.get(user_id)


def set_battle(user_id: int, state: BattleState):
    _active_battles[user_id] = state


def remove_battle(user_id: int):
    _active_battles.pop(user_id, None)


# ─── Damage calculation ───────────────────────────────────────────────────────

def _calc_damage(attacker: Fighter, defender: Fighter, move_type: str = "normal") -> tuple[int, str]:
    base = max(5, attacker.attack - defender.defense // 2)
    variance = random.uniform(0.85, 1.0)
    is_crit = random.random() < (0.1 + attacker.level * 0.001)
    crit_mult = 1.5 if is_crit else 1.0
    type_mult = get_type_effectiveness(move_type, defender.types)
    boost = 1.0 + attacker.atk_boost * 0.25
    damage = int(base * variance * crit_mult * type_mult * boost)
    damage = max(1, damage)

    fx = ""
    if is_crit:
        fx += " 💥 *Critical Hit!*"
    if type_mult >= 2.0:
        fx += " 🔥 *Super Effective!*"
    elif type_mult == 0.0:
        damage = 0
        fx += " 🚫 *No Effect!*"
    elif type_mult < 1.0:
        fx += " 💨 *Not Very Effective...*"
    return damage, fx


def _apply_status_effect(fighter: Fighter) -> tuple[int, str]:
    if not fighter.status:
        return 0, ""
    if fighter.status == "burn":
        dmg = max(1, fighter.max_hp // 16)
        fighter.current_hp = max(0, fighter.current_hp - dmg)
        return dmg, f"🔥 {fighter.name} menderita burn! (-{dmg} HP)"
    if fighter.status == "poison":
        dmg = max(1, fighter.max_hp // 8)
        fighter.current_hp = max(0, fighter.current_hp - dmg)
        return dmg, f"☠️ {fighter.name} menderita poison! (-{dmg} HP)"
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
        return -1, f"❄️ {fighter.name} membeku dan tidak bisa bergerak!"
    return 0, ""


def _maybe_inflict_status(attacker: Fighter, defender: Fighter) -> str:
    if defender.status:
        return ""
    if random.random() < 0.15:
        atk_types = attacker.types
        if "fire" in atk_types and "burn" not in (defender.status or ""):
            defender.status = "burn"
            return f"\n🔥 {defender.name} terkena *Burn!*"
        if "electric" in atk_types:
            defender.status = "paralysis"
            return f"\n⚡ {defender.name} terkena *Paralysis!*"
        if "poison" in atk_types:
            defender.status = "poison"
            return f"\n☠️ {defender.name} terkena *Poison!*"
        if "ice" in atk_types:
            defender.status = "freeze"
            return f"\n❄️ {defender.name} terkena *Freeze!*"
    return ""


# ─── Turn logic ───────────────────────────────────────────────────────────────

def process_player_attack(state: BattleState) -> dict:
    attacker = state.fighter_a
    defender = state.fighter_b

    status_dmg, status_msg = _apply_status_effect(attacker)
    if status_dmg == -1:
        state.turn += 1
        return {
            "log": status_msg,
            "battle_over": False,
            "player_hp": attacker.current_hp,
            "enemy_hp": defender.current_hp,
        }

    move_type = random.choice(attacker.types) if attacker.types else "normal"
    dmg, fx_text = _calc_damage(attacker, defender, move_type)

    if random.random() < attacker.accuracy - defender.evasion:
        defender.current_hp = max(0, defender.current_hp - dmg)
        move_name = random.choice(attacker.moves) if attacker.moves else "Tackle"
        status_text = _maybe_inflict_status(attacker, defender)
        log = (
            f"⚔️ *{attacker.name}* menggunakan *{move_name.replace('-', ' ').title()}!*\n"
            f"💢 -{dmg} HP ke {defender.name}{fx_text}{status_text}"
        )
    else:
        log = f"😅 {attacker.name} meleset!"
        dmg = 0

    if status_msg:
        log = status_msg + "\n" + log

    result = {
        "log": log,
        "player_hp": attacker.current_hp,
        "enemy_hp": defender.current_hp,
        "battle_over": False,
    }

    if defender.current_hp <= 0:
        state.finished = True
        state.winner = "player"
        result["battle_over"] = True
        result["winner"] = "player"
        return result

    enemy_dmg, enemy_fx = _calc_damage(defender, attacker, random.choice(defender.types) if defender.types else "normal")
    if random.random() < 0.9:
        attacker.current_hp = max(0, attacker.current_hp - enemy_dmg)
        enemy_move = random.choice(defender.moves) if defender.moves else "Tackle"
        counter_status = _maybe_inflict_status(defender, attacker)
        log += (
            f"\n\n🐉 *{defender.name}* balas dengan *{enemy_move.replace('-', ' ').title()}!*\n"
            f"💢 -{enemy_dmg} HP ke {attacker.name}{enemy_fx}{counter_status}"
        )

    result["log"] = log
    result["player_hp"] = attacker.current_hp
    result["enemy_hp"] = defender.current_hp

    if attacker.current_hp <= 0:
        state.finished = True
        state.winner = "enemy"
        result["battle_over"] = True
        result["winner"] = "enemy"

    state.turn += 1
    return result


def process_player_run(state: BattleState) -> dict:
    speed_ratio = state.fighter_a.speed / max(1, state.fighter_b.speed)
    escape_chance = min(0.9, 0.5 + speed_ratio * 0.2)
    if random.random() < escape_chance:
        state.finished = True
        state.winner = "run"
        return {"success": True, "log": "🏃 Kamu berhasil kabur!"}

    enemy_dmg, _ = _calc_damage(state.fighter_b, state.fighter_a)
    state.fighter_a.current_hp = max(0, state.fighter_a.current_hp - enemy_dmg)
    if state.fighter_a.current_hp <= 0:
        state.finished = True
        state.winner = "enemy"
        return {
            "success": False,
            "battle_over": True,
            "winner": "enemy",
            "log": f"😰 Gagal kabur! {state.fighter_b.name} menyerang! (-{enemy_dmg} HP)\n😵 {state.fighter_a.name} pingsan!",
            "player_hp": 0,
            "enemy_hp": state.fighter_b.current_hp,
        }
    return {
        "success": False,
        "log": f"😰 Gagal kabur! {state.fighter_b.name} menyerang! (-{enemy_dmg} HP)",
        "player_hp": state.fighter_a.current_hp,
        "enemy_hp": state.fighter_b.current_hp,
    }


def process_player_heal(state: BattleState) -> dict:
    heal_amount = int(state.fighter_a.max_hp * 0.3)
    old_hp = state.fighter_a.current_hp
    state.fighter_a.current_hp = min(state.fighter_a.max_hp, old_hp + heal_amount)
    actual_heal = state.fighter_a.current_hp - old_hp
    log = f"💊 {state.fighter_a.name} memulihkan +{actual_heal} HP!"

    enemy_dmg, enemy_fx = _calc_damage(state.fighter_b, state.fighter_a)
    state.fighter_a.current_hp = max(0, state.fighter_a.current_hp - enemy_dmg)
    enemy_move = random.choice(state.fighter_b.moves) if state.fighter_b.moves else "Tackle"
    log += f"\n🐉 {state.fighter_b.name} menggunakan {enemy_move}! -{enemy_dmg} HP{enemy_fx}"

    result = {
        "log": log,
        "player_hp": state.fighter_a.current_hp,
        "enemy_hp": state.fighter_b.current_hp,
        "battle_over": False,
    }
    if state.fighter_a.current_hp <= 0:
        state.finished = True
        state.winner = "enemy"
        result["battle_over"] = True
        result["winner"] = "enemy"
    state.turn += 1
    return result


def calculate_battle_rewards(state: BattleState, wild_data: dict) -> dict:
    from systems.event_system import get_event_multiplier
    rarity = wild_data.get("rarity", "common")
    battle_mult = get_event_multiplier("battle_mult", 1.0)
    exp_mult = get_event_multiplier("exp_mult", 1.0)
    coin_mult = get_event_multiplier("coin_mult", 1.0)

    player_level = state.fighter_a.level
    wild_level = state.fighter_b.level
    level_bonus = max(0, wild_level - player_level)

    base_exp = RARITY_EXP.get(rarity, 30)
    exp = int((base_exp + state.turn * 5 + player_level * 8 + level_bonus * 15) * battle_mult * exp_mult)
    coin = int((RARITY_COIN.get(rarity, 20) + state.turn + wild_level) * battle_mult * coin_mult)
    return {"exp": exp, "coin": coin}


def build_battle_ui(state: BattleState, extra_log: str = "") -> str:
    a = state.fighter_a
    b = state.fighter_b
    from systems.level_system import hp_bar

    status_a = f" {STATUS_EMOJI.get(a.status, '')}" if a.status else ""
    status_b = f" {STATUS_EMOJI.get(b.status, '')}" if b.status else ""

    return (
        f"⚔️ *BATTLE — Turn {state.turn}*\n"
        f"{'─' * 28}\n"
        f"🔵 *{a.name}* (Lv.{a.level}){status_a}\n"
        f"{hp_bar(a.current_hp, a.max_hp)}\n\n"
        f"🔴 *{b.name}* (Lv.{b.level}){status_b}\n"
        f"{hp_bar(b.current_hp, b.max_hp)}\n"
        f"{'─' * 28}\n"
        + (f"\n{extra_log}\n" if extra_log else "")
    )

"""Real Pokemon battle engine with proper damage formula, status effects, and weather."""
from __future__ import annotations
import random
import logging
from dataclasses import dataclass, field
from typing import Optional

from services.pokemon_service import get_type_effectiveness
from config import TYPE_CHART

logger = logging.getLogger(__name__)

STATUS_EMOJI = {
    "burn": "🔥", "poison": "☠️", "paralysis": "⚡",
    "sleep": "💤", "freeze": "❄️", "confusion": "😵",
    "badly_poison": "💀",
}

WEATHER_EMOJI = {
    "sunny": "☀️", "rain": "🌧️", "sandstorm": "🌪️",
    "hail": "❄️", "fog": "🌫️", "none": "",
}

STAT_STAGE_MULT = {
    -6: 0.25, -5: 0.28, -4: 0.33, -3: 0.40,
    -2: 0.50, -1: 0.66,  0: 1.00,  1: 1.50,
     2: 2.00,  3: 2.50,  4: 3.00,  5: 3.50,
     6: 4.00,
}

NATURE_MODIFIERS: dict[str, tuple[str, str]] = {
    "hardy": ("", ""), "lonely": ("atk", "def"), "brave": ("atk", "spd"),
    "adamant": ("atk", "spatk"), "naughty": ("atk", "spdef"),
    "bold": ("def", "atk"), "docile": ("", ""), "relaxed": ("def", "spd"),
    "impish": ("def", "spatk"), "lax": ("def", "spdef"),
    "timid": ("spd", "atk"), "hasty": ("spd", "def"), "serious": ("", ""),
    "jolly": ("spd", "spatk"), "naive": ("spd", "spdef"),
    "modest": ("spatk", "atk"), "mild": ("spatk", "def"),
    "quiet": ("spatk", "spd"), "bashful": ("", ""), "rash": ("spatk", "spdef"),
    "calm": ("spdef", "atk"), "gentle": ("spdef", "def"),
    "sassy": ("spdef", "spd"), "careful": ("spdef", "spatk"), "quirky": ("", ""),
}


def _nature_mult(nature: str, stat: str) -> float:
    boost, reduce = NATURE_MODIFIERS.get(nature, ("", ""))
    if stat == boost:
        return 1.1
    if stat == reduce:
        return 0.9
    return 1.0


@dataclass
class MoveResult:
    move_name: str
    damage: int
    crit: bool
    type_mult: float
    missed: bool
    status_inflicted: Optional[str]
    log_lines: list[str] = field(default_factory=list)
    recoil: int = 0


@dataclass
class BattleFighter:
    name: str
    max_hp: int
    current_hp: int
    atk: int
    def_: int
    spatk: int
    spdef: int
    spd: int
    types: list[str]
    moves: list[dict]
    level: int = 1
    nature: str = "hardy"
    status: Optional[str] = None
    confusion_turns: int = 0
    atk_stage: int = 0
    def_stage: int = 0
    spatk_stage: int = 0
    spdef_stage: int = 0
    spd_stage: int = 0
    poison_counter: int = 0
    sleep_turns: int = 0
    is_player: bool = True
    pokemon_db_id: Optional[int] = None

    def effective_atk(self) -> int:
        base = int(self.atk * _nature_mult(self.nature, "atk"))
        return int(base * STAT_STAGE_MULT.get(self.atk_stage, 1.0))

    def effective_def(self) -> int:
        base = int(self.def_ * _nature_mult(self.nature, "def"))
        return int(base * STAT_STAGE_MULT.get(self.def_stage, 1.0))

    def effective_spatk(self) -> int:
        base = int(self.spatk * _nature_mult(self.nature, "spatk"))
        return int(base * STAT_STAGE_MULT.get(self.spatk_stage, 1.0))

    def effective_spdef(self) -> int:
        base = int(self.spdef * _nature_mult(self.nature, "spdef"))
        return int(base * STAT_STAGE_MULT.get(self.spdef_stage, 1.0))

    def effective_spd(self) -> int:
        base = int(self.spd * _nature_mult(self.nature, "spd"))
        return int(base * STAT_STAGE_MULT.get(self.spd_stage, 1.0))

    def hp_percent(self) -> float:
        return self.current_hp / max(1, self.max_hp)

    def is_fainted(self) -> bool:
        return self.current_hp <= 0

    def take_damage(self, amount: int):
        self.current_hp = max(0, self.current_hp - amount)

    def heal(self, amount: int):
        self.current_hp = min(self.max_hp, self.current_hp + amount)


@dataclass
class EngineState:
    fighter_a: BattleFighter
    fighter_b: BattleFighter
    turn: int = 1
    weather: str = "none"
    weather_turns: int = 0
    log: list[str] = field(default_factory=list)
    finished: bool = False
    winner: Optional[str] = None
    battle_type: str = "wild"
    chat_id: Optional[int] = None
    message_id: Optional[int] = None


_active_battles: dict[int, EngineState] = {}


def get_engine_battle(user_id: int) -> Optional[EngineState]:
    return _active_battles.get(user_id)


def set_engine_battle(user_id: int, state: EngineState):
    _active_battles[user_id] = state


def remove_engine_battle(user_id: int):
    _active_battles.pop(user_id, None)


def _calc_real_damage(
    attacker: BattleFighter,
    defender: BattleFighter,
    move: dict,
    weather: str = "none"
) -> MoveResult:
    move_name = move.get("name", "tackle")
    power = move.get("power", 40) or 40
    move_type = move.get("type", "normal")
    accuracy = move.get("accuracy", 100) or 100
    damage_class = move.get("damage_class", "physical")

    missed = random.random() > (accuracy / 100)
    if missed:
        return MoveResult(move_name=move_name, damage=0, crit=False,
                          type_mult=1.0, missed=True, status_inflicted=None,
                          log_lines=[f"😅 {attacker.name} meleset!"])

    if damage_class == "physical":
        a_stat = attacker.effective_atk()
        d_stat = defender.effective_def()
    elif damage_class == "special":
        a_stat = attacker.effective_spatk()
        d_stat = defender.effective_spdef()
    else:
        return MoveResult(move_name=move_name, damage=0, crit=False,
                          type_mult=1.0, missed=False, status_inflicted=None,
                          log_lines=[])

    level_factor = (2 * attacker.level / 5) + 2
    raw = (level_factor * power * a_stat / d_stat) / 50 + 2

    crit_chance = 0.0417
    is_crit = random.random() < crit_chance
    crit_mult = 1.5 if is_crit else 1.0

    stab = 1.5 if move_type in attacker.types else 1.0

    type_mult = get_type_effectiveness(move_type, defender.types)

    weather_mult = 1.0
    if weather == "sunny":
        if move_type == "fire":
            weather_mult = 1.5
        elif move_type == "water":
            weather_mult = 0.5
    elif weather == "rain":
        if move_type == "water":
            weather_mult = 1.5
        elif move_type == "fire":
            weather_mult = 0.5

    rand_mult = random.uniform(0.85, 1.0)

    damage = int(raw * crit_mult * stab * type_mult * weather_mult * rand_mult)
    damage = max(1, damage)
    if type_mult == 0:
        damage = 0

    recoil = 0
    recoil_moves = {"take-down": 0.25, "double-edge": 0.33, "brave-bird": 0.33,
                    "flare-blitz": 0.33, "head-smash": 0.5, "volt-tackle": 0.33}
    if move_name in recoil_moves:
        recoil = int(damage * recoil_moves[move_name])

    log_lines = []
    display_name = move_name.replace("-", " ").title()
    log_lines.append(f"⚔️ *{attacker.name}* menggunakan *{display_name}!*")

    if type_mult >= 2.0:
        log_lines.append(f"🔥 *Super Efektif!* (x{type_mult})")
    elif type_mult == 0.0:
        log_lines.append("🚫 *Tidak Berpengaruh!*")
    elif type_mult < 1.0:
        log_lines.append(f"💨 *Kurang Efektif...* (x{type_mult})")
    if is_crit:
        log_lines.append("💥 *Critical Hit!*")
    if damage > 0:
        log_lines.append(f"💢 -{damage} HP ke {defender.name}")

    status_inflicted = None
    if type_mult > 0 and not defender.status:
        effect_chance = move.get("effect_chance", 0) or 0
        effect = move.get("effect", "") or ""
        if effect_chance > 0 and random.random() < (effect_chance / 100):
            if "paralyze" in effect or "paralysis" in effect:
                defender.status = "paralysis"
                status_inflicted = "paralysis"
                log_lines.append(f"⚡ *{defender.name}* terkena *Paralysis!*")
            elif "burn" in effect:
                defender.status = "burn"
                status_inflicted = "burn"
                log_lines.append(f"🔥 *{defender.name}* terkena *Burn!*")
            elif "poison" in effect:
                defender.status = "poison"
                status_inflicted = "poison"
                log_lines.append(f"☠️ *{defender.name}* terkena *Poison!*")
            elif "freeze" in effect:
                defender.status = "freeze"
                status_inflicted = "freeze"
                log_lines.append(f"❄️ *{defender.name}* terkena *Freeze!*")
            elif "sleep" in effect:
                defender.status = "sleep"
                defender.sleep_turns = random.randint(1, 3)
                status_inflicted = "sleep"
                log_lines.append(f"💤 *{defender.name}* terkena *Sleep!*")
        elif move_type == "fire" and not defender.status and random.random() < 0.1:
            defender.status = "burn"
            status_inflicted = "burn"
            log_lines.append(f"🔥 *{defender.name}* terkena *Burn!*")
        elif move_type == "electric" and not defender.status and random.random() < 0.1:
            defender.status = "paralysis"
            status_inflicted = "paralysis"
            log_lines.append(f"⚡ *{defender.name}* terkena *Paralysis!*")
        elif move_type == "poison" and not defender.status and random.random() < 0.15:
            defender.status = "poison"
            status_inflicted = "poison"
            log_lines.append(f"☠️ *{defender.name}* terkena *Poison!*")
        elif move_type == "ice" and not defender.status and random.random() < 0.1:
            defender.status = "freeze"
            status_inflicted = "freeze"
            log_lines.append(f"❄️ *{defender.name}* terkena *Freeze!*")

    return MoveResult(
        move_name=move_name, damage=damage, crit=is_crit, type_mult=type_mult,
        missed=False, status_inflicted=status_inflicted,
        log_lines=log_lines, recoil=recoil,
    )


def _apply_end_of_turn_status(fighter: BattleFighter, weather: str = "none") -> list[str]:
    lines = []
    if not fighter.status and weather not in ("sandstorm", "hail"):
        return lines

    if fighter.status == "burn":
        dmg = max(1, fighter.max_hp // 16)
        fighter.take_damage(dmg)
        lines.append(f"🔥 {fighter.name} menderita *Burn!* (-{dmg} HP)")

    elif fighter.status == "poison":
        dmg = max(1, fighter.max_hp // 8)
        fighter.take_damage(dmg)
        lines.append(f"☠️ {fighter.name} menderita *Poison!* (-{dmg} HP)")

    elif fighter.status == "badly_poison":
        fighter.poison_counter += 1
        dmg = max(1, (fighter.max_hp * fighter.poison_counter) // 16)
        fighter.take_damage(dmg)
        lines.append(f"💀 {fighter.name} menderita *Toxic!* (-{dmg} HP)")

    if weather == "sandstorm" and "rock" not in fighter.types and "steel" not in fighter.types and "ground" not in fighter.types:
        dmg = max(1, fighter.max_hp // 16)
        fighter.take_damage(dmg)
        lines.append(f"🌪️ {fighter.name} tersapu *Sandstorm!* (-{dmg} HP)")
    elif weather == "hail" and "ice" not in fighter.types:
        dmg = max(1, fighter.max_hp // 16)
        fighter.take_damage(dmg)
        lines.append(f"🌨️ {fighter.name} terkena *Hail!* (-{dmg} HP)")

    return lines


def _check_status_before_move(fighter: BattleFighter) -> tuple[bool, list[str]]:
    """Returns (can_move, log_lines)."""
    lines = []
    if not fighter.status:
        return True, lines

    if fighter.status == "paralysis":
        if random.random() < 0.25:
            lines.append(f"⚡ {fighter.name} lumpuh dan tidak bisa bergerak!")
            return False, lines

    elif fighter.status == "sleep":
        if fighter.sleep_turns > 0:
            fighter.sleep_turns -= 1
            lines.append(f"💤 {fighter.name} sedang tidur... (sisa {fighter.sleep_turns} turn)")
            return False, lines
        else:
            fighter.status = None
            lines.append(f"💤 {fighter.name} terbangun!")

    elif fighter.status == "freeze":
        if random.random() < 0.20:
            fighter.status = None
            lines.append(f"❄️ {fighter.name} mencair!")
        else:
            lines.append(f"❄️ {fighter.name} membeku dan tidak bisa bergerak!")
            return False, lines

    if fighter.confusion_turns > 0:
        fighter.confusion_turns -= 1
        if random.random() < 0.33:
            self_dmg = max(1, fighter.max_hp // 10)
            fighter.take_damage(self_dmg)
            lines.append(f"😵 {fighter.name} menyerang dirinya sendiri dalam kebingungan! (-{self_dmg} HP)")
            return False, lines

    return True, lines


def _ai_choose_move(ai: BattleFighter, target: BattleFighter) -> dict:
    """AI chooses best move based on type effectiveness and HP."""
    if not ai.moves:
        return {"name": "tackle", "type": "normal", "power": 40, "accuracy": 100, "damage_class": "physical", "effect": "", "effect_chance": 0}

    best_move = None
    best_score = -1

    for move in ai.moves:
        if move.get("current_pp", 1) <= 0:
            continue
        move_type = move.get("type", "normal")
        power = move.get("power") or 0
        if power == 0:
            continue
        type_mult = get_type_effectiveness(move_type, target.types)
        stab = 1.5 if move_type in ai.types else 1.0
        hp_factor = 1.5 if ai.hp_percent() < 0.3 else 1.0
        score = power * type_mult * stab * hp_factor
        if score > best_score:
            best_score = score
            best_move = move

    if not best_move:
        valid = [m for m in ai.moves if m.get("power", 0) > 0]
        best_move = random.choice(valid) if valid else ai.moves[0]

    return best_move


def process_turn(state: EngineState, player_move: dict) -> dict:
    """Process one full battle turn and return result dict."""
    a = state.fighter_a
    b = state.fighter_b
    log = []

    can_a_move, pre_a = _check_status_before_move(a)
    log.extend(pre_a)

    a_result = None
    if can_a_move and not a.is_fainted():
        a_result = _calc_real_damage(a, b, player_move, state.weather)
        log.extend(a_result.log_lines)
        if not a_result.missed:
            b.take_damage(a_result.damage)
            if a_result.recoil > 0:
                a.take_damage(a_result.recoil)
                log.append(f"💥 {a.name} terkena recoil! (-{a_result.recoil} HP)")

    if b.is_fainted():
        state.finished = True
        state.winner = "player"
        state.turn += 1
        return _build_result(state, log, a_result)

    eot_a = _apply_end_of_turn_status(a, state.weather)
    log.extend(eot_a)
    if a.is_fainted():
        state.finished = True
        state.winner = "enemy"
        state.turn += 1
        return _build_result(state, log, a_result)

    ai_move = _ai_choose_move(b, a)
    can_b_move, pre_b = _check_status_before_move(b)
    log.extend(pre_b)

    b_result = None
    if can_b_move and not b.is_fainted():
        b_result = _calc_real_damage(b, a, ai_move, state.weather)
        log.extend(b_result.log_lines)
        if not b_result.missed:
            a.take_damage(b_result.damage)
            if b_result.recoil > 0:
                b.take_damage(b_result.recoil)

    eot_b = _apply_end_of_turn_status(b, state.weather)
    log.extend(eot_b)

    if a.is_fainted():
        state.finished = True
        state.winner = "enemy"
    elif b.is_fainted():
        state.finished = True
        state.winner = "player"

    if state.turn >= 50:
        state.finished = True
        state.winner = "draw"

    state.turn += 1
    return _build_result(state, log, a_result)


def _build_result(state: EngineState, log: list[str], a_result=None) -> dict:
    a = state.fighter_a
    b = state.fighter_b
    return {
        "log": "\n".join(log),
        "player_hp": a.current_hp,
        "enemy_hp": b.current_hp,
        "player_max_hp": a.max_hp,
        "enemy_max_hp": b.max_hp,
        "battle_over": state.finished,
        "winner": state.winner,
        "turn": state.turn,
        "player_status": a.status,
        "enemy_status": b.status,
        "move_used": a_result.move_name if a_result else "tackle",
    }


def process_run(state: EngineState) -> dict:
    a = state.fighter_a
    b = state.fighter_b
    spd_ratio = a.effective_spd() / max(1, b.effective_spd())
    escape_chance = min(0.9, 0.4 + spd_ratio * 0.3)
    if random.random() < escape_chance:
        state.finished = True
        state.winner = "run"
        return {"success": True, "log": "🏃 Kamu berhasil kabur!", "battle_over": True, "winner": "run",
                "player_hp": a.current_hp, "enemy_hp": b.current_hp}

    ai_move = _ai_choose_move(b, a)
    b_result = _calc_real_damage(b, a, ai_move, state.weather)
    if not b_result.missed:
        a.take_damage(b_result.damage)
    log_parts = ["😰 Gagal kabur!"] + b_result.log_lines
    if a.is_fainted():
        state.finished = True
        state.winner = "enemy"
        log_parts.append(f"😵 {a.name} pingsan!")
    state.turn += 1
    return {
        "success": False,
        "log": "\n".join(log_parts),
        "battle_over": state.finished,
        "winner": state.winner,
        "player_hp": a.current_hp,
        "enemy_hp": b.current_hp,
    }


def process_heal_action(state: EngineState) -> dict:
    a = state.fighter_a
    b = state.fighter_b
    heal_amt = int(a.max_hp * 0.3)
    a.heal(heal_amt)
    log = [f"💊 {a.name} memulihkan +{heal_amt} HP!"]

    ai_move = _ai_choose_move(b, a)
    can_b, pre_b = _check_status_before_move(b)
    log.extend(pre_b)
    if can_b:
        b_result = _calc_real_damage(b, a, ai_move, state.weather)
        log.extend(b_result.log_lines)
        if not b_result.missed:
            a.take_damage(b_result.damage)

    eot_a = _apply_end_of_turn_status(a, state.weather)
    log.extend(eot_a)
    eot_b = _apply_end_of_turn_status(b, state.weather)
    log.extend(eot_b)

    if a.is_fainted():
        state.finished = True
        state.winner = "enemy"
    elif b.is_fainted():
        state.finished = True
        state.winner = "player"

    state.turn += 1
    return {
        "log": "\n".join(log),
        "player_hp": a.current_hp,
        "enemy_hp": b.current_hp,
        "player_max_hp": a.max_hp,
        "enemy_max_hp": b.max_hp,
        "battle_over": state.finished,
        "winner": state.winner,
        "turn": state.turn,
    }


def build_engine_battle_ui(state: EngineState, extra_log: str = "") -> str:
    from systems.level_system import hp_bar
    a = state.fighter_a
    b = state.fighter_b
    status_a = f" {STATUS_EMOJI.get(a.status, '')}" if a.status else ""
    status_b = f" {STATUS_EMOJI.get(b.status, '')}" if b.status else ""
    weather_line = ""
    if state.weather and state.weather != "none":
        we = WEATHER_EMOJI.get(state.weather, "")
        weather_line = f"\n{we} Cuaca: *{state.weather.title()}*"

    moves_text = ""
    if a.moves:
        move_lines = []
        for i, m in enumerate(a.moves[:4], 1):
            pp_cur = m.get("current_pp", m.get("pp", "?"))
            pp_max = m.get("max_pp", m.get("pp", "?"))
            move_lines.append(f"  `{i}.` {m['name'].replace('-',' ').title()} ({pp_cur}/{pp_max} PP)")
        moves_text = "\n📖 *Moves:*\n" + "\n".join(move_lines)

    return (
        f"⚔️ *BATTLE — Turn {state.turn}*{weather_line}\n"
        f"{'─' * 28}\n"
        f"🔵 *{a.name}* (Lv.{a.level}){status_a}\n"
        f"{hp_bar(a.current_hp, a.max_hp)} {a.current_hp}/{a.max_hp}\n\n"
        f"🔴 *{b.name}* (Lv.{b.level}){status_b}\n"
        f"{hp_bar(b.current_hp, b.max_hp)} {b.current_hp}/{b.max_hp}\n"
        f"{'─' * 28}\n"
        f"{moves_text}\n"
        + (f"\n{extra_log}\n" if extra_log else "")
    )


def calculate_battle_rewards(state: EngineState, wild_data: dict) -> dict:
    from systems.event_system import get_event_multiplier
    from config import RARITY_EXP, RARITY_COIN
    rarity = wild_data.get("rarity", "common")
    exp_mult = get_event_multiplier("exp_mult", 1.0)
    coin_mult = get_event_multiplier("coin_mult", 1.0)
    battle_mult = get_event_multiplier("battle_mult", 1.0)

    player_level = state.fighter_a.level
    wild_level = state.fighter_b.level
    level_bonus = max(0, wild_level - player_level)

    base_exp = RARITY_EXP.get(rarity, 30)
    exp = int((base_exp + state.turn * 5 + player_level * 8 + level_bonus * 15) * battle_mult * exp_mult)
    coin = int((RARITY_COIN.get(rarity, 20) + state.turn + wild_level) * battle_mult * coin_mult)
    exp = max(10, exp)
    coin = max(5, coin)
    return {"exp": exp, "coin": coin}

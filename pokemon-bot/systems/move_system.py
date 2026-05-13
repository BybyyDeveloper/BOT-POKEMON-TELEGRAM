"""Move system: assign, learn, forget, TM usage."""
from __future__ import annotations
import json
import random
import logging
from typing import Optional

from database.engine import get_session
from database.models import Pokemon, LearnedMove, User
from systems.api_cache import fetch_move_data, fetch_pokemon_move_pool, TM_MOVES

logger = logging.getLogger(__name__)

DEFAULT_MOVES_BY_TYPE: dict[str, list[str]] = {
    "fire":     ["ember", "flame-charge", "flamethrower"],
    "water":    ["water-gun", "bubble", "surf"],
    "grass":    ["vine-whip", "razor-leaf", "energy-ball"],
    "electric": ["thunder-shock", "spark", "thunderbolt"],
    "ice":      ["powder-snow", "ice-shard", "ice-beam"],
    "fighting": ["karate-chop", "low-kick", "close-combat"],
    "poison":   ["poison-sting", "sludge", "sludge-bomb"],
    "ground":   ["mud-slap", "bulldoze", "earthquake"],
    "flying":   ["gust", "wing-attack", "aerial-ace"],
    "psychic":  ["confusion", "psybeam", "psychic"],
    "bug":      ["bug-bite", "signal-beam", "x-scissor"],
    "rock":     ["rock-throw", "rock-slide", "stone-edge"],
    "ghost":    ["lick", "shadow-sneak", "shadow-ball"],
    "dragon":   ["dragon-rage", "dragon-breath", "draco-meteor"],
    "dark":     ["bite", "crunch", "dark-pulse"],
    "steel":    ["metal-claw", "iron-tail", "flash-cannon"],
    "fairy":    ["fairy-wind", "moonblast", "dazzling-gleam"],
    "normal":   ["tackle", "scratch", "quick-attack", "body-slam"],
}

STARTER_MOVE_BY_LEVEL = [
    (1, "tackle"), (1, "scratch"), (5, "quick-attack"),
    (10, "headbutt"), (15, "body-slam"),
]


def get_starter_moves(types: list[str], level: int = 1) -> list[str]:
    """Get 2-4 starter moves based on type and level."""
    moves = set()
    primary_type = types[0] if types else "normal"
    type_moves = DEFAULT_MOVES_BY_TYPE.get(primary_type, DEFAULT_MOVES_BY_TYPE["normal"])
    moves.add(type_moves[0])
    moves.add("tackle")
    if level >= 5:
        moves.add("quick-attack")
    if len(type_moves) > 1 and level >= 10:
        moves.add(type_moves[1])
    return list(moves)[:4]


def init_pokemon_moves(pokemon_db_id: int, pokemon_types: list[str], level: int = 1):
    """Initialize moves for a newly caught pokemon."""
    starter = get_starter_moves(pokemon_types, level)
    with get_session() as session:
        for i, move_name in enumerate(starter[:4]):
            move_data = fetch_move_data(move_name)
            pp = move_data["pp"] if move_data else 20
            existing = session.query(LearnedMove).filter_by(
                pokemon_db_id=pokemon_db_id, move_name=move_name
            ).first()
            if not existing:
                lm = LearnedMove(
                    pokemon_db_id=pokemon_db_id,
                    move_name=move_name,
                    current_pp=pp,
                    max_pp=pp,
                    slot=i,
                    is_active=True,
                )
                session.add(lm)


def get_pokemon_active_moves(pokemon_db_id: int) -> list[dict]:
    """Get the 4 active moves of a pokemon."""
    with get_session() as session:
        moves = (
            session.query(LearnedMove)
            .filter_by(pokemon_db_id=pokemon_db_id, is_active=True)
            .order_by(LearnedMove.slot)
            .limit(4)
            .all()
        )
        result = []
        for m in moves:
            md = fetch_move_data(m.move_name)
            result.append({
                "name": m.move_name,
                "display_name": m.move_name.replace("-", " ").title(),
                "current_pp": m.current_pp,
                "max_pp": m.max_pp,
                "type": md["type"] if md else "normal",
                "power": md["power"] if md else 40,
                "accuracy": md["accuracy"] if md else 100,
                "damage_class": md["damage_class"] if md else "physical",
                "effect": md["effect"] if md else "",
                "effect_chance": md["effect_chance"] if md else 0,
                "slot": m.slot,
            })
        return result


def get_pokemon_all_moves(pokemon_db_id: int) -> list[dict]:
    """Get all learned moves including inactive."""
    with get_session() as session:
        moves = session.query(LearnedMove).filter_by(pokemon_db_id=pokemon_db_id).all()
        result = []
        for m in moves:
            md = fetch_move_data(m.move_name)
            result.append({
                "name": m.move_name,
                "display_name": m.move_name.replace("-", " ").title(),
                "current_pp": m.current_pp,
                "max_pp": m.max_pp,
                "type": md["type"] if md else "normal",
                "power": md["power"] if md else 40,
                "slot": m.slot,
                "is_active": m.is_active,
            })
        return result


def set_active_move(pokemon_db_id: int, move_name: str, slot: int) -> tuple[bool, str]:
    """Set a move to active slot (0-3)."""
    if slot < 0 or slot > 3:
        return False, "Slot harus antara 1-4"
    with get_session() as session:
        learned = session.query(LearnedMove).filter_by(
            pokemon_db_id=pokemon_db_id, move_name=move_name
        ).first()
        if not learned:
            return False, f"Pokemon belum menguasai move *{move_name}*"

        old_in_slot = session.query(LearnedMove).filter_by(
            pokemon_db_id=pokemon_db_id, slot=slot, is_active=True
        ).first()
        if old_in_slot and old_in_slot.move_name != move_name:
            old_in_slot.is_active = False

        learned.slot = slot
        learned.is_active = True
        return True, f"Move *{move_name.replace('-',' ').title()}* dipasang di slot {slot + 1}"


def forget_move(pokemon_db_id: int, move_name: str) -> tuple[bool, str]:
    """Remove a move from active slots."""
    with get_session() as session:
        learned = session.query(LearnedMove).filter_by(
            pokemon_db_id=pokemon_db_id, move_name=move_name
        ).first()
        if not learned:
            return False, "Move tidak ditemukan"
        active_count = session.query(LearnedMove).filter_by(
            pokemon_db_id=pokemon_db_id, is_active=True
        ).count()
        if active_count <= 1:
            return False, "Pokemon harus memiliki minimal 1 move aktif"
        learned.is_active = False
        learned.slot = -1
        return True, f"Move *{move_name.replace('-',' ').title()}* dilupakan"


def use_tm_on_pokemon(user: User, pokemon: Pokemon, tm_type: str) -> tuple[bool, str]:
    """Use a TM item to teach a pokemon a new move."""
    import json as _json
    inv = _json.loads(user.inventory or "{}")
    if inv.get(tm_type, 0) < 1:
        return False, f"Kamu tidak punya {tm_type.replace('_', ' ').upper()}"

    move_pool = TM_MOVES.get(tm_type, [])
    if not move_pool:
        return False, "TM tidak valid"

    pokemon_types = pokemon.types.split(",")
    candidates = []
    for m in move_pool:
        md = fetch_move_data(m)
        if md:
            md_type = md.get("type", "normal")
            if md_type in pokemon_types:
                candidates.insert(0, m)
            else:
                candidates.append(m)

    if not candidates:
        candidates = move_pool

    learned_names = []
    with get_session() as session:
        existing = session.query(LearnedMove).filter_by(pokemon_db_id=pokemon.id).all()
        learned_names = [e.move_name for e in existing]

    new_candidates = [m for m in candidates if m not in learned_names]
    if not new_candidates:
        new_candidates = candidates

    chosen = random.choice(new_candidates)
    move_data = fetch_move_data(chosen)
    pp = move_data["pp"] if move_data else 20

    with get_session() as session:
        existing = session.query(LearnedMove).filter_by(
            pokemon_db_id=pokemon.id, move_name=chosen
        ).first()
        if not existing:
            active_count = session.query(LearnedMove).filter_by(
                pokemon_db_id=pokemon.id, is_active=True
            ).count()
            lm = LearnedMove(
                pokemon_db_id=pokemon.id,
                move_name=chosen,
                current_pp=pp,
                max_pp=pp,
                slot=active_count if active_count < 4 else -1,
                is_active=active_count < 4,
            )
            session.add(lm)

        db_user = session.get(User, user.id)
        if db_user:
            user_inv = _json.loads(db_user.inventory or "{}")
            user_inv[tm_type] = max(0, user_inv.get(tm_type, 0) - 1)
            db_user.inventory = _json.dumps(user_inv)

    display = chosen.replace("-", " ").title()
    return True, f"✅ *{pokemon.nickname or pokemon.name}* mempelajari *{display}*!"


def restore_pp_for_pokemon(pokemon_db_id: int):
    """Restore all PP to max (after rest/heal)."""
    with get_session() as session:
        moves = session.query(LearnedMove).filter_by(pokemon_db_id=pokemon_db_id).all()
        for m in moves:
            m.current_pp = m.max_pp


def consume_pp(pokemon_db_id: int, move_name: str) -> bool:
    """Reduce PP for a used move. Returns False if no PP left."""
    with get_session() as session:
        m = session.query(LearnedMove).filter_by(
            pokemon_db_id=pokemon_db_id, move_name=move_name
        ).first()
        if not m:
            return True
        if m.current_pp <= 0:
            return False
        m.current_pp -= 1
        return True

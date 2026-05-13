"""Cached async-safe PokeAPI requests for move data."""
from __future__ import annotations
import time
import logging
import requests
from cachetools import TTLCache

logger = logging.getLogger(__name__)

_move_cache: TTLCache = TTLCache(maxsize=1000, ttl=86400)
_pokemon_move_pool_cache: TTLCache = TTLCache(maxsize=500, ttl=3600)


def fetch_move_data(move_name: str) -> dict | None:
    """Fetch move data from PokeAPI with in-memory cache then DB cache."""
    key = move_name.lower().replace(" ", "-")
    if key in _move_cache:
        return _move_cache[key]

    from database.engine import get_session
    from database.models import MoveData

    with get_session() as session:
        cached = session.query(MoveData).filter_by(name=key).first()
        if cached:
            data = {
                "id": cached.id,
                "name": cached.name,
                "type": cached.type_,
                "power": cached.power,
                "accuracy": cached.accuracy,
                "pp": cached.pp,
                "damage_class": cached.damage_class,
                "effect": cached.effect,
                "effect_chance": cached.effect_chance,
                "priority": cached.priority,
            }
            _move_cache[key] = data
            return data

    for attempt in range(3):
        try:
            resp = requests.get(
                f"https://pokeapi.co/api/v2/move/{key}",
                timeout=10
            )
            if resp.status_code != 200:
                break
            d = resp.json()
            effect_entries = d.get("effect_entries", [])
            effect_text = ""
            for e in effect_entries:
                if e.get("language", {}).get("name") == "en":
                    effect_text = e.get("short_effect", "")
                    break

            data = {
                "id": d["id"],
                "name": key,
                "type": d["type"]["name"],
                "power": d.get("power") or 0,
                "accuracy": d.get("accuracy") or 100,
                "pp": d.get("pp") or 20,
                "damage_class": d.get("damage_class", {}).get("name", "physical"),
                "effect": effect_text,
                "effect_chance": d.get("effect_chance") or 0,
                "priority": d.get("priority") or 0,
            }

            with get_session() as session:
                existing = session.query(MoveData).filter_by(name=key).first()
                if not existing:
                    mv = MoveData(
                        id=data["id"],
                        name=key,
                        type_=data["type"],
                        power=data["power"],
                        accuracy=data["accuracy"],
                        pp=data["pp"],
                        damage_class=data["damage_class"],
                        effect=data["effect"],
                        effect_chance=data["effect_chance"],
                        priority=data["priority"],
                    )
                    session.add(mv)

            _move_cache[key] = data
            return data
        except Exception as e:
            logger.warning(f"Move fetch attempt {attempt+1} failed for {key}: {e}")

    return None


def fetch_pokemon_move_pool(pokemon_id: int) -> list[str]:
    """Fetch list of learnable move names for a pokemon."""
    if pokemon_id in _pokemon_move_pool_cache:
        return _pokemon_move_pool_cache[pokemon_id]

    try:
        resp = requests.get(
            f"https://pokeapi.co/api/v2/pokemon/{pokemon_id}",
            timeout=10
        )
        if resp.status_code != 200:
            return []
        d = resp.json()
        moves = [m["move"]["name"] for m in d.get("moves", [])]
        _pokemon_move_pool_cache[pokemon_id] = moves
        return moves
    except Exception as e:
        logger.warning(f"Pokemon move pool fetch failed for {pokemon_id}: {e}")
        return []


TM_MOVES: dict[str, list[str]] = {
    "tm_common": ["tackle", "scratch", "ember", "water-gun", "thunder-shock",
                  "vine-whip", "pound", "quick-attack", "growl", "tail-whip"],
    "tm_rare": ["thunderbolt", "ice-beam", "psychic", "shadow-ball",
                "energy-ball", "flash-cannon", "focus-blast", "dark-pulse"],
    "tm_epic": ["flamethrower", "hydro-pump", "earthquake", "blizzard",
                "thunder", "solar-beam", "stone-edge", "close-combat"],
    "tm_legendary": ["draco-meteor", "blast-burn", "origin-pulse",
                     "precipice-blades", "hyperspace-fury", "oblivion-wing"],
}

TM_CONFIG: dict[str, dict] = {
    "tm_common":    {"name": "TM Common",    "emoji": "📀", "price": 500,  "gem_price": 5,  "desc": "Move dasar untuk Pokemon"},
    "tm_rare":      {"name": "TM Rare",      "emoji": "💿", "price": 1500, "gem_price": 15, "desc": "Move menengah yang kuat"},
    "tm_epic":      {"name": "TM Epic",      "emoji": "💾", "price": 4000, "gem_price": 40, "desc": "Move epik yang sangat kuat"},
    "tm_legendary": {"name": "TM Legendary", "emoji": "📼", "price": 10000, "gem_price": 100, "desc": "Move legendaris ultimate"},
}

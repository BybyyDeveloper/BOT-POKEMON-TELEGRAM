from __future__ import annotations
import random
import logging
import requests
from cachetools import TTLCache
from config import (
    LEGENDARY_IDS, MYTHICAL_IDS, ULTRA_BEAST_IDS, EPIC_IDS,
    RARITY_RATES, TOTAL_POKEMON, SHINY_RATE, ALPHA_RATE,
)

logger = logging.getLogger(__name__)

_cache: TTLCache = TTLCache(maxsize=500, ttl=3600)


def _get_rarity_for_id(pokemon_id: int) -> str:
    if pokemon_id in ULTRA_BEAST_IDS:
        return "ultra_beast"
    if pokemon_id in MYTHICAL_IDS:
        return "mythical"
    if pokemon_id in LEGENDARY_IDS:
        return "legendary"
    if pokemon_id in EPIC_IDS:
        return "epic"
    roll = random.random()
    cumulative = 0.0
    for rarity, rate in RARITY_RATES.items():
        if rarity in ("legendary", "mythical", "ultra_beast"):
            continue
        cumulative += rate
        if roll < cumulative:
            return rarity
    return "common"


def _pick_pokemon_id_for_rarity(rarity: str) -> int:
    if rarity == "ultra_beast":
        return random.choice(list(ULTRA_BEAST_IDS))
    if rarity == "mythical":
        return random.choice(list(MYTHICAL_IDS))
    if rarity == "legendary":
        return random.choice(list(LEGENDARY_IDS))
    if rarity == "epic":
        return random.choice(list(EPIC_IDS))
    while True:
        pid = random.randint(1, TOTAL_POKEMON)
        if pid not in LEGENDARY_IDS | MYTHICAL_IDS | ULTRA_BEAST_IDS | EPIC_IDS:
            return pid


def determine_spawn_rarity() -> str:
    roll = random.random()
    cumulative = 0.0
    for rarity, rate in RARITY_RATES.items():
        cumulative += rate
        if roll < cumulative:
            return rarity
    return "common"


def fetch_pokemon(pokemon_id: int) -> dict | None:
    if pokemon_id in _cache:
        return _cache[pokemon_id]
    for attempt in range(3):
        try:
            resp = requests.get(
                f"https://pokeapi.co/api/v2/pokemon/{pokemon_id}",
                timeout=10
            )
            if resp.status_code != 200:
                continue
            data = resp.json()
            stats = {s["stat"]["name"]: s["base_stat"] for s in data["stats"]}
            types = [t["type"]["name"] for t in data["types"]]
            abilities = [a["ability"]["name"] for a in data["abilities"]]
            moves_raw = data.get("moves", [])
            moves = [m["move"]["name"] for m in random.sample(
                moves_raw, min(4, len(moves_raw))
            )]
            sprite = (
                data.get("sprites", {})
                    .get("other", {})
                    .get("official-artwork", {})
                    .get("front_default")
                or data.get("sprites", {}).get("front_default")
            )
            shiny_sprite = (
                data.get("sprites", {})
                    .get("other", {})
                    .get("official-artwork", {})
                    .get("front_shiny")
                or data.get("sprites", {}).get("front_shiny")
            )
            result = {
                "pokemon_id": pokemon_id,
                "name": data["name"].capitalize(),
                "types": types,
                "type_str": "/".join(t.capitalize() for t in types),
                "abilities": abilities,
                "ability": random.choice(abilities) if abilities else "unknown",
                "moves": moves,
                "hp": stats.get("hp", 50),
                "attack": stats.get("attack", 50),
                "defense": stats.get("defense", 50),
                "sp_atk": stats.get("special-attack", 50),
                "sp_def": stats.get("special-defense", 50),
                "speed": stats.get("speed", 50),
                "base_experience": data.get("base_experience") or 50,
                "sprite": sprite,
                "shiny_sprite": shiny_sprite,
                "weight": data.get("weight", 10),
                "height": data.get("height", 5),
            }
            _cache[pokemon_id] = result
            return result
        except Exception as e:
            logger.warning(f"PokeAPI attempt {attempt+1} failed for {pokemon_id}: {e}")
    return None


def spawn_pokemon(target_rarity: str | None = None) -> dict | None:
    rarity = target_rarity or determine_spawn_rarity()
    pokemon_id = _pick_pokemon_id_for_rarity(rarity)
    data = fetch_pokemon(pokemon_id)
    if not data:
        data = fetch_pokemon(random.randint(1, 151))
        if not data:
            return None
    is_shiny = random.random() < SHINY_RATE
    is_alpha = random.random() < ALPHA_RATE
    data = dict(data)
    data["rarity"] = rarity
    data["is_shiny"] = is_shiny
    data["is_alpha"] = is_alpha
    if is_shiny and data.get("shiny_sprite"):
        data["display_sprite"] = data["shiny_sprite"]
    else:
        data["display_sprite"] = data.get("sprite")
    return data


def generate_ivs() -> dict[str, int]:
    return {
        "iv_hp":    random.randint(0, 31),
        "iv_atk":   random.randint(0, 31),
        "iv_def":   random.randint(0, 31),
        "iv_spatk": random.randint(0, 31),
        "iv_spdef": random.randint(0, 31),
        "iv_spd":   random.randint(0, 31),
    }


NATURES = [
    "hardy", "lonely", "brave", "adamant", "naughty",
    "bold", "docile", "relaxed", "impish", "lax",
    "timid", "hasty", "serious", "jolly", "naive",
    "modest", "mild", "quiet", "bashful", "rash",
    "calm", "gentle", "sassy", "careful", "quirky",
]


def random_nature() -> str:
    return random.choice(NATURES)


def calculate_stat(base: int, iv: int, level: int, is_hp: bool = False) -> int:
    if is_hp:
        return int(((2 * base + iv) * level / 100) + level + 10)
    return int(((2 * base + iv) * level / 100) + 5)


def get_type_effectiveness(attacker_type: str, defender_types: list[str]) -> float:
    from config import TYPE_CHART
    multiplier = 1.0
    chart = TYPE_CHART.get(attacker_type, {})
    for dt in defender_types:
        multiplier *= chart.get(dt, 1.0)
    return multiplier


def get_type_emoji(type_name: str) -> str:
    emojis = {
        "fire": "🔥", "water": "💧", "grass": "🌿", "electric": "⚡",
        "ice": "❄️", "fighting": "🥊", "poison": "☠️", "ground": "🌍",
        "flying": "🦅", "psychic": "🔮", "bug": "🐛", "rock": "🪨",
        "ghost": "👻", "dragon": "🐉", "dark": "🌑", "steel": "⚙️",
        "fairy": "✨", "normal": "⭐",
    }
    return emojis.get(type_name, "❓")

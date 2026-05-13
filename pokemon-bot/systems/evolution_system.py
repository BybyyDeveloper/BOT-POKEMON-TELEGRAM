from __future__ import annotations
import logging
import requests
from cachetools import TTLCache

logger = logging.getLogger(__name__)

_species_cache: TTLCache = TTLCache(maxsize=500, ttl=7200)
_chain_cache: TTLCache = TTLCache(maxsize=200, ttl=7200)


def _fetch_species(pokemon_id: int) -> dict | None:
    if pokemon_id in _species_cache:
        return _species_cache[pokemon_id]
    try:
        resp = requests.get(
            f"https://pokeapi.co/api/v2/pokemon-species/{pokemon_id}",
            timeout=10
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        _species_cache[pokemon_id] = data
        return data
    except Exception as e:
        logger.warning(f"Species fetch failed for {pokemon_id}: {e}")
        return None


def _fetch_chain(chain_url: str) -> dict | None:
    if chain_url in _chain_cache:
        return _chain_cache[chain_url]
    try:
        resp = requests.get(chain_url, timeout=10)
        if resp.status_code != 200:
            return None
        data = resp.json()
        _chain_cache[chain_url] = data
        return data
    except Exception as e:
        logger.warning(f"Chain fetch failed {chain_url}: {e}")
        return None


def _find_next_evolution(chain_node: dict, target_name: str) -> dict | None:
    """
    Recursively search chain for target_name and return next evolution info.
    Returns: {"name": str, "min_level": int} or None
    """
    species_name = chain_node.get("species", {}).get("name", "")
    if species_name.lower() == target_name.lower():
        evolves_to = chain_node.get("evolves_to", [])
        if not evolves_to:
            return None
        next_evo = evolves_to[0]
        next_name = next_evo["species"]["name"]
        details = next_evo.get("evolution_details", [])
        min_level = 16
        if details:
            lvl = details[0].get("min_level")
            if lvl:
                min_level = lvl
        return {"name": next_name.capitalize(), "min_level": min_level}

    for child in chain_node.get("evolves_to", []):
        result = _find_next_evolution(child, target_name)
        if result:
            return result
    return None


def get_evolution_info(pokemon_id: int, pokemon_name: str) -> dict | None:
    """
    Returns next evolution info for a given pokemon_id.
    Returns: {"name": str, "min_level": int, "pokemon_id": int} or None
    """
    species = _fetch_species(pokemon_id)
    if not species:
        return None

    chain_url = species.get("evolution_chain", {}).get("url")
    if not chain_url:
        return None

    chain_data = _fetch_chain(chain_url)
    if not chain_data:
        return None

    result = _find_next_evolution(chain_data.get("chain", {}), pokemon_name)
    if not result:
        return None

    next_slug = result["name"].lower().replace(" ", "-")
    try:
        resp = requests.get(f"https://pokeapi.co/api/v2/pokemon/{next_slug}", timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            result["pokemon_id"] = data["id"]
            result["sprite"] = (
                data.get("sprites", {}).get("other", {}).get("official-artwork", {}).get("front_default")
                or data.get("sprites", {}).get("front_default")
            )
            stats = {s["stat"]["name"]: s["base_stat"] for s in data["stats"]}
            result["stats"] = stats
            result["types"] = [t["type"]["name"] for t in data["types"]]
            moves_raw = data.get("moves", [])
            import random
            result["moves"] = [m["move"]["name"] for m in random.sample(moves_raw, min(4, len(moves_raw)))]
            abilities = [a["ability"]["name"] for a in data["abilities"]]
            result["ability"] = random.choice(abilities) if abilities else "unknown"
    except Exception as e:
        logger.warning(f"Failed to fetch next evo data for {next_slug}: {e}")

    return result


def can_evolve(pokemon_id: int, pokemon_name: str, pokemon_level: int) -> tuple[bool, dict | None]:
    """
    Check if pokemon can evolve now.
    Returns (can_evolve, evo_info)
    """
    evo_info = get_evolution_info(pokemon_id, pokemon_name)
    if not evo_info:
        return False, None
    return pokemon_level >= evo_info["min_level"], evo_info

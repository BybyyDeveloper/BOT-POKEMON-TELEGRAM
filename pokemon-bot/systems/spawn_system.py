from __future__ import annotations
import io
import json
import logging
import time
import difflib
from typing import Optional

from database.engine import get_session
from database.models import ActiveSpawn, RegisteredGroup, User, Pokemon
from services.pokemon_service import spawn_pokemon, generate_ivs, random_nature, calculate_stat, get_type_emoji
from services.image_service import make_silhouette, make_reveal_image
from config import RARITY_EMOJI, RARITY_EXP, RARITY_COIN, SPAWN_TIMEOUT_MINUTES

logger = logging.getLogger(__name__)

ALIASES: dict[str, list[str]] = {
    "nidoran": ["nidoran-m", "nidoran-f", "nidoran♂", "nidoran♀"],
    "mr. mime": ["mr mime", "mr.mime", "mrmime"],
    "farfetch'd": ["farfetchd", "farfetch d"],
    "ho-oh": ["hooh", "ho oh"],
    "mime jr.": ["mime jr", "mimejr"],
    "porygon-z": ["porygonz", "porygon z"],
    "jangmo-o": ["jangmoo", "jangmo o"],
    "hakamo-o": ["hakamoo", "hakamo o"],
    "kommo-o": ["kommoo", "kommo o"],
}


def normalize_name(name: str) -> str:
    return name.lower().strip().replace("é", "e").replace("'", "").replace("-", " ").replace(".", "")


def is_name_match(user_input: str, pokemon_name: str) -> bool:
    ui = normalize_name(user_input)
    pn = normalize_name(pokemon_name)
    if ui == pn:
        return True
    for canonical, alts in ALIASES.items():
        if pn in [normalize_name(a) for a in [canonical] + alts]:
            if ui in [normalize_name(a) for a in [canonical] + alts]:
                return True
    ratio = difflib.SequenceMatcher(None, ui, pn).ratio()
    if ratio >= 0.85 and abs(len(ui) - len(pn)) <= 2:
        return True
    return False


def get_active_spawn(chat_id: int) -> Optional[dict]:
    with get_session() as session:
        spawn = session.query(ActiveSpawn).filter_by(chat_id=chat_id).first()
        if not spawn:
            return None
        age = int(time.time()) - spawn.spawned_at
        if age > SPAWN_TIMEOUT_MINUTES * 60:
            session.delete(spawn)
            return None
        return {
            "id": spawn.id,
            "pokemon_id": spawn.pokemon_id,
            "name": spawn.pokemon_name,
            "rarity": spawn.rarity,
            "is_shiny": spawn.is_shiny,
            "is_alpha": spawn.is_alpha,
            "hp": spawn.hp,
            "attack": spawn.attack,
            "defense": spawn.defense,
            "types": spawn.types.split(","),
            "sprite_url": spawn.sprite_url,
            "base_experience": spawn.base_experience,
            "message_id": spawn.message_id,
            "spawned_at": spawn.spawned_at,
        }


def save_spawn(chat_id: int, pokemon_data: dict, message_id: int | None = None):
    with get_session() as session:
        existing = session.query(ActiveSpawn).filter_by(chat_id=chat_id).first()
        if existing:
            session.delete(existing)
            session.flush()
        spawn = ActiveSpawn(
            chat_id=chat_id,
            pokemon_id=pokemon_data["pokemon_id"],
            pokemon_name=pokemon_data["name"],
            rarity=pokemon_data["rarity"],
            is_shiny=pokemon_data.get("is_shiny", False),
            is_alpha=pokemon_data.get("is_alpha", False),
            hp=pokemon_data["hp"],
            attack=pokemon_data["attack"],
            defense=pokemon_data["defense"],
            types=",".join(pokemon_data.get("types", ["normal"])),
            sprite_url=pokemon_data.get("display_sprite") or pokemon_data.get("sprite") or "",
            base_experience=pokemon_data.get("base_experience", 50),
            message_id=message_id,
        )
        session.add(spawn)


def remove_spawn(chat_id: int):
    with get_session() as session:
        spawn = session.query(ActiveSpawn).filter_by(chat_id=chat_id).first()
        if spawn:
            session.delete(spawn)


def catch_pokemon_for_user(user_id: int, username: str, first_name: str, spawn_data: dict) -> dict:
    from systems.level_system import add_exp_and_coins
    ivs = generate_ivs()
    nature = random_nature()
    level = 1

    max_hp = calculate_stat(spawn_data["hp"], ivs["iv_hp"], level, is_hp=True)
    atk = calculate_stat(spawn_data["attack"], ivs["iv_atk"], level)
    def_ = calculate_stat(spawn_data["defense"], ivs["iv_def"], level)

    rarity = spawn_data["rarity"]
    is_alpha = spawn_data.get("is_alpha", False)

    import random as _rnd
    from systems.event_system import get_event_multiplier
    import config as _cfg
    shiny_mult = get_event_multiplier("shiny_mult", 1.0)
    effective_shiny_rate = min(1.0, _cfg.SHINY_RATE * shiny_mult)
    is_shiny = spawn_data.get("is_shiny", False)
    if not is_shiny:
        is_shiny = _rnd.random() < effective_shiny_rate

    exp_gain = RARITY_EXP.get(rarity, 30)
    coin_gain = RARITY_COIN.get(rarity, 20)
    if is_shiny:
        exp_gain = int(exp_gain * 3)
        coin_gain = int(coin_gain * 5)
    if is_alpha:
        exp_gain = int(exp_gain * 2)
        coin_gain = int(coin_gain * 2)
    exp_gain = int(exp_gain * get_event_multiplier("exp_mult", 1.0))
    coin_gain = int(coin_gain * get_event_multiplier("coin_mult", 1.0))

    with get_session() as session:
        from database.engine import get_or_create_user
        user = get_or_create_user(session, user_id, username, first_name)
        user.total_catches += 1

        pkmn = Pokemon(
            owner_id=user_id,
            pokemon_id=spawn_data["pokemon_id"],
            name=spawn_data["name"],
            rarity=rarity,
            level=level,
            iv_hp=ivs["iv_hp"], iv_atk=ivs["iv_atk"], iv_def=ivs["iv_def"],
            iv_spatk=ivs["iv_spatk"], iv_spdef=ivs["iv_spdef"], iv_spd=ivs["iv_spd"],
            base_hp=spawn_data["hp"], base_atk=spawn_data["attack"], base_def=spawn_data["defense"],
            base_spatk=spawn_data.get("sp_atk", 50), base_spdef=spawn_data.get("sp_def", 50),
            base_spd=spawn_data.get("speed", 50),
            current_hp=max_hp, max_hp=max_hp,
            nature=nature,
            gender="male" if __import__("random").random() > 0.5 else "female",
            is_shiny=is_shiny, is_alpha=is_alpha,
            ability=spawn_data.get("ability", ""),
            types=",".join(spawn_data.get("types", ["normal"])),
            moves=json.dumps(spawn_data.get("moves", [])),
            sprite_url=spawn_data.get("display_sprite") or spawn_data.get("sprite") or "",
        )
        session.add(pkmn)
        session.flush()

        from systems.level_system import add_exp_and_coins
        leveled_up, new_level = add_exp_and_coins(session, user, exp_gain, coin_gain)

    return {
        "exp_gain": exp_gain,
        "coin_gain": coin_gain,
        "leveled_up": leveled_up,
        "new_level": new_level,
        "nature": nature,
        "is_shiny": is_shiny,
        "is_alpha": is_alpha,
        "iv_total": sum(ivs.values()),
        "max_iv": 186,
    }


def register_group(chat_id: int, chat_title: str):
    with get_session() as session:
        group = session.get(RegisteredGroup, chat_id)
        if not group:
            group = RegisteredGroup(chat_id=chat_id, chat_title=chat_title)
            session.add(group)
        elif group.chat_title != chat_title:
            group.chat_title = chat_title


def get_all_active_groups() -> list[int]:
    with get_session() as session:
        groups = session.query(RegisteredGroup).filter_by(spawn_enabled=True).all()
        return [g.chat_id for g in groups]


def update_group_last_spawn(chat_id: int):
    with get_session() as session:
        group = session.get(RegisteredGroup, chat_id)
        if group:
            group.last_spawn = int(time.time())


def format_spawn_message(pokemon_data: dict) -> str:
    rarity = pokemon_data["rarity"]
    rarity_e = RARITY_EMOJI.get(rarity, "⬜")
    weather_info = __import__("systems.weather_system", fromlist=["format_weather_status"]).format_weather_status()
    shiny_text = "\n✨ *SHINY POKEMON!*" if pokemon_data.get("is_shiny") else ""
    alpha_text = "\n👑 *ALPHA POKEMON!*" if pokemon_data.get("is_alpha") else ""
    types = pokemon_data.get("types", ["normal"])
    type_str = " ".join(get_type_emoji(t) for t in types)
    return (
        f"🌿 *Pokemon Liar Muncul!*{shiny_text}{alpha_text}\n\n"
        f"❓ *Who's that Pokemon?*\n"
        f"{rarity_e} Rarity: *{rarity.upper()}*\n"
        f"🔖 Tipe: {type_str}\n\n"
        f"{weather_info}\n\n"
        f"⏱️ Ketik nama pokemon untuk menangkapnya!\n"
        f"_(Spawn berakhir dalam {SPAWN_TIMEOUT_MINUTES} menit)_"
    )


def format_catch_result(user_name: str, pokemon_data: dict, catch_result: dict) -> str:
    rarity = pokemon_data["rarity"]
    rarity_e = RARITY_EMOJI.get(rarity, "⬜")
    shiny_text = " ✨ *SHINY!*" if catch_result["is_shiny"] else ""
    alpha_text = " 👑 *ALPHA!*" if catch_result["is_alpha"] else ""
    iv_pct = int(catch_result["iv_total"] / catch_result["max_iv"] * 100)
    trainer_level_text = f"\n🎊 *LEVEL UP! → Level {catch_result['new_level']}!*" if catch_result["leveled_up"] else ""
    return (
        f"🎉 *{user_name}* berhasil menangkap!\n\n"
        f"{rarity_e} *{pokemon_data['name']}*{shiny_text}{alpha_text}\n"
        f"🌿 Nature: *{catch_result['nature'].capitalize()}*\n"
        f"📊 IV: *{iv_pct}%* ({catch_result['iv_total']}/186)\n\n"
        f"🎁 *Reward:*\n"
        f"  ✨ +{catch_result['exp_gain']} EXP Trainer\n"
        f"  💰 +{catch_result['coin_gain']} Koin{trainer_level_text}\n\n"
        f"  _⚔️ Battle untuk menaikkan level Pokemon!_"
    )

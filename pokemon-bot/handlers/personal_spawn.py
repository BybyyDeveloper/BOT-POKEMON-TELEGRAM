"""Personal Spawn System - spawn Pokemon pribadi menggunakan Pokeball."""
from __future__ import annotations
import json
import time
import logging

from telegram import Update
from telegram.ext import ContextTypes

from database.engine import get_session, get_or_create_user
from database.models import User, Pokemon, PersonalSpawn
from services.pokemon_service import spawn_pokemon, generate_ivs, random_nature, calculate_stat, get_type_emoji
from systems.spawn_validator import has_active_personal_spawn, cleanup_expired_spawns
from systems.cooldown_system import check_cooldown, set_cooldown, get_cooldown_text, COOLDOWNS
from systems.spawn_system import is_name_match
from config import RARITY_EMOJI
from middlewares.cooldown import cooldown

logger = logging.getLogger(__name__)

BALL_CONFIG = {
    "pokeball":   {"rarity_pool": ["common", "uncommon"],            "emoji": "🔴", "display": "Pokeball"},
    "greatball":  {"rarity_pool": ["rare"],                          "emoji": "🔵", "display": "Great Ball"},
    "ultraball":  {"rarity_pool": ["epic", "legendary"],             "emoji": "🟡", "display": "Ultra Ball"},
    "masterball": {"rarity_pool": ["mythical", "ultra_beast"],       "emoji": "🟣", "display": "Master Ball"},
}

PERSONAL_SPAWN_TIMEOUT = 180


async def _do_personal_spawn(update: Update, context: ContextTypes.DEFAULT_TYPE, ball_type: str):
    user = update.effective_user
    if not user:
        return

    chat = update.effective_chat
    if not chat or chat.type == "private":
        await update.message.reply_text("❌ Perintah ini hanya bisa digunakan di group!")
        return

    cfg = BALL_CONFIG.get(ball_type)
    if not cfg:
        return

    cooldown_key = f"personal_spawn_{ball_type}"
    cd_secs = COOLDOWNS.get(cooldown_key, 600)
    remaining = check_cooldown(cooldown_key, user.id, cd_secs)
    if remaining:
        await update.message.reply_text(
            f"⏳ Cooldown {cfg['display']}: *{get_cooldown_text(remaining)}* lagi.",
            parse_mode="Markdown"
        )
        return

    if has_active_personal_spawn(user.id, chat.id):
        await update.message.reply_text(
            f"❌ Kamu masih punya Pokemon spawn aktif! Tangkap dulu yang sekarang.",
        )
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        inv = json.loads(db_user.inventory or "{}")
        if inv.get(ball_type, 0) < 1:
            cfg_ball = BALL_CONFIG[ball_type]
            await update.message.reply_text(
                f"❌ Kamu tidak punya *{cfg_ball['display']}*!\n"
                f"Beli di /shop dengan `/buy {ball_type} [jumlah]`",
                parse_mode="Markdown"
            )
            return
        inv[ball_type] = inv.get(ball_type, 0) - 1
        db_user.inventory = json.dumps(inv)

    import random
    target_rarity = random.choice(cfg["rarity_pool"])
    pokemon_data = spawn_pokemon(target_rarity)
    if not pokemon_data:
        await update.message.reply_text("❌ Gagal spawn Pokemon, coba lagi nanti.")
        return

    username_display = user.first_name or user.username or "Trainer"
    rarity = pokemon_data["rarity"]
    rarity_e = RARITY_EMOJI.get(rarity, "⬜")
    shiny_text = "\n✨ *SHINY!*" if pokemon_data.get("is_shiny") else ""
    alpha_text = "\n👑 *ALPHA!*" if pokemon_data.get("is_alpha") else ""
    types = pokemon_data.get("types", ["normal"])
    type_str = " ".join(get_type_emoji(t) for t in types)

    caption = (
        f"{cfg['emoji']} *Pokemon Milik @{user.username or user.first_name}!*{shiny_text}{alpha_text}\n\n"
        f"❓ *Who's that Pokemon?*\n"
        f"{rarity_e} Rarity: *{rarity.upper()}*\n"
        f"🔖 Tipe: {type_str}\n\n"
        f"⚠️ _Hanya {username_display} yang bisa menangkap ini!_\n"
        f"⏱️ _(Timeout dalam 3 menit)_"
    )

    sprite_url = pokemon_data.get("display_sprite") or pokemon_data.get("sprite")
    sent_msg = None
    if sprite_url:
        try:
            sent = await update.message.reply_photo(
                photo=sprite_url,
                caption=caption,
                parse_mode="Markdown"
            )
            sent_msg = sent
        except Exception:
            pass

    if not sent_msg:
        sent_msg = await update.message.reply_text(caption, parse_mode="Markdown")

    msg_id = sent_msg.message_id if sent_msg else None

    with get_session() as session:
        ps = PersonalSpawn(
            owner_id=user.id,
            chat_id=chat.id,
            message_id=msg_id,
            pokemon_id=pokemon_data["pokemon_id"],
            pokemon_name=pokemon_data["name"],
            rarity=rarity,
            is_shiny=pokemon_data.get("is_shiny", False),
            is_alpha=pokemon_data.get("is_alpha", False),
            hp=pokemon_data["hp"],
            attack=pokemon_data["attack"],
            defense=pokemon_data["defense"],
            types=",".join(pokemon_data.get("types", ["normal"])),
            sprite_url=sprite_url or "",
            base_experience=pokemon_data.get("base_experience", 50),
            ball_used=ball_type,
        )
        session.add(ps)

    set_cooldown(cooldown_key, user.id)
    logger.info(f"Personal spawn by {user.id}: {pokemon_data['name']} ({rarity}) in {chat.id}")


async def handle_personal_catch(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Check if user is trying to catch their personal spawn. Returns True if handled."""
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return False

    text = (update.message.text or "").strip()

    with get_session() as session:
        spawn = session.query(PersonalSpawn).filter_by(
            owner_id=user.id, chat_id=chat.id, is_caught=False
        ).first()
        if not spawn:
            return False

        age = int(time.time()) - spawn.spawned_at
        if age > PERSONAL_SPAWN_TIMEOUT:
            name = spawn.pokemon_name
            msg_id = spawn.message_id
            session.delete(spawn)
            try:
                await context.bot.send_message(
                    chat_id=chat.id,
                    text=f"💨 *{name}* milikmu kabur sebelum tertangkap!",
                    parse_mode="Markdown"
                )
            except Exception:
                pass
            return False

        if not is_name_match(text, spawn.pokemon_name):
            return False

        spawn_data = {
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
        }
        spawn.is_caught = True

    from systems.spawn_system import catch_pokemon_for_user
    catch_result = catch_pokemon_for_user(
        user.id, user.username or "", user.first_name or "", spawn_data
    )
    from systems.move_system import init_pokemon_moves
    with get_session() as session:
        last_pkmn = session.query(Pokemon).filter_by(
            owner_id=user.id, pokemon_id=spawn_data["pokemon_id"]
        ).order_by(Pokemon.caught_at.desc()).first()
        if last_pkmn:
            init_pokemon_moves(last_pkmn.id, spawn_data.get("types", ["normal"]))

    rarity_e = RARITY_EMOJI.get(spawn_data["rarity"], "⬜")
    shiny_text = " ✨ *SHINY!*" if catch_result["is_shiny"] else ""
    alpha_text = " 👑 *ALPHA!*" if catch_result["is_alpha"] else ""
    iv_pct = int(catch_result["iv_total"] / catch_result["max_iv"] * 100)
    level_text = f"\n🎊 *LEVEL UP! → Level {catch_result['new_level']}!*" if catch_result["leveled_up"] else ""
    name_display = user.first_name or user.username or "Trainer"

    await update.message.reply_text(
        f"🎉 *{name_display}* menangkap Pokemon pribadinya!\n\n"
        f"{rarity_e} *{spawn_data['name']}*{shiny_text}{alpha_text}\n"
        f"🌿 Nature: *{catch_result['nature'].capitalize()}*\n"
        f"📊 IV: *{iv_pct}%*\n\n"
        f"🎁 *Reward:*\n"
        f"  ✨ +{catch_result['exp_gain']} EXP\n"
        f"  💰 +{catch_result['coin_gain']} Koin{level_text}",
        parse_mode="Markdown"
    )
    return True


async def spawn_pokeball_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _do_personal_spawn(update, context, "pokeball")


async def spawn_greatball_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _do_personal_spawn(update, context, "greatball")


async def spawn_ultraball_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _do_personal_spawn(update, context, "ultraball")


async def spawn_masterball_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _do_personal_spawn(update, context, "masterball")

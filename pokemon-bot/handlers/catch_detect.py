from __future__ import annotations
import logging
from telegram import Update
from telegram.ext import ContextTypes
from database.engine import get_session, get_or_create_user
from systems.spawn_system import (
    get_active_spawn, remove_spawn, catch_pokemon_for_user,
    is_name_match, format_catch_result
)
from services.image_service import make_reveal_image
from config import RARITY_EMOJI

logger = logging.getLogger(__name__)

_recently_caught: set[int] = set()


async def message_catch_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    chat = update.effective_chat
    user = update.effective_user
    if not user or not chat:
        return
    if chat.type not in ("group", "supergroup"):
        return

    from systems.spawn_system import register_group as _reg
    _reg(chat.id, chat.title or str(chat.id))

    user_input = update.message.text.strip()
    if user_input.startswith("/"):
        return
    if len(user_input) < 3 or len(user_input) > 40:
        return

    spawn = get_active_spawn(chat.id)
    if not spawn:
        return

    if not is_name_match(user_input, spawn["name"]):
        return

    if chat.id in _recently_caught:
        return
    _recently_caught.add(chat.id)

    spawn_msg_id = spawn.get("message_id")

    try:
        remove_spawn(chat.id)

        if spawn_msg_id:
            try:
                await context.bot.unpin_chat_message(
                    chat_id=chat.id,
                    message_id=spawn_msg_id,
                )
            except Exception:
                pass

        with get_session() as session:
            db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
            if db_user.is_banned:
                _recently_caught.discard(chat.id)
                return

        catch_result = catch_pokemon_for_user(
            user.id, user.username or "", user.first_name or "", spawn
        )

        from systems.move_system import init_pokemon_moves
        from database.models import Pokemon
        with get_session() as session:
            db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
            from systems.quest_system import update_quest_progress
            update_quest_progress(db_user, "catch", spawn["rarity"])
            last_pkmn = session.query(Pokemon).filter_by(
                owner_id=user.id, pokemon_id=spawn["pokemon_id"]
            ).order_by(Pokemon.caught_at.desc()).first()
            if last_pkmn:
                init_pokemon_moves(last_pkmn.id, spawn.get("types", ["normal"]))

        user_display = f"@{user.username}" if user.username else user.first_name
        result_text = format_catch_result(user_display, spawn, catch_result)

        sprite_url = spawn.get("sprite_url") or spawn.get("sprite")
        if sprite_url:
            reveal_img = make_reveal_image(
                sprite_url, spawn["name"], catch_result.get("is_shiny", False)
            )
            if reveal_img:
                await update.message.reply_photo(
                    photo=reveal_img,
                    caption=result_text,
                    parse_mode="Markdown",
                )
                return

        await update.message.reply_text(result_text, parse_mode="Markdown")

    except Exception as e:
        logger.error(f"catch_detect error: {e}", exc_info=True)
    finally:
        _recently_caught.discard(chat.id)


async def hint_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if not chat:
        return

    spawn = get_active_spawn(chat.id if chat else 0)
    if not spawn:
        await update.message.reply_text(
            "🌿 Tidak ada Pokemon yang sedang spawn sekarang.\n"
            "_Tunggu spawn berikutnya!_",
            parse_mode="Markdown"
        )
        return

    name = spawn["name"]
    types = spawn.get("types", ["normal"])
    rarity = spawn.get("rarity", "common")
    rarity_e = RARITY_EMOJI.get(rarity, "⬜")

    from services.pokemon_service import get_type_emoji
    type_str = " ".join(get_type_emoji(t) for t in types)

    letters = list(name)
    hint_name = letters[0] + "".join(
        c if i == len(letters) - 1 else ("_" if c != " " else " ")
        for i, c in enumerate(letters[1:], 1)
    )

    text = (
        f"💡 *HINT Pokemon Saat Ini:*\n\n"
        f"🔖 Tipe: {type_str}\n"
        f"🏷️ Rarity: {rarity_e} {rarity.capitalize()}\n"
        f"🔤 Jumlah huruf: *{len(name.replace(' ', ''))}*\n"
        f"🔡 Huruf pertama: *{name[0].upper()}*\n"
        f"📝 Pola: `{hint_name}`"
    )
    await update.message.reply_text(text, parse_mode="Markdown")

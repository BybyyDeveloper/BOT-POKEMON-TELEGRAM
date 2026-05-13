from __future__ import annotations
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database.engine import get_session, get_or_create_user
from middlewares.cooldown import cooldown


def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("👤 Profil",       callback_data="menu_profile"),
            InlineKeyboardButton("🎒 Pokemon",       callback_data="menu_mypokemon"),
            InlineKeyboardButton("📊 Statistik",     callback_data="menu_stats"),
        ],
        [
            InlineKeyboardButton("⚔️ Battle",        callback_data="menu_battle"),
            InlineKeyboardButton("💊 Heal",           callback_data="menu_heal"),
            InlineKeyboardButton("🗺️ Hint",           callback_data="menu_hint"),
        ],
        [
            InlineKeyboardButton("🎁 Daily",          callback_data="menu_daily"),
            InlineKeyboardButton("📋 Quest",          callback_data="menu_quest"),
            InlineKeyboardButton("✅ Claim",          callback_data="menu_claim"),
        ],
        [
            InlineKeyboardButton("🛒 Shop",           callback_data="menu_shop"),
            InlineKeyboardButton("🎒 Inventori",      callback_data="menu_inventory"),
            InlineKeyboardButton("🏆 Leaderboard",    callback_data="menu_leaderboard"),
        ],
        [
            InlineKeyboardButton("🏰 Guild",          callback_data="menu_guild"),
            InlineKeyboardButton("📋 Guild List",     callback_data="menu_guildlist"),
        ],
    ])


@cooldown(3)
async def menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    name = user.first_name or user.username or "Trainer"
    text = (
        f"🎮 *MENU UTAMA*\n"
        f"Halo, *{name}*! Pilih menu di bawah:\n"
        f"{'─' * 28}"
    )
    await update.message.reply_text(
        text,
        parse_mode="Markdown",
        reply_markup=main_menu_keyboard(),
    )


async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    action = query.data.replace("menu_", "")
    user = query.from_user

    # Route ke handler yang tepat
    if action == "profile":
        from handlers.profile import profile_handler
        await _fake_command(query, context, profile_handler)

    elif action == "mypokemon":
        from handlers.mypokemon import mypokemon_handler
        await _fake_command(query, context, mypokemon_handler)

    elif action == "stats":
        from handlers.profile import stats_handler
        await _fake_command(query, context, stats_handler)

    elif action == "battle":
        from handlers.battle import battle_handler
        await _fake_command(query, context, battle_handler)

    elif action == "heal":
        from handlers.battle import heal_handler
        await _fake_command(query, context, heal_handler)

    elif action == "hint":
        from handlers.catch_detect import hint_handler
        await _fake_command(query, context, hint_handler)

    elif action == "daily":
        from handlers.daily import daily_handler
        await _fake_command(query, context, daily_handler)

    elif action == "quest":
        from handlers.daily import quest_handler
        await _fake_command(query, context, quest_handler)

    elif action == "claim":
        from handlers.daily import claim_handler
        await _fake_command(query, context, claim_handler)

    elif action == "shop":
        from systems.economy_system import format_shop
        await query.message.reply_text(format_shop(), parse_mode="Markdown")

    elif action == "inventory":
        from systems.economy_system import format_inventory
        from database.engine import get_session, get_or_create_user
        with get_session() as session:
            db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
            text = format_inventory(db_user)
        await query.message.reply_text(text, parse_mode="Markdown")

    elif action == "leaderboard":
        from handlers.leaderboard import leaderboard_handler
        await _fake_command(query, context, leaderboard_handler)

    elif action == "guild":
        from handlers.guild import guild_handler
        await _fake_command(query, context, guild_handler)

    elif action == "guildlist":
        from handlers.guild import guild_list_handler
        await _fake_command(query, context, guild_list_handler)


async def _fake_command(query, context, handler_func):
    """Buat fake Update dari CallbackQuery agar bisa dipanggil handler biasa."""
    from telegram import Update, Message
    import copy

    msg = query.message
    fake_update = Update(
        update_id=0,
        message=msg,
    )
    fake_update._effective_user = query.from_user
    fake_update._effective_chat = query.message.chat

    orig_args = context.args
    context.args = []
    try:
        await handler_func(fake_update, context)
    except Exception:
        await query.message.reply_text("⚠️ Terjadi kesalahan. Coba command langsung.")
    finally:
        context.args = orig_args

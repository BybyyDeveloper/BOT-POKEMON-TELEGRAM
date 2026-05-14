from __future__ import annotations
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database.engine import get_session, get_or_create_user
from systems.quest_system import assign_daily_quest
from systems.level_system import get_rank_title


async def info_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return

    user_id = user.id
    username = f"@{user.username}" if user.username else "_(tidak ada username)_"

    if chat.type in ("group", "supergroup"):
        chat_info = (
            f"💬 *Info Grup:*\n"
            f"  📌 Nama: *{chat.title}*\n"
            f"  🆔 Group ID: `{chat.id}`\n\n"
        )
    else:
        chat_info = ""

    text = (
        f"ℹ️ *INFO ID*\n"
        f"{'─' * 25}\n\n"
        f"👤 *Info Kamu:*\n"
        f"  🆔 User ID: `{user_id}`\n"
        f"  📛 Username: {username}\n"
        f"  🏷️ Nama: {user.first_name or '-'}\n\n"
        f"{chat_info}"
        f"_Salin ID di atas dengan tap pada teks ID_"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


def _menu_keyboard() -> InlineKeyboardMarkup:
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


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    chat = update.effective_chat

    is_new = False
    with get_session() as session:
        from database.models import User
        existing = session.get(User, user.id)
        is_new = existing is None
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if is_new:
            assign_daily_quest(db_user)

        if chat and chat.type in ("group", "supergroup"):
            from systems.spawn_system import register_group
            register_group(chat.id, chat.title or "")

    name = user.first_name or user.username or "Trainer"

    bot_username = context.bot.username
    add_group_link = f"https://t.me/{bot_username}?startgroup=start"

    if is_new:
        text = (
            f"🎉 *Selamat datang, {name}!*\n\n"
            f"Kamu telah terdaftar sebagai Trainer baru! 🌱\n\n"
            f"📦 *Starter Pack:*\n"
            f"  💰 500 Koin\n"
            f"  💎 10 Gems\n"
            f"  ⭐ Level 1\n\n"
            f"🎮 *Cara Bermain:*\n"
            f"  🌿 Pokemon spawn otomatis di group\n"
            f"  ✍️ Ketik nama Pokemon untuk menangkap!\n"
            f"  ⚔️ Battle, kumpulkan, dan jadilah trainer terkuat!\n\n"
            f"_Pilih menu di bawah untuk mulai!_ 👇"
        )
    else:
        text = (
            f"👋 *Selamat datang kembali, {name}!*\n\n"
            f"_Pilih menu di bawah untuk lanjut petualangan!_ 👇"
        )

    # Khusus chat pribadi: info untuk menambahkan bot ke grup
    if chat and chat.type == "private":
        text += (
            f"\n\n{'─' * 28}\n"
            f"➕ *Mainkan di Grup!*\n"
            f"Pokemon hanya spawn di grup. Tambahkan bot ke grupmu dan jadikan *admin* "
            f"agar bisa pin pesan spawn:\n"
            f"[👉 Tap di sini untuk tambahkan bot ke grup]({add_group_link})"
        )

    await update.message.reply_text(
        text,
        parse_mode="Markdown",
        reply_markup=_menu_keyboard(),
        disable_web_page_preview=True,
    )

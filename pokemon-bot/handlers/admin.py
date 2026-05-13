from __future__ import annotations
import logging
from telegram import Update
from telegram.ext import ContextTypes
from database.engine import get_session, get_or_create_user
from database.models import User
from config import ADMIN_IDS

logger = logging.getLogger(__name__)


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


async def admin_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not is_admin(user.id):
        await update.message.reply_text("🚫 Akses ditolak.")
        return

    text = (
        "🔧 *ADMIN PANEL*\n\n"
        "📋 *Perintah:*\n"
        "  /ban <user_id> [alasan]\n"
        "  /unban <user_id>\n"
        "  /give <user_id> <coins|gems> <amount>\n"
        "  /spawn_force [rarity] — Force spawn\n"
        "  /broadcast <pesan>\n"
        "  /stats_global — Statistik bot\n"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


async def ban_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("❌ /ban <user_id> [alasan]")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return
    reason = " ".join(context.args[1:]) or "No reason"
    with get_session() as session:
        user = session.get(User, target_id)
        if not user:
            await update.message.reply_text(f"❌ User {target_id} tidak ditemukan.")
            return
        user.is_banned = True
        user.ban_reason = reason
    await update.message.reply_text(f"✅ User {target_id} dibanned. Alasan: {reason}")
    logger.info(f"Admin {update.effective_user.id} banned user {target_id}: {reason}")


async def unban_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("❌ /unban <user_id>")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return
    with get_session() as session:
        user = session.get(User, target_id)
        if not user:
            await update.message.reply_text(f"❌ User {target_id} tidak ditemukan.")
            return
        user.is_banned = False
        user.ban_reason = ""
    await update.message.reply_text(f"✅ User {target_id} di-unban.")


async def give_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) < 3:
        await update.message.reply_text("❌ /give <user_id> <coins|gems> <amount>")
        return
    try:
        target_id = int(context.args[0])
        currency = context.args[1].lower()
        amount = int(context.args[2])
    except ValueError:
        await update.message.reply_text("❌ Parameter tidak valid.")
        return
    with get_session() as session:
        user = session.get(User, target_id)
        if not user:
            await update.message.reply_text(f"❌ User {target_id} tidak ditemukan.")
            return
        if currency == "coins":
            user.coins += amount
        elif currency == "gems":
            user.gems += amount
        else:
            await update.message.reply_text("❌ Currency harus coins atau gems.")
            return
    await update.message.reply_text(f"✅ Berikan {amount} {currency} ke user {target_id}.")


async def broadcast_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("❌ /broadcast <pesan>")
        return
    message = " ".join(context.args)
    with get_session() as session:
        users = session.query(User).filter_by(is_banned=False).all()
        user_ids = [u.id for u in users]
    sent = 0
    failed = 0
    for uid in user_ids:
        try:
            await context.bot.send_message(uid, f"📢 *BROADCAST*\n\n{message}", parse_mode="Markdown")
            sent += 1
        except Exception:
            failed += 1
    await update.message.reply_text(f"✅ Broadcast selesai. Sent: {sent}, Failed: {failed}")


async def global_stats_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    with get_session() as session:
        total_users = session.query(User).count()
        banned_users = session.query(User).filter_by(is_banned=True).count()
        from database.models import Pokemon, RegisteredGroup
        total_pokemon = session.query(Pokemon).count()
        total_groups = session.query(RegisteredGroup).count()
    text = (
        f"📊 *STATISTIK BOT*\n\n"
        f"👥 Total User: *{total_users}*\n"
        f"🚫 Dibanned: *{banned_users}*\n"
        f"🎒 Total Pokemon: *{total_pokemon}*\n"
        f"💬 Registered Groups: *{total_groups}*"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


async def admin_spawn_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    chat = update.effective_chat
    if not chat:
        return
    rarity = context.args[0].lower() if context.args else None
    from scheduler.tasks import do_spawn_in_chat
    await do_spawn_in_chat(context.bot, chat.id, rarity)
    await update.message.reply_text(f"✅ Spawn triggered" + (f" ({rarity})" if rarity else "") + ".")

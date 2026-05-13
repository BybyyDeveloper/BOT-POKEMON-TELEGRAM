from __future__ import annotations
import logging
from telegram import Update
from telegram.ext import ContextTypes
from telegram.constants import ChatMemberStatus
from systems.spawn_system import register_group

logger = logging.getLogger(__name__)


async def bot_chat_member_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Dipanggil saat status bot berubah di grup (ditambah/dikeluarkan)."""
    chat_member = update.my_chat_member
    if not chat_member:
        return

    old_status = chat_member.old_chat_member.status
    new_status = chat_member.new_chat_member.status
    chat = chat_member.chat

    if chat.type not in ("group", "supergroup"):
        return

    # Bot baru ditambahkan ke grup
    bot_just_added = (
        old_status in (ChatMemberStatus.LEFT, ChatMemberStatus.BANNED, ChatMemberStatus.RESTRICTED)
        and new_status in (ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR)
    )

    if not bot_just_added:
        return

    # Daftarkan grup
    register_group(chat.id, chat.title or "")
    logger.info(f"Bot ditambahkan ke grup: {chat.title} ({chat.id})")

    bot_username = context.bot.username
    is_admin = (new_status == ChatMemberStatus.ADMINISTRATOR)

    if is_admin:
        status_text = "✅ Bot sudah menjadi admin!"
        pin_note = "📌 Spawn Pokemon akan otomatis di-*pin* agar mudah dilihat."
    else:
        status_text = (
            "⚠️ *Bot belum dijadikan admin!*\n\n"
            "Untuk fitur penuh, jadikan bot sebagai admin dengan izin:\n"
            "  • Kirim pesan\n"
            "  • Pin pesan\n"
            "  • Hapus pesan _(opsional)_\n\n"
            "_Tanpa admin, spawn tetap jalan tapi pesan tidak bisa di-pin._"
        )
        pin_note = ""

    text = (
        f"🎮 *Pokemon RPG Bot telah bergabung!*\n"
        f"{'═' * 30}\n\n"
        f"Halo semua! Aku adalah bot Pokemon RPG — tangkap, battle, dan kumpulkan Pokemon bersama!\n\n"
        f"🌿 *Cara bermain:*\n"
        f"• Pokemon akan spawn otomatis di grup ini\n"
        f"• Ketik nama Pokemon yang muncul untuk menangkap!\n"
        f"• Gunakan /start di chat pribadi untuk daftar\n"
        f"• /hint untuk petunjuk nama Pokemon\n"
        f"• /battle untuk bertarung\n\n"
        f"{status_text}\n"
        + (f"\n{pin_note}\n" if pin_note else "")
        + f"\n👤 Daftar dulu via [chat pribadi](https://t.me/{bot_username}) lalu bermain di sini!"
    )

    try:
        await context.bot.send_message(
            chat_id=chat.id,
            text=text,
            parse_mode="Markdown",
            disable_web_page_preview=True,
        )
    except Exception as e:
        logger.warning(f"Gagal kirim welcome message ke {chat.id}: {e}")

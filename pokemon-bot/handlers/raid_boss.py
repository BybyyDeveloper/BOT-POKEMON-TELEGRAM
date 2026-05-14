"""Raid Boss Handler — group raid system for top-rarity Pokemon."""
from __future__ import annotations
import json
import logging
import time

from telegram import Update
from telegram.ext import ContextTypes

from database.engine import get_session, get_or_create_user
from database.models import Pokemon
from systems.raid_system import (
    get_active_raid, attack_raid_boss, get_raid_leaderboard,
)
from systems.spawn_system import save_spawn
from config import RARITY_EMOJI
from middlewares.cooldown import cooldown

logger = logging.getLogger(__name__)


def _md_escape(text: str) -> str:
    for ch in r"_*[]()~`>#+-=|{}.!":
        text = text.replace(ch, f"\\{ch}")
    return text


@cooldown(2)
async def raidattack_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return
    if chat.type not in ("group", "supergroup"):
        await update.message.reply_text("❌ Raid hanya tersedia di grup!")
        return

    raid = get_active_raid(chat.id)
    if not raid:
        await update.message.reply_text(
            "❌ Tidak ada Raid Boss aktif di grup ini!\n"
            "_Tunggu owner untuk memulai raid._",
            parse_mode="Markdown"
        )
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if db_user.is_banned:
            return
        team = __import__("json").loads(db_user.active_team or "[]")
        active_pkmn = None
        if team:
            active_pkmn = session.get(Pokemon, team[0])
        if not active_pkmn:
            active_pkmn = session.query(Pokemon).filter_by(owner_id=user.id).first()
        if not active_pkmn:
            await update.message.reply_text(
                "❌ Kamu belum punya Pokemon!\nTangkap Pokemon dulu di grup.",
            )
            return
        if active_pkmn.current_hp <= 0:
            await update.message.reply_text(
                "❌ Pokemon aktif kamu pingsan!\nGunakan /heal dulu."
            )
            return
        pokemon_atk = active_pkmn.base_atk
        pkmn_name = active_pkmn.nickname or active_pkmn.name

    success, msg, spawn_data = attack_raid_boss(
        chat.id, user.id,
        user.username or "", user.first_name or "",
        pokemon_atk,
    )

    if not success:
        await update.message.reply_text(msg, parse_mode="Markdown")
        return

    await update.message.reply_text(msg, parse_mode="Markdown")

    if spawn_data:
        try:
            save_spawn(chat.id, spawn_data)
            rarity_e = RARITY_EMOJI.get(spawn_data["rarity"], "🌟")
            spawn_text = (
                f"🚨 *RAID BOSS DIKALAHKAN!*\n\n"
                f"{rarity_e} *{spawn_data['name']}* muncul di grup!\n\n"
                f"⏱️ Ketik nama Pokemon untuk menangkapnya!\n"
                f"_(Siapapun bisa menangkapnya!)_"
            )
            sprite = spawn_data.get("sprite_url") or spawn_data.get("display_sprite")
            if sprite:
                msg_sent = await context.bot.send_photo(
                    chat_id=chat.id,
                    photo=sprite,
                    caption=spawn_text,
                    parse_mode="Markdown",
                )
            else:
                msg_sent = await context.bot.send_message(
                    chat_id=chat.id,
                    text=spawn_text,
                    parse_mode="Markdown",
                )
            try:
                await context.bot.pin_chat_message(
                    chat_id=chat.id, message_id=msg_sent.message_id, disable_notification=True
                )
            except Exception:
                pass
        except Exception as e:
            logger.error(f"Error spawning defeated raid boss: {e}", exc_info=True)


@cooldown(5)
async def raidstatus_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if not chat:
        return

    raid = get_active_raid(chat.id)
    if not raid:
        await update.message.reply_text(
            "❌ Tidak ada Raid Boss aktif sekarang.\n_Tunggu owner mulai raid!_",
            parse_mode="Markdown"
        )
        return

    rarity_e = RARITY_EMOJI.get(raid["rarity"], "🌟")
    hp_pct = int(raid["current_hp"] / raid["max_hp"] * 100) if raid["max_hp"] > 0 else 0
    hp_bar_len = 16
    filled = int(hp_pct / 100 * hp_bar_len)
    hp_bar = "█" * filled + "░" * (hp_bar_len - filled)

    import time
    elapsed = int(time.time()) - raid["started_at"]
    elapsed_str = f"{elapsed // 60}m {elapsed % 60}s"

    text = (
        f"⚔️ *RAID BOSS AKTIF*\n"
        f"{'─' * 28}\n\n"
        f"{rarity_e} *{raid['pokemon_name']}*\n"
        f"Rarity: {raid['rarity'].upper()}\n\n"
        f"❤️ HP: *{raid['current_hp']:,}/{raid['max_hp']:,}* ({hp_pct}%)\n"
        f"`{hp_bar}`\n\n"
        f"👥 Peserta: *{raid['participant_count']}* trainer\n"
        f"🏆 Top: *{raid['top_attacker'] or '-'}* ({raid['top_damage']:,} dmg)\n"
        f"⏱️ Durasi: {elapsed_str}\n\n"
        f"_HP Total Awal: {raid['max_hp']:,} (anti-cheat verifikasi)_\n\n"
        f"Serang dengan /raidattack!"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


@cooldown(5)
async def raidrank_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if not chat:
        return

    board = get_raid_leaderboard(chat.id)
    if not board:
        await update.message.reply_text("📊 Belum ada data raid di grup ini.")
        return

    lines = ["🏆 *RAID LEADERBOARD*\n", "─" * 25 + "\n\n"]
    medals = ["🥇", "🥈", "🥉"]
    for i, entry in enumerate(board, 1):
        m = medals[i - 1] if i <= 3 else f"{i}."
        lines.append(f"{m} *{entry['name']}* — {entry['damage']:,} dmg\n")
    await update.message.reply_text("".join(lines), parse_mode="Markdown")

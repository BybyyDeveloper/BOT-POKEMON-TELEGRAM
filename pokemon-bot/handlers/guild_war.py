"""Guild War Handler: /guildwar, /guildwarscore, /guildwarrank"""
from __future__ import annotations
import logging

from telegram import Update
from telegram.ext import ContextTypes

from database.engine import get_session, get_or_create_user
from database.models import Guild, User
from systems.guild_war_system import (
    declare_war, get_active_war, get_war_leaderboard, contribute_war_score
)
from middlewares.cooldown import cooldown

logger = logging.getLogger(__name__)


@cooldown(10)
async def guildwar_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/guildwar [nama_guild_target] — Deklarasikan perang dengan guild lain."""
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if not db_user.guild_id:
            await update.message.reply_text("❌ Kamu belum bergabung ke guild!")
            return
        guild = session.get(Guild, db_user.guild_id)
        if not guild:
            await update.message.reply_text("❌ Guild tidak ditemukan.")
            return
        if guild.leader_id != user.id and db_user.guild_role not in ("leader", "co_leader"):
            await update.message.reply_text("❌ Hanya Leader/Co-Leader yang bisa mendeklarasikan perang!")
            return

        my_guild_id = db_user.guild_id
        my_guild_name = guild.name

    active_war = get_active_war(my_guild_id)
    if not context.args:
        if active_war:
            remaining_h = active_war["remaining"] // 3600
            remaining_m = (active_war["remaining"] % 3600) // 60
            await update.message.reply_text(
                f"⚔️ *GUILD WAR AKTIF*\n{'─' * 25}\n"
                f"🔴 *{active_war['attacker_name']}* vs *{active_war['defender_name']}* 🔵\n\n"
                f"📊 Skor:\n"
                f"  🔴 {active_war['attacker_name']}: *{active_war['attacker_score']}*\n"
                f"  🔵 {active_war['defender_name']}: *{active_war['defender_score']}*\n\n"
                f"⏱️ Sisa waktu: *{remaining_h}j {remaining_m}m*\n\n"
                f"_Battle wild Pokemon atau PvP untuk tambah skor war!_",
                parse_mode="Markdown"
            )
        else:
            await update.message.reply_text(
                f"⚔️ *GUILD WAR*\n{'─' * 25}\n"
                f"Tidak ada perang aktif untuk *{my_guild_name}*.\n\n"
                f"Untuk deklarasikan perang:\n"
                f"`/guildwar <nama_guild_target>`\n\n"
                f"Lihat ranking war: /guildwarrank",
                parse_mode="Markdown"
            )
        return

    target_name = " ".join(context.args).strip()
    with get_session() as session:
        target_guild = session.query(Guild).filter_by(name=target_name).first()
        if not target_guild:
            await update.message.reply_text(f"❌ Guild *{target_name}* tidak ditemukan.", parse_mode="Markdown")
            return
        target_id = target_guild.id

    ok, msg = declare_war(my_guild_id, target_id)
    await update.message.reply_text(f"{'✅' if ok else '❌'} {msg}", parse_mode="Markdown")


@cooldown(5)
async def guildwarscore_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/guildwarscore — Lihat skor war aktif."""
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        guild_id = db_user.guild_id

    if not guild_id:
        await update.message.reply_text("❌ Kamu belum bergabung ke guild!")
        return

    war = get_active_war(guild_id)
    if not war:
        await update.message.reply_text("❌ Guild kamu tidak sedang dalam perang.")
        return

    remaining_h = war["remaining"] // 3600
    remaining_m = (war["remaining"] % 3600) // 60
    a_score = war["attacker_score"]
    d_score = war["defender_score"]
    winning = war["attacker_name"] if a_score > d_score else (war["defender_name"] if d_score > a_score else "Draw")

    await update.message.reply_text(
        f"⚔️ *SKOR GUILD WAR*\n{'─' * 25}\n"
        f"🔴 *{war['attacker_name']}*: `{a_score}` poin\n"
        f"🔵 *{war['defender_name']}*: `{d_score}` poin\n\n"
        f"🏆 Unggul: *{winning}*\n"
        f"⏱️ Sisa: *{remaining_h}j {remaining_m}m*\n\n"
        f"_Battle untuk tambah skor guild!_",
        parse_mode="Markdown"
    )


@cooldown(5)
async def guildwarrank_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/guildwarrank — Lihat ranking war guild."""
    leaderboard = get_war_leaderboard()
    if not leaderboard:
        await update.message.reply_text("🏆 Belum ada data war.")
        return

    lines = ["🏆 *GUILD WAR RANKING*\n", f"{'─' * 25}\n\n"]
    medals = ["🥇", "🥈", "🥉"]
    for i, g in enumerate(leaderboard):
        medal = medals[i] if i < 3 else f"*{i+1}.*"
        lines.append(
            f"{medal} {g['emblem']} *{g['name']}* — Lv.{g['level']}\n"
            f"   ⚔️ War Points: *{g['war_points']}*\n"
        )

    await update.message.reply_text("".join(lines), parse_mode="Markdown")

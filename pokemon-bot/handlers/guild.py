from __future__ import annotations
from telegram import Update
from telegram.ext import ContextTypes
from database.engine import get_session, get_or_create_user, get_setting
from database.models import Guild, User
from middlewares.cooldown import cooldown

_DEFAULT_GUILD_COST = 2000


def _guild_cost() -> int:
    try:
        return int(get_setting("guild_create_cost", str(_DEFAULT_GUILD_COST)))
    except ValueError:
        return _DEFAULT_GUILD_COST


@cooldown(5)
async def guild_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    cost = _guild_cost()
    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if not db_user.guild_id:
            await update.message.reply_text(
                f"🏰 *GUILD*\n\n"
                f"Kamu belum bergabung ke guild manapun.\n\n"
                f"📋 *Opsi:*\n"
                f"  /guildcreate <nama> — Buat guild baru (*{cost:,} 💰*)\n"
                f"  /guildjoin <nama> — Bergabung ke guild\n"
                f"  /guildlist — Lihat semua guild",
                parse_mode="Markdown"
            )
            return

        guild = session.get(Guild, db_user.guild_id)
        if not guild:
            db_user.guild_id = None
            await update.message.reply_text("❌ Guild tidak ditemukan.")
            return

        member_count = session.query(User).filter_by(guild_id=guild.id).count()
        is_leader = guild.leader_id == user.id
        leader_user = session.get(User, guild.leader_id)
        leader_name = (leader_user.first_name or leader_user.username or "Unknown") if leader_user else "Unknown"

        g_emblem      = guild.emblem
        g_name        = guild.name
        g_desc        = guild.description or "Belum ada deskripsi"
        g_level       = guild.level
        g_max_members = guild.max_members
        g_coins       = guild.coins
        g_battles     = guild.total_battles

    text = (
        f"{g_emblem} *{g_name}*\n"
        f"{'─' * 28}\n"
        f"📋 _{g_desc}_\n\n"
        f"👑 Leader: *{leader_name}*\n"
        f"⭐ Level: *{g_level}*\n"
        f"👥 Member: *{member_count}/{g_max_members}*\n"
        f"💰 Guild Coins: *{g_coins:,}*\n"
        f"⚔️ Total Battle: *{g_battles}*\n\n"
        + ("_Kamu adalah leader guild ini._\n" if is_leader else "")
        + "_/guildleave untuk keluar dari guild_"
    )

    await update.message.reply_text(text, parse_mode="Markdown")


@cooldown(10)
async def guild_create_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    if not context.args:
        cost = _guild_cost()
        await update.message.reply_text(
            f"❌ Penggunaan: `/guildcreate <nama guild>`\nBiaya: *{cost:,} 💰*",
            parse_mode="Markdown"
        )
        return

    guild_name = " ".join(context.args).strip()[:32]
    if len(guild_name) < 3:
        await update.message.reply_text("❌ Nama guild minimal 3 karakter.")
        return

    cost = _guild_cost()
    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if db_user.guild_id:
            await update.message.reply_text("❌ Kamu sudah bergabung ke guild. Keluar dulu dengan /guildleave.")
            return
        if db_user.coins < cost:
            await update.message.reply_text(
                f"❌ Butuh *{cost:,} 💰* untuk membuat guild.\nKoin kamu: *{db_user.coins:,}*",
                parse_mode="Markdown"
            )
            return
        existing = session.query(Guild).filter_by(name=guild_name).first()
        if existing:
            await update.message.reply_text(f"❌ Guild *{guild_name}* sudah ada!", parse_mode="Markdown")
            return

        db_user.coins -= cost
        guild = Guild(name=guild_name, leader_id=user.id)
        session.add(guild)
        session.flush()
        db_user.guild_id = guild.id

    await update.message.reply_text(
        f"🏰 Guild *{guild_name}* berhasil dibuat!\n"
        f"💰 -{cost:,} Koin\n\n"
        f"_Undang teman dengan /guildjoin {guild_name}_",
        parse_mode="Markdown"
    )


@cooldown(10)
async def guild_join_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    if not context.args:
        await update.message.reply_text("❌ Penggunaan: `/guildjoin <nama guild>`", parse_mode="Markdown")
        return

    guild_name = " ".join(context.args).strip()
    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if db_user.guild_id:
            await update.message.reply_text("❌ Kamu sudah bergabung ke guild. Keluar dulu dengan /guildleave.")
            return
        guild = session.query(Guild).filter_by(name=guild_name).first()
        if not guild:
            await update.message.reply_text(f"❌ Guild *{guild_name}* tidak ditemukan.", parse_mode="Markdown")
            return
        member_count = session.query(User).filter_by(guild_id=guild.id).count()
        if member_count >= guild.max_members:
            await update.message.reply_text("❌ Guild sudah penuh!")
            return
        db_user.guild_id = guild.id
        g_emblem = guild.emblem
        g_name   = guild.name

    await update.message.reply_text(
        f"✅ Bergabung ke guild *{g_name}*! {g_emblem}\n"
        f"_Gunakan /guild untuk info guild._",
        parse_mode="Markdown"
    )


@cooldown(10)
async def guild_leave_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if not db_user.guild_id:
            await update.message.reply_text("❌ Kamu tidak bergabung ke guild manapun.")
            return
        guild = session.get(Guild, db_user.guild_id)
        if guild and guild.leader_id == user.id:
            await update.message.reply_text("❌ Leader tidak bisa keluar. Transfer ownership dulu.")
            return
        db_user.guild_id = None

    await update.message.reply_text("✅ Kamu keluar dari guild.")


@cooldown(10)
async def guild_list_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with get_session() as session:
        guilds = session.query(Guild).order_by(Guild.level.desc()).limit(10).all()
        if not guilds:
            await update.message.reply_text("🏰 Belum ada guild yang dibuat.\nGunakan /guildcreate!")
            return
        lines = ["🏰 *DAFTAR GUILD*\n", "─" * 25 + "\n"]
        rows = []
        for i, g in enumerate(guilds, 1):
            cnt = session.query(User).filter_by(guild_id=g.id).count()
            rows.append(f"*{i}.* {g.emblem} *{g.name}* — Lv.{g.level} | {cnt}/{g.max_members} member\n")

    lines += rows
    lines.append("\n_/guildjoin <nama> untuk bergabung_")
    await update.message.reply_text("".join(lines), parse_mode="Markdown")

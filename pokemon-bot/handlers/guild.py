"""Guild Handler - Modern guild system with ranks, invites, contributions, logs."""
from __future__ import annotations
import time
import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from database.engine import get_session, get_or_create_user, get_setting
from database.models import Guild, User
from systems.guild_system import (
    ROLE_EMOJI, ROLE_DISPLAY, GUILD_LEVEL_EXP, add_guild_exp,
    log_guild_action, donate_to_guild, get_contribution_leaderboard,
    promote_member, demote_member, kick_member, transfer_leadership,
    get_guild_logs,
)
from middlewares.cooldown import cooldown

logger = logging.getLogger(__name__)

_DEFAULT_GUILD_COST = 2000
GUILD_JOIN_COOLDOWN = 24 * 3600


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

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        cost = _guild_cost()

        if not db_user.guild_id:
            await update.message.reply_text(
                f"🏰 *GUILD*\n\n"
                f"Kamu belum bergabung ke guild manapun.\n\n"
                f"📋 *Opsi:*\n"
                f"  /guildcreate <nama> — Buat guild baru (*{cost:,} 💰*)\n"
                f"  /guildjoin <nama> — Bergabung ke guild\n"
                f"  /guildlist — Lihat semua guild\n"
                f"  /guildwar — Info guild war\n"
                f"  /guildwarrank — Ranking war",
                parse_mode="Markdown"
            )
            return

        guild = session.get(Guild, db_user.guild_id)
        if not guild:
            db_user.guild_id = None
            await update.message.reply_text("❌ Guild tidak ditemukan, data direset.")
            return

        member_count = session.query(User).filter_by(guild_id=guild.id).count()
        leader = session.get(User, guild.leader_id)
        leader_name = (leader.first_name or leader.username or "Unknown") if leader else "Unknown"
        my_role = db_user.guild_role or "member"
        role_e = ROLE_EMOJI.get(my_role, "👤")
        role_d = ROLE_DISPLAY.get(my_role, "Member")

        current_exp = guild.exp
        next_level = guild.level + 1
        next_exp = GUILD_LEVEL_EXP.get(next_level, 999999)
        exp_progress = min(100, int(current_exp / max(1, next_exp) * 100)) if guild.level < 10 else 100

        buff_lines = (
            f"  📈 EXP: *x{guild.buff_exp:.2f}* | 💰 Koin: *x{guild.buff_coin:.2f}*\n"
            f"  🎣 Catch: *x{guild.buff_catch:.2f}* | ✨ Shiny: *x{guild.buff_shiny:.2f}*"
        )

        my_guild_id = db_user.guild_id
        g_data = {
            "emblem": guild.emblem, "name": guild.name, "desc": guild.description or "Belum ada deskripsi",
            "level": guild.level, "exp": current_exp, "next_exp": next_exp, "exp_progress": exp_progress,
            "max_members": guild.max_members, "coins": guild.coins, "gems": guild.gems,
            "total_battles": guild.total_battles, "war_points": guild.war_points or 0,
        }

    keyboard = []
    if my_role in ("leader", "co_leader", "officer"):
        keyboard.append([
            InlineKeyboardButton("👥 Member", callback_data=f"guild_members_{my_guild_id}"),
            InlineKeyboardButton("📜 Log", callback_data=f"guild_log_{my_guild_id}"),
        ])
    keyboard.append([
        InlineKeyboardButton("🏆 Kontribusi", callback_data=f"guild_contrib_{my_guild_id}"),
        InlineKeyboardButton("⚔️ War Status", callback_data=f"guild_war_status_{my_guild_id}"),
    ])

    text = (
        f"{g_data['emblem']} *{g_data['name']}*\n"
        f"{'─' * 28}\n"
        f"📋 _{g_data['desc']}_\n\n"
        f"👑 Leader: *{leader_name}*\n"
        f"🎖️ Rolemu: {role_e} *{role_d}*\n"
        f"⭐ Level: *{g_data['level']}* ({g_data['exp']:,}/{g_data['next_exp']:,} EXP) [{exp_progress}%]\n"
        f"👥 Member: *{member_count}/{g_data['max_members']}*\n"
        f"💰 Guild Bank: *{g_data['coins']:,} koin* | *{g_data['gems']} gems*\n"
        f"⚔️ Battles: *{g_data['total_battles']}* | War Points: *{g_data['war_points']}*\n\n"
        f"🎁 *Guild Buff:*\n{buff_lines}\n\n"
        f"_/guilddonate — Donasikan coins/gems ke guild_\n"
        f"_/guildleave — Keluar dari guild_"
    )
    await update.message.reply_text(
        text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else None
    )


async def guild_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    parts = data.split("_")
    action = "_".join(parts[1:-1]) if len(parts) > 2 else parts[1]
    guild_id = int(parts[-1]) if parts[-1].isdigit() else None

    if not guild_id:
        return

    if "members" in data:
        with get_session() as session:
            members = session.query(User).filter_by(guild_id=guild_id).all()
            lines = [f"👥 *Member Guild* ({len(members)})\n{'─' * 25}\n"]
            for m in members:
                role_e = ROLE_EMOJI.get(m.guild_role or "member", "👤")
                name = m.first_name or m.username or f"User {m.id}"
                lines.append(f"{role_e} *{name}* — Lv.{m.level}\n")
        await query.edit_message_text("".join(lines), parse_mode="Markdown")

    elif "log" in data:
        logs = get_guild_logs(guild_id, 15)
        if not logs:
            await query.edit_message_text("📜 Belum ada log guild.")
            return
        lines = ["📜 *Guild Log*\n", f"{'─' * 25}\n"]
        for l in logs:
            ts = time.strftime("%d/%m %H:%M", time.localtime(l["timestamp"]))
            who = f"@{l['username']}" if l["username"] else "System"
            lines.append(f"`{ts}` {who}: {l['detail'] or l['action']}\n")
        await query.edit_message_text("".join(lines), parse_mode="Markdown")

    elif "contrib" in data:
        contribs = get_contribution_leaderboard(guild_id)
        lines = ["🏆 *Top Kontributor*\n", f"{'─' * 25}\n"]
        for i, c in enumerate(contribs, 1):
            lines.append(f"*{i}.* {c['name']} — {c['score']:,} poin\n")
        await query.edit_message_text("".join(lines) or "Belum ada kontribusi.", parse_mode="Markdown")

    elif "war_status" in data:
        from systems.guild_war_system import get_active_war
        war = get_active_war(guild_id)
        if not war:
            await query.edit_message_text("❌ Tidak ada war aktif. Gunakan /guildwar untuk memulai.")
        else:
            remaining_h = war["remaining"] // 3600
            remaining_m = (war["remaining"] % 3600) // 60
            await query.edit_message_text(
                f"⚔️ *WAR AKTIF*\n"
                f"{war['attacker_name']}: *{war['attacker_score']}*\n"
                f"{war['defender_name']}: *{war['defender_score']}*\n"
                f"⏱️ Sisa: {remaining_h}j {remaining_m}m",
                parse_mode="Markdown"
            )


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
        db_user.guild_role = "leader"
        db_user.last_guild_join = int(time.time())
        g_id = guild.id

    log_guild_action(g_id, user.id, "create", f"Guild {guild_name} dibuat", user.username or "")
    await update.message.reply_text(
        f"🏰 Guild *{guild_name}* berhasil dibuat!\n"
        f"💰 -{cost:,} Koin\n\n"
        f"📋 *Perintah Guild:*\n"
        f"  /guild — Info guild\n"
        f"  /guildinvite @user — Undang member\n"
        f"  /guilddonate — Donasi ke guild\n"
        f"  /guildwar — Nyatakan perang",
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
    now = int(time.time())

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if db_user.guild_id:
            await update.message.reply_text("❌ Kamu sudah bergabung ke guild. Keluar dulu dengan /guildleave.")
            return

        last_leave = db_user.last_guild_leave or 0
        if now - last_leave < GUILD_JOIN_COOLDOWN:
            remaining = GUILD_JOIN_COOLDOWN - (now - last_leave)
            h = remaining // 3600
            m = (remaining % 3600) // 60
            await update.message.reply_text(
                f"⏳ Cooldown join guild: *{h}j {m}m* lagi.",
                parse_mode="Markdown"
            )
            return

        guild = session.query(Guild).filter_by(name=guild_name).first()
        if not guild:
            await update.message.reply_text(f"❌ Guild *{guild_name}* tidak ditemukan.", parse_mode="Markdown")
            return
        if not guild.is_public:
            await update.message.reply_text("❌ Guild ini tidak menerima member baru secara publik.")
            return
        if db_user.level < (guild.min_level or 1):
            await update.message.reply_text(
                f"❌ Level kamu ({db_user.level}) kurang. Minimal level *{guild.min_level}*.",
                parse_mode="Markdown"
            )
            return
        member_count = session.query(User).filter_by(guild_id=guild.id).count()
        if member_count >= guild.max_members:
            await update.message.reply_text("❌ Guild sudah penuh!")
            return
        db_user.guild_id = guild.id
        db_user.guild_role = "member"
        db_user.last_guild_join = now
        g_id = guild.id
        g_name = guild.name
        g_emblem = guild.emblem

    log_guild_action(g_id, user.id, "join", f"{user.first_name} bergabung", user.username or "")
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
            member_count = session.query(User).filter_by(guild_id=guild.id).count()
            if member_count > 1:
                await update.message.reply_text(
                    "❌ Leader tidak bisa keluar saat masih ada member.\n"
                    "Transfer ownership dulu dengan `/guildtransfer @user`",
                    parse_mode="Markdown"
                )
                return
            session.delete(guild)
        g_id = db_user.guild_id
        db_user.guild_id = None
        db_user.guild_role = "member"
        db_user.last_guild_leave = int(time.time())

    await update.message.reply_text("✅ Kamu keluar dari guild.")


@cooldown(10)
async def guild_list_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with get_session() as session:
        guilds = session.query(Guild).order_by(Guild.level.desc(), Guild.exp.desc()).limit(10).all()
        if not guilds:
            await update.message.reply_text("🏰 Belum ada guild yang dibuat.\nGunakan /guildcreate!")
            return
        lines = ["🏰 *DAFTAR GUILD*\n", "─" * 25 + "\n\n"]
        for i, g in enumerate(guilds, 1):
            cnt = session.query(User).filter_by(guild_id=g.id).count()
            status = "🔓" if g.is_public else "🔒"
            lines.append(
                f"*{i}.* {g.emblem} *{g.name}* {status}\n"
                f"   ⭐ Lv.{g.level} | 👥 {cnt}/{g.max_members} | ⚔️ {g.war_points or 0} War Points\n"
            )
    lines.append("\n_/guildjoin <nama> untuk bergabung_")
    await update.message.reply_text("".join(lines), parse_mode="Markdown")


@cooldown(5)
async def guild_donate_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/guilddonate <coins> [gems]"""
    user = update.effective_user
    if not user:
        return

    args = context.args or []
    coins = 0
    gems = 0
    try:
        if len(args) >= 1:
            coins = int(args[0])
        if len(args) >= 2:
            gems = int(args[1])
    except ValueError:
        pass

    if coins == 0 and gems == 0:
        await update.message.reply_text(
            "❌ Penggunaan: `/guilddonate <coins> [gems]`\n"
            "Contoh: `/guilddonate 500` atau `/guilddonate 200 5`",
            parse_mode="Markdown"
        )
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if not db_user.guild_id:
            await update.message.reply_text("❌ Kamu belum bergabung ke guild!")
            return
        guild_id = db_user.guild_id

    ok, msg = donate_to_guild(user.id, guild_id, coins, gems)
    await update.message.reply_text(f"{'✅' if ok else '❌'} {msg}", parse_mode="Markdown")


@cooldown(5)
async def guild_kick_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/guildkick @user"""
    user = update.effective_user
    if not user:
        return

    if not update.message.reply_to_message and not context.args:
        await update.message.reply_text("❌ Reply ke pesan member yang ingin di-kick atau `/guildkick @username`", parse_mode="Markdown")
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if not db_user.guild_id:
            await update.message.reply_text("❌ Kamu belum bergabung ke guild!")
            return

        target_id = None
        if update.message.reply_to_message:
            target_id = update.message.reply_to_message.from_user.id
        elif context.args:
            uname = context.args[0].lstrip("@")
            target_user = session.query(User).filter_by(username=uname).first()
            if target_user:
                target_id = target_user.id

        if not target_id:
            await update.message.reply_text("❌ User tidak ditemukan.")
            return

        guild_id = db_user.guild_id

    ok, msg = kick_member(guild_id, user.id, target_id)
    await update.message.reply_text(f"{'✅' if ok else '❌'} {msg}", parse_mode="Markdown")


@cooldown(5)
async def guild_promote_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/guildpromote @user"""
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if not db_user.guild_id:
            await update.message.reply_text("❌ Kamu belum bergabung ke guild!")
            return

        target_id = None
        if update.message.reply_to_message:
            target_id = update.message.reply_to_message.from_user.id
        elif context.args:
            uname = context.args[0].lstrip("@")
            target_user = session.query(User).filter_by(username=uname).first()
            if target_user:
                target_id = target_user.id

        if not target_id:
            await update.message.reply_text("❌ User tidak ditemukan. Reply ke pesan member.")
            return
        guild_id = db_user.guild_id

    ok, msg = promote_member(guild_id, user.id, target_id)
    await update.message.reply_text(f"{'✅' if ok else '❌'} {msg}", parse_mode="Markdown")


@cooldown(5)
async def guild_demote_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/guilddemote @user"""
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if not db_user.guild_id:
            return
        target_id = None
        if update.message.reply_to_message:
            target_id = update.message.reply_to_message.from_user.id
        elif context.args:
            uname = context.args[0].lstrip("@")
            target_user = session.query(User).filter_by(username=uname).first()
            if target_user:
                target_id = target_user.id
        if not target_id:
            await update.message.reply_text("❌ User tidak ditemukan.")
            return
        guild_id = db_user.guild_id

    ok, msg = demote_member(guild_id, user.id, target_id)
    await update.message.reply_text(f"{'✅' if ok else '❌'} {msg}", parse_mode="Markdown")


@cooldown(5)
async def guild_transfer_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/guildtransfer @user"""
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if not db_user.guild_id:
            return
        guild = session.get(Guild, db_user.guild_id)
        if not guild or guild.leader_id != user.id:
            await update.message.reply_text("❌ Kamu bukan leader guild.")
            return
        target_id = None
        if update.message.reply_to_message:
            target_id = update.message.reply_to_message.from_user.id
        elif context.args:
            uname = context.args[0].lstrip("@")
            target_user = session.query(User).filter_by(username=uname).first()
            if target_user:
                target_id = target_user.id
        if not target_id:
            await update.message.reply_text("❌ User tidak ditemukan.")
            return
        guild_id = db_user.guild_id

    ok, msg = transfer_leadership(guild_id, user.id, target_id)
    await update.message.reply_text(f"{'✅' if ok else '❌'} {msg}", parse_mode="Markdown")

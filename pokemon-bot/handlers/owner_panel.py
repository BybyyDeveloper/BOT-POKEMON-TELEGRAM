"""
Owner Panel — Full inline keyboard multi-level menu.
Callback pattern: ^owp_
Waiting state stored in context.user_data["ow_waiting"]
"""
from __future__ import annotations
import logging
import time
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from config import OWNER_IDS, SHOP_ITEMS, RARITY_EMOJI
from systems.event_system import (
    EVENT_CATALOG, get_active_event, start_event, stop_event,
    format_event_status, get_event_history,
)
import config as cfg

logger = logging.getLogger(__name__)

# ── Auth ──────────────────────────────────────────────────────────────────────

def is_owner(user_id: int) -> bool:
    return user_id in OWNER_IDS


# ── Keyboard builders ─────────────────────────────────────────────────────────

def _kb_main(stats: dict) -> InlineKeyboardMarkup:
    ev = get_active_event()
    ev_label = f"🎉 Event: {ev.name[:12]}..." if ev else "🎉 Events"
    maint = "🔴 Maintenance ON" if cfg.MAINTENANCE_MODE else "🟢 Maintenance OFF"
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📊 Statistik",        callback_data="owp_stats"),
            InlineKeyboardButton("👥 User Mgmt",         callback_data="owp_users"),
        ],
        [
            InlineKeyboardButton("🎒 Pokemon Mgmt",      callback_data="owp_pokemon"),
            InlineKeyboardButton("💰 Economy",           callback_data="owp_economy"),
        ],
        [
            InlineKeyboardButton("🌿 Spawn Control",     callback_data="owp_spawn"),
            InlineKeyboardButton(ev_label,               callback_data="owp_events"),
        ],
        [
            InlineKeyboardButton("🛒 Harga Shop",        callback_data="owp_shop"),
            InlineKeyboardButton("📢 Broadcast",         callback_data="owp_broadcast"),
        ],
        [
            InlineKeyboardButton("⚙️ System",            callback_data="owp_system"),
            InlineKeyboardButton("📋 Logs",              callback_data="owp_logs"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh",           callback_data="owp_refresh"),
        ],
    ])


def _kb_back(to: str = "owp_home") -> list:
    return [InlineKeyboardButton("◀️ Kembali", callback_data=to)]


def _kb_events() -> InlineKeyboardMarkup:
    ev = get_active_event()
    rows = []
    # 2 event per baris
    events = list(EVENT_CATALOG.items())
    for i in range(0, len(events), 2):
        row = []
        for key, data in events[i:i+2]:
            row.append(InlineKeyboardButton(
                f"{data['emoji']} {data['name'][:14]}",
                callback_data=f"owp_ev_pick_{key}"
            ))
        rows.append(row)

    control_row = []
    if ev:
        control_row.append(InlineKeyboardButton("⏹️ Stop Event", callback_data="owp_ev_stop"))
    control_row.append(InlineKeyboardButton("📜 Riwayat", callback_data="owp_ev_history"))
    rows.append(control_row)
    rows.append(_kb_back())
    return InlineKeyboardMarkup(rows)


def _kb_shop() -> InlineKeyboardMarkup:
    rows = []
    items = list(SHOP_ITEMS.items())
    for i in range(0, len(items), 2):
        row = []
        for key, data in items[i:i+2]:
            row.append(InlineKeyboardButton(
                f"{data['emoji']} {key.capitalize()} {data['price']:,}💰",
                callback_data=f"owp_shop_edit_{key}"
            ))
        rows.append(row)
    rows.append([InlineKeyboardButton("🔄 Reset Harga Default", callback_data="owp_shop_reset")])
    rows.append(_kb_back())
    return InlineKeyboardMarkup(rows)


def _kb_system() -> InlineKeyboardMarkup:
    maint = "🔴 Matikan Maintenance" if cfg.MAINTENANCE_MODE else "🟢 Aktifkan Maintenance"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(maint, callback_data="owp_sys_maintenance")],
        [
            InlineKeyboardButton("✨ Shiny Rate",       callback_data="owp_sys_shinyrate"),
            InlineKeyboardButton("👑 Alpha Rate",       callback_data="owp_sys_alpharate"),
        ],
        [
            InlineKeyboardButton("⏱️ Spawn Interval",  callback_data="owp_sys_spawninterval"),
            InlineKeyboardButton("📊 Global Stats",     callback_data="owp_sys_globalstats"),
        ],
        [
            InlineKeyboardButton("⚔️ Battle Difficulty", callback_data="owp_sys_battledifficulty"),
            InlineKeyboardButton("💊 Heal Cost",          callback_data="owp_sys_healcost"),
        ],
        [
            InlineKeyboardButton("🏰 Guild Cost",        callback_data="owp_sys_guildcost"),
        ],
        _kb_back(),
    ])


def _kb_spawn() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🌿 Spawn di Chat Ini", callback_data="owp_spawn_here")],
        [InlineKeyboardButton("🌐 Spawn di Semua Group", callback_data="owp_spawn_all")],
        [
            InlineKeyboardButton("🌟 Spawn Legendary", callback_data="owp_spawn_rarity_legendary"),
            InlineKeyboardButton("✨ Spawn Mythical",   callback_data="owp_spawn_rarity_mythical"),
        ],
        [
            InlineKeyboardButton("🔮 Spawn UB",         callback_data="owp_spawn_rarity_ultra_beast"),
            InlineKeyboardButton("💜 Spawn Epic",        callback_data="owp_spawn_rarity_epic"),
        ],
        [InlineKeyboardButton("🧹 Clear Semua Spawn", callback_data="owp_spawn_clear")],
        [InlineKeyboardButton("⏱️ Set Spawn Rate", callback_data="owp_spawn_setrate")],
        _kb_back(),
    ])


def _kb_economy() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💰 Give Coins ke User", callback_data="owp_eco_givecoins")],
        [InlineKeyboardButton("💎 Give Gems ke User",  callback_data="owp_eco_givegems")],
        [InlineKeyboardButton("⭐ Give EXP ke User",   callback_data="owp_eco_giveexp")],
        [InlineKeyboardButton("🎯 Set Coins User",     callback_data="owp_eco_setcoins")],
        [
            InlineKeyboardButton("🎁 Give Coins Semua", callback_data="owp_eco_giveallcoins"),
            InlineKeyboardButton("💎 Give Gems Semua",  callback_data="owp_eco_giveallgems"),
        ],
        [InlineKeyboardButton("🎒 Give Item ke User",  callback_data="owp_eco_giveitem")],
        _kb_back(),
    ])


def _kb_pokemon() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎁 Give Pokemon",       callback_data="owp_pkmn_give")],
        [InlineKeyboardButton("🎲 Give Random Pokemon", callback_data="owp_pkmn_random")],
        [InlineKeyboardButton("🗑️ Ambil Pokemon User", callback_data="owp_pkmn_take")],
        [InlineKeyboardButton("✏️ Edit Pokemon User",  callback_data="owp_pkmn_edit")],
        [InlineKeyboardButton("🔄 Reset Pokemon User", callback_data="owp_pkmn_reset")],
        _kb_back(),
    ])


def _kb_users() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔍 Info User",          callback_data="owp_usr_info")],
        [
            InlineKeyboardButton("🚫 Ban User",        callback_data="owp_usr_ban"),
            InlineKeyboardButton("✅ Unban User",      callback_data="owp_usr_unban"),
        ],
        [InlineKeyboardButton("📊 Set Level User",     callback_data="owp_usr_setlevel")],
        [
            InlineKeyboardButton("👑 Jadikan Admin",   callback_data="owp_usr_setadmin"),
            InlineKeyboardButton("❌ Hapus Admin",     callback_data="owp_usr_removeadmin"),
        ],
        [InlineKeyboardButton("🔄 Reset Data User",    callback_data="owp_usr_reset")],
        [InlineKeyboardButton("💣 Hapus User dari DB", callback_data="owp_usr_delete")],
        _kb_back(),
    ])


def _kb_broadcast() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("👤 Broadcast ke Semua User",     callback_data="owp_bc_all")],
        [InlineKeyboardButton("💬 Broadcast ke Semua Grup",     callback_data="owp_bc_groups")],
        [InlineKeyboardButton("📣 Broadcast Semua (User+Grup)", callback_data="owp_bc_both")],
        [InlineKeyboardButton("🎯 Kirim ke Satu Grup",          callback_data="owp_bc_onegroup")],
        _kb_back(),
    ])


# ── Stats builder ─────────────────────────────────────────────────────────────

def _get_stats() -> dict:
    from database.engine import get_session
    from database.models import User, Pokemon, RegisteredGroup, ActiveSpawn
    with get_session() as session:
        return {
            "users":        session.query(User).count(),
            "banned":       session.query(User).filter_by(is_banned=True).count(),
            "pokemon":      session.query(Pokemon).count(),
            "groups":       session.query(RegisteredGroup).count(),
            "active_spawns": session.query(ActiveSpawn).count(),
        }


def _system_text() -> str:
    from database.engine import get_setting
    heal_cost    = get_setting("heal_cost", "50")
    guild_cost   = get_setting("guild_create_cost", "2000")
    battle_diff  = get_setting("battle_difficulty", "normal")
    diff_emoji   = {"easy": "🟢", "normal": "🟡", "hard": "🔴", "brutal": "💀"}.get(battle_diff, "🟡")
    return (
        f"⚙️ *SYSTEM SETTINGS*\n{'─'*28}\n\n"
        f"🔧 Maintenance: {'ON 🔴' if cfg.MAINTENANCE_MODE else 'OFF 🟢'}\n"
        f"✨ Shiny Rate: *{cfg.SHINY_RATE:.4f}* ({cfg.SHINY_RATE*100:.2f}%)\n"
        f"👑 Alpha Rate: *{cfg.ALPHA_RATE:.4f}* ({cfg.ALPHA_RATE*100:.2f}%)\n"
        f"⏱️ Spawn Interval: *{cfg.SPAWN_INTERVAL_MINUTES} menit*\n"
        f"⚔️ Battle Difficulty: {diff_emoji} *{battle_diff.upper()}*\n"
        f"💊 Heal Cost: *{int(heal_cost):,} 💰*\n"
        f"🏰 Guild Cost: *{int(guild_cost):,} 💰*\n\n"
        f"_Pilih pengaturan:_"
    )


def _panel_text(stats: dict) -> str:
    ev = get_active_event()
    if ev:
        ev_text = f"*{ev.name}* — {ev.remaining_minutes}m tersisa"
    else:
        ev_text = "Tidak ada event aktif"
    return (
        f"👑 *OWNER PANEL*\n"
        f"{'═' * 30}\n\n"
        f"📊 *Statistik:*\n"
        f"  👥 Users: *{stats['users']}* (banned: {stats['banned']})\n"
        f"  🎒 Pokemon: *{stats['pokemon']}*\n"
        f"  💬 Groups: *{stats['groups']}*\n"
        f"  🌿 Active Spawns: *{stats['active_spawns']}*\n\n"
        f"🎉 *Event:* {ev_text}\n"
        f"🔧 *Maintenance:* {'ON 🔴' if cfg.MAINTENANCE_MODE else 'OFF 🟢'}\n"
        f"✨ *Shiny Rate:* {cfg.SHINY_RATE:.3f} ({cfg.SHINY_RATE*100:.1f}%)\n"
        f"👑 *Alpha Rate:* {cfg.ALPHA_RATE:.3f} ({cfg.ALPHA_RATE*100:.1f}%)\n"
        f"⏱️ *Spawn Interval:* {cfg.SPAWN_INTERVAL_MINUTES} menit\n\n"
        f"_Pilih menu untuk aksi:_"
    )


# ── Main entry ────────────────────────────────────────────────────────────────

async def owner_panel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not is_owner(user.id):
        await update.message.reply_text("👑 Hanya untuk Owner bot.")
        return
    stats = _get_stats()
    await update.message.reply_text(
        _panel_text(stats),
        parse_mode="Markdown",
        reply_markup=_kb_main(stats),
    )


# ── Waiting-state message handler ─────────────────────────────────────────────

async def owner_waiting_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Returns True if message was consumed by waiting state."""
    user = update.effective_user
    if not user or not is_owner(user.id):
        return False
    state = context.user_data.get("ow_waiting")
    if not state:
        return False

    text = (update.message.text or "").strip()
    action = state.get("action", "")
    context.user_data.pop("ow_waiting", None)

    async def _reply(msg: str):
        await update.message.reply_text(msg, parse_mode="Markdown")

    # ── Shop price ──────────────────────────────────────────────────────────
    if action == "set_shop_price":
        item = state["item"]
        try:
            price = int(text)
            if price < 0:
                raise ValueError
        except ValueError:
            await _reply("❌ Harga tidak valid. Harus angka positif.")
            return True
        from systems.shop_config import set_shop_price
        set_shop_price(item, price)
        item_data = SHOP_ITEMS.get(item, {})
        await _reply(
            f"✅ Harga *{item_data.get('emoji','')} {item.capitalize()}* "
            f"diubah ke *{price:,} 💰*"
        )

    # ── Event duration ──────────────────────────────────────────────────────
    elif action == "start_event":
        event_type = state["event_type"]
        try:
            duration = int(text)
            if duration < 1 or duration > 1440:
                raise ValueError
        except ValueError:
            await _reply("❌ Durasi tidak valid. Masukkan menit (1-1440).")
            return True
        ok, err = start_event(
            event_type, duration,
            user.id, user.first_name or "Owner",
        )
        if not ok:
            await _reply(err)
            return True
        catalog = EVENT_CATALOG[event_type]
        # Broadcast ke semua user dan semua grup
        from database.engine import get_session
        from database.models import User, RegisteredGroup
        with get_session() as session:
            user_ids  = [u.id for u in session.query(User).filter_by(is_banned=False).all()]
            group_ids = [g.chat_id for g in session.query(RegisteredGroup).all()]
        event_msg = (
            f"{catalog['emoji']} *EVENT DIMULAI: {catalog['name']}!*\n\n"
            f"📋 {catalog['desc']}\n"
            f"⏳ Durasi: *{duration} menit*\n\n"
            f"_Selamat bersenang-senang, Trainer!_ 🎉"
        )
        u_ok = g_ok = 0
        for uid in user_ids:
            try:
                await context.bot.send_message(uid, event_msg, parse_mode="Markdown")
                u_ok += 1
            except Exception:
                pass
        for gid in group_ids:
            try:
                await context.bot.send_message(gid, event_msg, parse_mode="Markdown")
                g_ok += 1
            except Exception:
                pass
        await _reply(
            f"✅ Event *{catalog['name']}* dimulai!\n"
            f"⏳ Durasi: *{duration} menit*\n"
            f"📢 User: *{u_ok}* | 💬 Grup: *{g_ok}*"
        )

    # ── Give coins ──────────────────────────────────────────────────────────
    elif action == "give_coins":
        parts = text.split()
        if len(parts) < 2:
            await _reply("❌ Format: `<user_id> <amount>`")
            return True
        try:
            target_id = int(parts[0])
            amount = int(parts[1])
        except ValueError:
            await _reply("❌ Format tidak valid.")
            return True
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            u.coins += amount
            name = u.first_name or u.username or str(target_id)
        await _reply(f"✅ 💰 +{amount:,} koin diberikan ke *{name}*")

    # ── Give gems ───────────────────────────────────────────────────────────
    elif action == "give_gems":
        parts = text.split()
        if len(parts) < 2:
            await _reply("❌ Format: `<user_id> <amount>`")
            return True
        try:
            target_id = int(parts[0])
            amount = int(parts[1])
        except ValueError:
            await _reply("❌ Format tidak valid.")
            return True
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            u.gems += amount
            name = u.first_name or u.username or str(target_id)
        await _reply(f"✅ 💎 +{amount} gems diberikan ke *{name}*")

    # ── Give exp ────────────────────────────────────────────────────────────
    elif action == "give_exp":
        parts = text.split()
        if len(parts) < 2:
            await _reply("❌ Format: `<user_id> <amount>`")
            return True
        try:
            target_id = int(parts[0])
            amount = int(parts[1])
        except ValueError:
            await _reply("❌ Format tidak valid.")
            return True
        from database.engine import get_session, get_or_create_user
        from systems.level_system import add_exp_and_coins
        with get_session() as session:
            u = session.get(__import__("database.models", fromlist=["User"]).User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            leveled, new_lv = add_exp_and_coins(session, u, amount, 0)
            name = u.first_name or u.username or str(target_id)
            lv_text = f" → Level {new_lv}!" if leveled else ""
        await _reply(f"✅ ⭐ +{amount:,} EXP diberikan ke *{name}*{lv_text}")

    # ── Set coins ───────────────────────────────────────────────────────────
    elif action == "set_coins":
        parts = text.split()
        if len(parts) < 2:
            await _reply("❌ Format: `<user_id> <amount>`")
            return True
        try:
            target_id = int(parts[0])
            amount = int(parts[1])
        except ValueError:
            await _reply("❌ Format tidak valid.")
            return True
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            old = u.coins
            u.coins = amount
            name = u.first_name or u.username or str(target_id)
        await _reply(f"✅ Koin *{name}*: {old:,} → *{amount:,}*")

    # ── Give all coins ──────────────────────────────────────────────────────
    elif action == "give_all_coins":
        try:
            amount = int(text)
        except ValueError:
            await _reply("❌ Masukkan jumlah angka.")
            return True
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            users = session.query(User).filter_by(is_banned=False).all()
            count = len(users)
            for u in users:
                u.coins += amount
        await _reply(f"✅ 💰 +{amount:,} koin diberikan ke *{count}* user!")

    # ── Give all gems ───────────────────────────────────────────────────────
    elif action == "give_all_gems":
        try:
            amount = int(text)
        except ValueError:
            await _reply("❌ Masukkan jumlah angka.")
            return True
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            users = session.query(User).filter_by(is_banned=False).all()
            count = len(users)
            for u in users:
                u.gems += amount
        await _reply(f"✅ 💎 +{amount} gems diberikan ke *{count}* user!")

    # ── Give item ───────────────────────────────────────────────────────────
    elif action == "give_item":
        parts = text.split()
        if len(parts) < 3:
            await _reply("❌ Format: `<user_id> <item> <qty>`\nItem: " + ", ".join(f"`{k}`" for k in SHOP_ITEMS))
            return True
        try:
            target_id = int(parts[0])
            item_name = parts[1].lower()
            qty = int(parts[2])
        except ValueError:
            await _reply("❌ Format tidak valid.")
            return True
        if item_name not in SHOP_ITEMS:
            await _reply(f"❌ Item *{item_name}* tidak ada.")
            return True
        from database.engine import get_session
        from database.models import User
        from systems.economy_system import add_item
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            add_item(u, item_name, qty)
            name = u.first_name or u.username or str(target_id)
        item_data = SHOP_ITEMS[item_name]
        await _reply(f"✅ {item_data['emoji']} *{qty}x {item_name.capitalize()}* diberikan ke *{name}*")

    # ── Set battle difficulty ────────────────────────────────────────────────
    elif action == "set_battledifficulty":
        val = text.lower().strip()
        if val not in ("easy", "normal", "hard", "brutal"):
            await _reply("❌ Pilihan tidak valid. Gunakan: `easy` | `normal` | `hard` | `brutal`")
            return True
        from database.engine import set_setting
        set_setting("battle_difficulty", val)
        diff_emoji = {"easy": "🟢", "normal": "🟡", "hard": "🔴", "brutal": "💀"}.get(val, "🟡")
        await _reply(f"✅ Battle Difficulty diset ke {diff_emoji} *{val.upper()}*")

    # ── Set heal cost ────────────────────────────────────────────────────────
    elif action == "set_healcost":
        try:
            cost = max(0, int(text))
        except ValueError:
            await _reply("❌ Masukkan angka yang valid.")
            return True
        from database.engine import set_setting
        set_setting("heal_cost", str(cost))
        await _reply(f"✅ Heal Cost diset ke *{cost:,} 💰*")

    # ── Set guild cost ───────────────────────────────────────────────────────
    elif action == "set_guildcost":
        try:
            cost = max(0, int(text))
        except ValueError:
            await _reply("❌ Masukkan angka yang valid.")
            return True
        from database.engine import set_setting
        set_setting("guild_create_cost", str(cost))
        await _reply(f"✅ Guild Creation Cost diset ke *{cost:,} 💰*")

    # ── Set shiny rate ──────────────────────────────────────────────────────
    elif action == "set_shinyrate":
        try:
            rate = float(text)
            if not (0.0001 <= rate <= 0.5):
                raise ValueError
        except ValueError:
            await _reply("❌ Rate tidak valid. Contoh: `0.002` (0.2%)")
            return True
        cfg.SHINY_RATE = rate
        await _reply(f"✅ Shiny Rate diubah ke *{rate:.4f}* ({rate*100:.2f}%)")

    # ── Set alpha rate ──────────────────────────────────────────────────────
    elif action == "set_alpharate":
        try:
            rate = float(text)
            if not (0.0001 <= rate <= 0.5):
                raise ValueError
        except ValueError:
            await _reply("❌ Rate tidak valid. Contoh: `0.005`")
            return True
        cfg.ALPHA_RATE = rate
        await _reply(f"✅ Alpha Rate diubah ke *{rate:.4f}* ({rate*100:.2f}%)")

    # ── Set spawn interval ──────────────────────────────────────────────────
    elif action == "set_spawninterval":
        try:
            mins = int(text)
            if not (1 <= mins <= 120):
                raise ValueError
        except ValueError:
            await _reply("❌ Interval tidak valid. Masukkan 1-120 menit.")
            return True
        cfg.SPAWN_INTERVAL_MINUTES = mins
        from database.engine import set_setting
        set_setting("spawn_interval", str(mins))

        # Reschedule spawn job langsung tanpa perlu restart bot
        jq = context.job_queue
        if jq:
            for job in jq.get_jobs_by_name("spawn_job"):
                job.schedule_removal()
            from main import spawn_job
            jq.run_repeating(spawn_job, interval=mins * 60, first=10, name="spawn_job")
            await _reply(f"✅ Spawn interval diubah ke *{mins} menit*\n_Langsung aktif sekarang!_")
        else:
            await _reply(f"✅ Spawn interval diubah ke *{mins} menit*\n_Tersimpan — berlaku setelah restart bot._")

    # ── Ban user ────────────────────────────────────────────────────────────
    elif action == "ban_user":
        parts = text.split(maxsplit=1)
        try:
            target_id = int(parts[0])
        except (ValueError, IndexError):
            await _reply("❌ Format: `<user_id> [alasan]`")
            return True
        reason = parts[1] if len(parts) > 1 else "Diban oleh Owner"
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            u.is_banned = True
            u.ban_reason = reason
            name = u.first_name or u.username or str(target_id)
        await _reply(f"🚫 *{name}* dibanned.\nAlasan: _{reason}_")

    # ── Unban user ──────────────────────────────────────────────────────────
    elif action == "unban_user":
        try:
            target_id = int(text)
        except ValueError:
            await _reply("❌ Masukkan user_id.")
            return True
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            u.is_banned = False
            u.ban_reason = ""
            name = u.first_name or u.username or str(target_id)
        await _reply(f"✅ *{name}* di-unban.")

    # ── User info ───────────────────────────────────────────────────────────
    elif action == "user_info":
        try:
            target_id = int(text)
        except ValueError:
            await _reply("❌ Masukkan user_id.")
            return True
        from database.engine import get_session
        from database.models import User, Pokemon
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            pkmn_count = session.query(Pokemon).filter_by(owner_id=target_id).count()
            shiny_count = session.query(Pokemon).filter_by(owner_id=target_id, is_shiny=True).count()
            name = u.first_name or u.username or str(target_id)
            info = (
                f"👤 *Info User: {name}*\n"
                f"{'─'*25}\n"
                f"🆔 ID: `{u.id}`\n"
                f"📛 Username: @{u.username or 'N/A'}\n"
                f"⭐ Level: {u.level} | EXP: {u.exp}\n"
                f"💰 Koin: {u.coins:,} | 💎 Gems: {u.gems}\n"
                f"🎒 Pokemon: {pkmn_count} | ✨ Shiny: {shiny_count}\n"
                f"🎯 Catches: {u.total_catches}\n"
                f"⚔️ Battles: {u.total_battles} | Wins: {u.total_wins}\n"
                f"🔥 Streak: {u.daily_streak} hari\n"
                f"🚫 Banned: {'Ya (' + u.ban_reason + ')' if u.is_banned else 'Tidak'}\n"
                f"👑 Admin: {'Ya' if u.is_admin else 'Tidak'}"
            )
        await _reply(info)

    # ── Set level ───────────────────────────────────────────────────────────
    elif action == "set_level":
        parts = text.split()
        if len(parts) < 2:
            await _reply("❌ Format: `<user_id> <level>`")
            return True
        try:
            target_id = int(parts[0])
            level = max(1, min(1000, int(parts[1])))
        except ValueError:
            await _reply("❌ Format tidak valid.")
            return True
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            u.level = level
            u.exp = 0
            name = u.first_name or u.username or str(target_id)
        await _reply(f"✅ Level *{name}* diset ke *{level}*")

    # ── Set admin ───────────────────────────────────────────────────────────
    elif action == "set_admin":
        try:
            target_id = int(text)
        except ValueError:
            await _reply("❌ Masukkan user_id.")
            return True
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            u.is_admin = True
            name = u.first_name or u.username or str(target_id)
        if target_id not in cfg.ADMIN_IDS:
            cfg.ADMIN_IDS.append(target_id)
        await _reply(f"✅ *{name}* dijadikan Admin.")

    # ── Remove admin ────────────────────────────────────────────────────────
    elif action == "remove_admin":
        try:
            target_id = int(text)
        except ValueError:
            await _reply("❌ Masukkan user_id.")
            return True
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            u.is_admin = False
            name = u.first_name or u.username or str(target_id)
        if target_id in cfg.ADMIN_IDS:
            cfg.ADMIN_IDS.remove(target_id)
        await _reply(f"✅ *{name}* dihapus dari Admin.")

    # ── Reset data user (keep account, reset stats) ──────────────────────────
    elif action == "reset_user":
        try:
            target_id = int(text)
        except ValueError:
            await _reply("❌ Masukkan user_id yang valid.")
            return True
        from database.engine import get_session
        from database.models import User, Pokemon
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            pkmn_count = session.query(Pokemon).filter_by(owner_id=target_id).count()
            session.query(Pokemon).filter_by(owner_id=target_id).delete(synchronize_session=False)
            u.coins = 500
            u.gems = 10
            u.level = 1
            u.exp = 0
            u.total_catches = 0
            u.total_battles = 0
            u.total_wins = 0
            u.daily_streak = 0
            u.inventory = "{}"
            u.active_team = "[]"
            u.badges = "[]"
            u.achievements = "[]"
            u.reputation = 0
            u.title = "Rookie Trainer"
            u.pokedex_count = 0
            name = u.first_name or u.username or str(target_id)
        await _reply(f"🔄 Data *{name}* direset!\n🗑️ {pkmn_count} Pokemon dihapus, akun tetap ada.")

    # ── Hapus user dari database (complete deletion) ──────────────────────────
    elif action == "delete_user":
        try:
            target_id = int(text)
        except ValueError:
            await _reply("❌ Masukkan user_id yang valid.")
            return True
        if target_id in OWNER_IDS:
            await _reply("❌ Tidak bisa menghapus akun Owner!")
            return True
        from database.engine import get_session, set_setting
        from database.models import User, Pokemon, Guild, Battle, Marketplace, Achievement, EconomyLog
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            name = u.first_name or u.username or str(target_id)

            # 1. Hapus marketplace listings milik pokemon user ini
            pkmn_ids = [p.id for p in session.query(Pokemon).filter_by(owner_id=target_id).all()]
            if pkmn_ids:
                session.query(Marketplace).filter(
                    Marketplace.pokemon_id.in_(pkmn_ids)
                ).delete(synchronize_session=False)

            # 2. Hapus semua pokemon user
            pkmn_count = len(pkmn_ids)
            session.query(Pokemon).filter_by(owner_id=target_id).delete(synchronize_session=False)

            # 3. Hapus achievements
            session.query(Achievement).filter_by(user_id=target_id).delete(synchronize_session=False)

            # 4. Hapus economy logs
            session.query(EconomyLog).filter_by(user_id=target_id).delete(synchronize_session=False)

            # 5. Hapus battle records
            session.query(Battle).filter(
                (Battle.challenger_id == target_id) | (Battle.opponent_id == target_id)
            ).delete(synchronize_session=False)

            # 6. Tangani guild
            if u.guild_id:
                guild = session.get(Guild, u.guild_id)
                if guild and guild.leader_id == target_id:
                    # User adalah leader — cari member lain untuk transfer atau bubarkan
                    other_member = (
                        session.query(User)
                        .filter(User.guild_id == guild.id, User.id != target_id)
                        .first()
                    )
                    if other_member:
                        guild.leader_id = other_member.id
                        u.guild_id = None
                    else:
                        # Guild kosong, bubarkan
                        session.delete(guild)
                        u.guild_id = None
                else:
                    u.guild_id = None

            # 7. Hapus BotSettings terkait user (setbattle key)
            from database.models import BotSettings
            btl_key = session.get(BotSettings, f"btl_{target_id}")
            if btl_key:
                session.delete(btl_key)

            # 8. Hapus user
            session.delete(u)

        await _reply(
            f"💣 *{name}* (`{target_id}`) telah dihapus dari database!\n\n"
            f"🗑️ {pkmn_count} Pokemon dihapus\n"
            f"✅ Semua data terkait dibersihkan."
        )

    # ── Broadcast ───────────────────────────────────────────────────────────
    elif action == "broadcast":
        from database.engine import get_session
        from database.models import User
        with get_session() as session:
            user_ids = [u.id for u in session.query(User).filter_by(is_banned=False).all()]
        sent = failed = 0
        for uid in user_ids:
            try:
                await context.bot.send_message(
                    uid,
                    f"📢 *PENGUMUMAN*\n\n{text}",
                    parse_mode="Markdown"
                )
                sent += 1
            except Exception:
                failed += 1
        await _reply(f"✅ Broadcast selesai!\n📤 Terkirim: *{sent}* | ❌ Gagal: *{failed}*")

    # ── Broadcast ke semua grup ──────────────────────────────────────────────
    elif action == "broadcast_groups":
        from database.engine import get_session
        from database.models import RegisteredGroup
        with get_session() as session:
            group_ids = [g.chat_id for g in session.query(RegisteredGroup).all()]
        sent = failed = 0
        for gid in group_ids:
            try:
                await context.bot.send_message(
                    gid,
                    f"📢 *PENGUMUMAN*\n\n{text}",
                    parse_mode="Markdown"
                )
                sent += 1
            except Exception:
                failed += 1
        await _reply(f"✅ Broadcast grup selesai!\n💬 Terkirim: *{sent}* | ❌ Gagal: *{failed}*")

    # ── Broadcast ke semua user + grup ──────────────────────────────────────
    elif action == "broadcast_both":
        from database.engine import get_session
        from database.models import User, RegisteredGroup
        with get_session() as session:
            user_ids  = [u.id for u in session.query(User).filter_by(is_banned=False).all()]
            group_ids = [g.chat_id for g in session.query(RegisteredGroup).all()]
        u_sent = u_fail = g_sent = g_fail = 0
        for uid in user_ids:
            try:
                await context.bot.send_message(uid, f"📢 *PENGUMUMAN*\n\n{text}", parse_mode="Markdown")
                u_sent += 1
            except Exception:
                u_fail += 1
        for gid in group_ids:
            try:
                await context.bot.send_message(gid, f"📢 *PENGUMUMAN*\n\n{text}", parse_mode="Markdown")
                g_sent += 1
            except Exception:
                g_fail += 1
        await _reply(
            f"✅ Broadcast selesai!\n"
            f"👤 User: {u_sent} terkirim / {u_fail} gagal\n"
            f"💬 Grup: {g_sent} terkirim / {g_fail} gagal"
        )

    # ── Announce ke satu grup ────────────────────────────────────────────────
    elif action == "announce_onegroup":
        parts = text.split(maxsplit=1)
        if len(parts) < 2:
            await _reply("❌ Format: `<chat_id> <pesan>`")
            return True
        try:
            target_chat = int(parts[0])
            msg_text = parts[1]
        except ValueError:
            await _reply("❌ Format tidak valid.")
            return True
        try:
            await context.bot.send_message(
                target_chat,
                f"📣 *PENGUMUMAN*\n\n{msg_text}",
                parse_mode="Markdown"
            )
            await _reply(f"✅ Pesan dikirim ke chat `{target_chat}`")
        except Exception as e:
            await _reply(f"❌ Gagal kirim: {e}")

    # ── Give pokemon ────────────────────────────────────────────────────────
    elif action == "give_pokemon":
        parts = text.split()
        if len(parts) < 2:
            await _reply("❌ Format: `<user_id> <pokemon_name_or_id> [shiny]`")
            return True
        try:
            target_id = int(parts[0])
        except ValueError:
            await _reply("❌ user_id tidak valid.")
            return True
        pkmn_arg = parts[1].lower()
        force_shiny = len(parts) > 2 and parts[2].lower() == "shiny"
        await _reply(f"🔄 Mengambil data Pokemon *{pkmn_arg}* dari PokeAPI...")
        from services.pokemon_service import fetch_pokemon, generate_ivs, random_nature, calculate_stat
        try:
            pkmn_id = int(pkmn_arg)
            pkmn_data = fetch_pokemon(pkmn_id)
        except ValueError:
            pkmn_data = None
            slug = pkmn_arg.replace(" ", "-")
            for pid in range(1, 899):
                d = fetch_pokemon(pid)
                if d and d["name"].lower() == slug:
                    pkmn_data = d
                    break
        if not pkmn_data:
            await _reply(f"❌ Pokemon *{pkmn_arg}* tidak ditemukan.")
            return True
        import random
        from services.pokemon_service import _get_rarity_for_id
        from database.engine import get_session
        from database.models import User, Pokemon
        ivs = generate_ivs()
        nature = random_nature()
        level = 50
        max_hp = calculate_stat(pkmn_data["hp"], ivs["iv_hp"], level, is_hp=True)
        rarity = _get_rarity_for_id(pkmn_data["pokemon_id"])
        is_shiny = force_shiny or random.random() < 0.002
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            name = u.first_name or u.username or str(target_id)
            pkmn = Pokemon(
                owner_id=target_id,
                pokemon_id=pkmn_data["pokemon_id"],
                name=pkmn_data["name"],
                rarity=rarity,
                level=level,
                iv_hp=ivs["iv_hp"], iv_atk=ivs["iv_atk"], iv_def=ivs["iv_def"],
                iv_spatk=ivs["iv_spatk"], iv_spdef=ivs["iv_spdef"], iv_spd=ivs["iv_spd"],
                base_hp=pkmn_data["hp"], base_atk=pkmn_data["attack"], base_def=pkmn_data["defense"],
                base_spatk=pkmn_data.get("sp_atk", 50), base_spdef=pkmn_data.get("sp_def", 50),
                base_spd=pkmn_data.get("speed", 50),
                current_hp=max_hp, max_hp=max_hp,
                nature=nature,
                gender="male" if random.random() > 0.5 else "female",
                is_shiny=is_shiny,
                ability=pkmn_data.get("ability", ""),
                types=",".join(pkmn_data.get("types", ["normal"])),
                moves=__import__("json").dumps(pkmn_data.get("moves", [])),
                sprite_url=pkmn_data.get("sprite") or "",
            )
            session.add(pkmn)
        re = RARITY_EMOJI.get(rarity, "⬜")
        shiny_t = " ✨ SHINY" if is_shiny else ""
        await _reply(
            f"✅ *Pokemon diberikan!*\n\n"
            f"{re} *{pkmn_data['name']}*{shiny_t}\n"
            f"👤 Kepada: *{name}*\n"
            f"📊 Level: {level} | IV: {sum(ivs.values())}/186"
        )

    # ── Take pokemon ────────────────────────────────────────────────────────
    elif action == "take_pokemon":
        parts = text.split()
        if len(parts) < 2:
            await _reply("❌ Format: `<user_id> <no_pokemon>`")
            return True
        try:
            target_id = int(parts[0])
            idx = int(parts[1]) - 1
        except ValueError:
            await _reply("❌ Format tidak valid.")
            return True
        from database.engine import get_session
        from database.models import Pokemon
        with get_session() as session:
            pokemon_list = (
                session.query(Pokemon)
                .filter_by(owner_id=target_id)
                .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
                .all()
            )
            if idx < 0 or idx >= len(pokemon_list):
                await _reply(f"❌ Pokemon nomor {idx+1} tidak ada.")
                return True
            p = pokemon_list[idx]
            name = p.name
            session.delete(p)
        await _reply(f"✅ *{name}* diambil dari user `{target_id}`.")

    # ── Edit pokemon ────────────────────────────────────────────────────────
    elif action == "edit_pokemon":
        parts = text.split()
        if len(parts) < 4:
            await _reply("❌ Format: `<user_id> <no> <stat> <value>`\nStats: level hp attack defense spatk spdef speed iv_all shiny alpha rarity")
            return True
        try:
            target_id = int(parts[0])
            idx = int(parts[1]) - 1
            stat = parts[2].lower()
            value = parts[3]
        except (ValueError, IndexError):
            await _reply("❌ Format tidak valid.")
            return True
        from database.engine import get_session
        from database.models import Pokemon
        from services.pokemon_service import calculate_stat
        with get_session() as session:
            pokemon_list = (
                session.query(Pokemon)
                .filter_by(owner_id=target_id)
                .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
                .all()
            )
            if idx < 0 or idx >= len(pokemon_list):
                await _reply(f"❌ Pokemon nomor {idx+1} tidak ada.")
                return True
            p = pokemon_list[idx]
            pkmn_name = p.name
            try:
                val = int(value)
            except ValueError:
                val = 0
            stat_map = {
                "level": "level", "hp": "base_hp", "attack": "base_atk",
                "defense": "base_def", "spatk": "base_spatk", "spdef": "base_spdef",
                "speed": "base_spd",
            }
            if stat == "iv_all":
                iv_val = max(0, min(31, val))
                p.iv_hp = p.iv_atk = p.iv_def = p.iv_spatk = p.iv_spdef = p.iv_spd = iv_val
                p.max_hp = calculate_stat(p.base_hp, iv_val, p.level, is_hp=True)
                p.current_hp = p.max_hp
                msg_text = f"✅ Semua IV *{pkmn_name}* diset ke *{iv_val}*"
            elif stat == "shiny":
                p.is_shiny = value.lower() in ("true", "1", "yes", "on")
                msg_text = f"✅ *{pkmn_name}* shiny = *{p.is_shiny}*"
            elif stat == "alpha":
                p.is_alpha = value.lower() in ("true", "1", "yes", "on")
                msg_text = f"✅ *{pkmn_name}* alpha = *{p.is_alpha}*"
            elif stat == "rarity":
                valid = ("common","uncommon","rare","epic","legendary","mythical","ultra_beast")
                if value.lower() not in valid:
                    await _reply(f"❌ Rarity tidak valid.")
                    return True
                p.rarity = value.lower()
                msg_text = f"✅ Rarity *{pkmn_name}* → *{p.rarity}*"
            elif stat in stat_map:
                setattr(p, stat_map[stat], max(1, val))
                if stat == "hp":
                    p.max_hp = calculate_stat(val, p.iv_hp, p.level, is_hp=True)
                    p.current_hp = p.max_hp
                if stat == "level":
                    p.level = max(1, min(100, val))
                msg_text = f"✅ *{pkmn_name}* {stat} = *{val}*"
            else:
                await _reply(f"❌ Stat *{stat}* tidak dikenal.")
                return True
        await _reply(msg_text)

    # ── Reset pokemon ────────────────────────────────────────────────────────
    elif action == "reset_pokemon":
        try:
            target_id = int(text.strip())
        except ValueError:
            await _reply("❌ Masukkan user_id yang valid.")
            return True
        from database.engine import get_session
        from database.models import User, Pokemon
        with get_session() as session:
            count = session.query(Pokemon).filter_by(owner_id=target_id).count()
            session.query(Pokemon).filter_by(owner_id=target_id).delete()
            u = session.get(User, target_id)
            if u:
                u.total_catches = 0
        await _reply(f"✅ *{count}* Pokemon user `{target_id}` dihapus semua.")

    # ── Give random pokemon ─────────────────────────────────────────────────
    elif action == "give_random_pokemon":
        parts = text.split()
        try:
            target_id = int(parts[0])
        except (ValueError, IndexError):
            await _reply("❌ Format: `<user_id> [rarity]`")
            return True
        rarity_arg = parts[1].lower() if len(parts) > 1 else None
        from services.pokemon_service import spawn_pokemon, generate_ivs, random_nature, calculate_stat
        import random
        pkmn_data = spawn_pokemon(rarity_arg)
        if not pkmn_data:
            await _reply("❌ Gagal mendapatkan Pokemon. Coba lagi.")
            return True
        ivs = generate_ivs()
        nature = random_nature()
        level = 30
        max_hp = calculate_stat(pkmn_data["hp"], ivs["iv_hp"], level, is_hp=True)
        from database.engine import get_session
        from database.models import User, Pokemon
        with get_session() as session:
            u = session.get(User, target_id)
            if not u:
                await _reply(f"❌ User `{target_id}` tidak ditemukan.")
                return True
            name = u.first_name or u.username or str(target_id)
            pkmn = Pokemon(
                owner_id=target_id,
                pokemon_id=pkmn_data["pokemon_id"],
                name=pkmn_data["name"],
                rarity=pkmn_data["rarity"],
                level=level,
                iv_hp=ivs["iv_hp"], iv_atk=ivs["iv_atk"], iv_def=ivs["iv_def"],
                iv_spatk=ivs["iv_spatk"], iv_spdef=ivs["iv_spdef"], iv_spd=ivs["iv_spd"],
                base_hp=pkmn_data["hp"], base_atk=pkmn_data["attack"], base_def=pkmn_data["defense"],
                base_spatk=pkmn_data.get("sp_atk", 50), base_spdef=pkmn_data.get("sp_def", 50),
                base_spd=pkmn_data.get("speed", 50),
                current_hp=max_hp, max_hp=max_hp,
                nature=nature,
                gender="male" if random.random() > 0.5 else "female",
                is_shiny=pkmn_data.get("is_shiny", False),
                ability=pkmn_data.get("ability", ""),
                types=",".join(pkmn_data.get("types", ["normal"])),
                moves=__import__("json").dumps(pkmn_data.get("moves", [])),
                sprite_url=pkmn_data.get("display_sprite") or pkmn_data.get("sprite") or "",
            )
            session.add(pkmn)
        re = RARITY_EMOJI.get(pkmn_data["rarity"], "⬜")
        await _reply(
            f"✅ *Random Pokemon diberikan!*\n\n"
            f"{re} *{pkmn_data['name']}* ({pkmn_data['rarity'].upper()})\n"
            f"👤 Kepada: *{name}* | Level: {level}"
        )

    return True


# ── Callback handler ──────────────────────────────────────────────────────────

async def owner_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    if not is_owner(user.id):
        await query.answer("⛔ Akses ditolak!", show_alert=True)
        return
    await query.answer()

    data = query.data

    async def edit(text: str, kb=None):
        try:
            await query.edit_message_text(text, parse_mode="Markdown", reply_markup=kb)
        except Exception:
            pass

    async def send(text: str, kb=None):
        await query.message.reply_text(text, parse_mode="Markdown", reply_markup=kb)

    async def wait(action: str, prompt: str, **extra):
        context.user_data["ow_waiting"] = {"action": action, **extra}
        await send(f"✏️ *Input diperlukan:*\n\n{prompt}\n\n_Ketik sekarang:_")

    # ── Home ────────────────────────────────────────────────────────────────
    if data in ("owp_home", "owp_refresh"):
        stats = _get_stats()
        await edit(_panel_text(stats), _kb_main(stats))

    # ── Stats ───────────────────────────────────────────────────────────────
    elif data == "owp_stats":
        from database.engine import get_session
        from database.models import User, Pokemon, RegisteredGroup, ActiveSpawn, Guild
        with get_session() as session:
            total_users  = session.query(User).count()
            banned       = session.query(User).filter_by(is_banned=True).count()
            admins       = session.query(User).filter_by(is_admin=True).count()
            total_pkmn   = session.query(Pokemon).count()
            shiny_pkmn   = session.query(Pokemon).filter_by(is_shiny=True).count()
            alpha_pkmn   = session.query(Pokemon).filter_by(is_alpha=True).count()
            total_groups = session.query(RegisteredGroup).count()
            active_spawn = session.query(ActiveSpawn).count()
            total_guilds = session.query(Guild).count()
            top_user     = session.query(User).order_by(User.level.desc()).first()
            top_name     = (top_user.first_name or top_user.username or "?") if top_user else "?"
            top_level    = top_user.level if top_user else 0
        ev = get_active_event()
        ev_line = f"*{ev.name}* — {ev.remaining_minutes}m sisa" if ev else "Tidak ada"
        text = (
            f"📊 *STATISTIK BOT*\n{'═'*28}\n\n"
            f"👥 *Users:*\n"
            f"  Total: *{total_users}* | Banned: *{banned}* | Admin: *{admins}*\n\n"
            f"🎒 *Pokemon:*\n"
            f"  Total: *{total_pkmn}* | ✨ Shiny: *{shiny_pkmn}* | 👑 Alpha: *{alpha_pkmn}*\n\n"
            f"🌐 *Infrastruktur:*\n"
            f"  Groups: *{total_groups}* | Guilds: *{total_guilds}*\n"
            f"  Active Spawns: *{active_spawn}*\n\n"
            f"🏆 *Top Trainer:* {top_name} (Lv.{top_level})\n\n"
            f"🎉 *Event Aktif:* {ev_line}\n"
            f"🔧 Maintenance: {'ON 🔴' if cfg.MAINTENANCE_MODE else 'OFF 🟢'}\n"
            f"✨ Shiny Rate: {cfg.SHINY_RATE:.3f} | 👑 Alpha: {cfg.ALPHA_RATE:.3f}"
        )
        await edit(text, InlineKeyboardMarkup([_kb_back()]))

    # ── Events ──────────────────────────────────────────────────────────────
    elif data == "owp_events":
        ev = get_active_event()
        ev_status = format_event_status()
        await edit(
            f"🎉 *EVENT MANAGEMENT*\n{'─'*28}\n\n{ev_status}\n\n_Pilih event untuk dimulai:_",
            _kb_events()
        )

    elif data.startswith("owp_ev_pick_"):
        event_type = data.replace("owp_ev_pick_", "")
        catalog = EVENT_CATALOG.get(event_type)
        if not catalog:
            await query.answer("Event tidak ditemukan!", show_alert=True)
            return
        ev = get_active_event()
        if ev:
            await query.answer(f"⚠️ Event '{ev.name}' sedang aktif! Stop dulu.", show_alert=True)
            return
        await wait(
            "start_event",
            f"*{catalog['emoji']} {catalog['name']}*\n_{catalog['desc']}_\n\nMasukkan durasi dalam *menit* (1-1440):",
            event_type=event_type
        )

    elif data == "owp_ev_stop":
        ev = stop_event()
        if ev:
            await query.answer(f"⏹️ Event '{ev.name}' dihentikan!", show_alert=True)
            from database.engine import get_session
            from database.models import User, RegisteredGroup
            with get_session() as session:
                user_ids  = [u.id for u in session.query(User).filter_by(is_banned=False).all()]
                group_ids = [g.chat_id for g in session.query(RegisteredGroup).all()]
            stop_msg = (
                f"⏹️ *Event {ev.name} telah berakhir!*\n\n"
                f"Terima kasih sudah berpartisipasi! 🎉"
            )
            for uid in user_ids:
                try:
                    await context.bot.send_message(uid, stop_msg, parse_mode="Markdown")
                except Exception:
                    pass
            for gid in group_ids:
                try:
                    await context.bot.send_message(gid, stop_msg, parse_mode="Markdown")
                except Exception:
                    pass
        else:
            await query.answer("Tidak ada event aktif.", show_alert=True)
        stats = _get_stats()
        await edit(_panel_text(stats), _kb_main(stats))

    elif data == "owp_ev_history":
        history = get_event_history()
        if not history:
            text = "📜 *Riwayat Event*\n\nBelum ada riwayat event."
        else:
            lines = ["📜 *Riwayat Event (10 Terakhir)*\n" + "─"*28 + "\n"]
            for h in history:
                import datetime
                ended = datetime.datetime.fromtimestamp(h["ended_at"]).strftime("%d/%m %H:%M")
                lines.append(
                    f"• *{h['name']}* — {h['duration']}m\n"
                    f"  Oleh: {h['started_by']} | Berakhir: {ended}\n"
                )
            text = "".join(lines)
        await edit(text, InlineKeyboardMarkup([_kb_back("owp_events")]))

    # ── Shop price editor ───────────────────────────────────────────────────
    elif data == "owp_shop":
        lines = ["🛒 *EDITOR HARGA SHOP*\n" + "─"*28 + "\n\n"]
        for key, item in SHOP_ITEMS.items():
            lines.append(f"{item['emoji']} *{key.capitalize()}*: {item['price']:,} 💰\n")
        lines.append("\n_Pilih item untuk ubah harga:_")
        await edit("".join(lines), _kb_shop())

    elif data.startswith("owp_shop_edit_"):
        item = data.replace("owp_shop_edit_", "")
        item_data = SHOP_ITEMS.get(item, {})
        await wait(
            "set_shop_price",
            f"{item_data.get('emoji','')} *{item.capitalize()}*\n"
            f"Harga saat ini: *{item_data.get('price',0):,} 💰*\n\n"
            f"Masukkan harga baru (angka):",
            item=item
        )

    elif data == "owp_shop_reset":
        from systems.shop_config import reset_shop_prices
        reset_shop_prices()
        await query.answer("✅ Harga direset ke default!", show_alert=True)
        lines = ["🛒 *EDITOR HARGA SHOP*\n" + "─"*28 + "\n\n"]
        for key, item in SHOP_ITEMS.items():
            lines.append(f"{item['emoji']} *{key.capitalize()}*: {item['price']:,} 💰\n")
        lines.append("\n_Pilih item untuk ubah harga:_")
        await edit("".join(lines), _kb_shop())

    # ── Spawn ───────────────────────────────────────────────────────────────
    elif data == "owp_spawn":
        await edit(
            f"🌿 *SPAWN CONTROL*\n{'─'*28}\n\n"
            f"Pilih aksi spawn:",
            _kb_spawn()
        )

    elif data == "owp_spawn_here":
        chat_id = query.message.chat.id
        from scheduler.tasks import do_spawn_in_chat
        await do_spawn_in_chat(context.bot, chat_id)
        await query.answer("✅ Spawn triggered di chat ini!", show_alert=True)

    elif data == "owp_spawn_all":
        from systems.spawn_system import get_all_active_groups
        from scheduler.tasks import do_spawn_in_chat
        groups = get_all_active_groups()
        for gid in groups:
            try:
                await do_spawn_in_chat(context.bot, gid)
            except Exception:
                pass
        await query.answer(f"✅ Spawn triggered di {len(groups)} group!", show_alert=True)

    elif data.startswith("owp_spawn_rarity_"):
        rarity = data.replace("owp_spawn_rarity_", "")
        chat_id = query.message.chat.id
        from scheduler.tasks import do_spawn_in_chat
        await do_spawn_in_chat(context.bot, chat_id, rarity)
        await query.answer(f"✅ Spawn {rarity} triggered!", show_alert=True)

    elif data == "owp_spawn_clear":
        from database.engine import get_session
        from database.models import ActiveSpawn
        with get_session() as session:
            count = session.query(ActiveSpawn).count()
            session.query(ActiveSpawn).delete()
        await query.answer(f"🧹 {count} spawn dibersihkan!", show_alert=True)

    elif data == "owp_spawn_setrate":
        await wait(
            "set_spawninterval",
            f"Interval spawn saat ini: *{cfg.SPAWN_INTERVAL_MINUTES} menit*\n\nMasukkan interval baru (1-120 menit):"
        )

    # ── Economy ─────────────────────────────────────────────────────────────
    elif data == "owp_economy":
        await edit(f"💰 *ECONOMY MANAGEMENT*\n{'─'*28}\n\nPilih aksi:", _kb_economy())

    elif data == "owp_eco_givecoins":
        await wait("give_coins", "Masukkan: `<user_id> <jumlah_koin>`\nContoh: `123456 5000`")
    elif data == "owp_eco_givegems":
        await wait("give_gems", "Masukkan: `<user_id> <jumlah_gems>`\nContoh: `123456 50`")
    elif data == "owp_eco_giveexp":
        await wait("give_exp", "Masukkan: `<user_id> <jumlah_exp>`\nContoh: `123456 10000`")
    elif data == "owp_eco_setcoins":
        await wait("set_coins", "Masukkan: `<user_id> <jumlah_koin>`\nContoh: `123456 99999`")
    elif data == "owp_eco_giveallcoins":
        await wait("give_all_coins", "Masukkan jumlah koin untuk *semua user*:\nContoh: `500`")
    elif data == "owp_eco_giveallgems":
        await wait("give_all_gems", "Masukkan jumlah gems untuk *semua user*:\nContoh: `10`")
    elif data == "owp_eco_giveitem":
        items_list = ", ".join(f"`{k}`" for k in SHOP_ITEMS)
        await wait("give_item", f"Masukkan: `<user_id> <item> <qty>`\nContoh: `123456 masterball 1`\nItems: {items_list}")

    # ── Pokemon ─────────────────────────────────────────────────────────────
    elif data == "owp_pokemon":
        await edit(f"🎒 *POKEMON MANAGEMENT*\n{'─'*28}\n\nPilih aksi:", _kb_pokemon())

    elif data == "owp_pkmn_give":
        await wait("give_pokemon", "Masukkan: `<user_id> <nama_pokemon> [shiny]`\nContoh: `123456 charizard shiny`")
    elif data == "owp_pkmn_random":
        await wait("give_random_pokemon", "Masukkan: `<user_id> [rarity]`\nContoh: `123456 legendary`")
    elif data == "owp_pkmn_take":
        await wait("take_pokemon", "Masukkan: `<user_id> <no_pokemon>`\nContoh: `123456 1`")
    elif data == "owp_pkmn_edit":
        await wait("edit_pokemon", "Masukkan: `<user_id> <no> <stat> <value>`\nStats: level hp attack defense spatk spdef speed iv_all shiny alpha rarity\nContoh: `123456 1 level 50`")
    elif data == "owp_pkmn_reset":
        await wait("reset_pokemon", "Masukkan user_id untuk reset SEMUA pokemon-nya:\nContoh: `123456`")

    # ── User Management ─────────────────────────────────────────────────────
    elif data == "owp_users":
        await edit(f"👥 *USER MANAGEMENT*\n{'─'*28}\n\nPilih aksi:", _kb_users())

    elif data == "owp_usr_info":
        await wait("user_info", "Masukkan user_id untuk cek info:\nContoh: `123456`")
    elif data == "owp_usr_ban":
        await wait("ban_user", "Masukkan: `<user_id> [alasan]`\nContoh: `123456 Spam`")
    elif data == "owp_usr_unban":
        await wait("unban_user", "Masukkan user_id untuk di-unban:\nContoh: `123456`")
    elif data == "owp_usr_setlevel":
        await wait("set_level", "Masukkan: `<user_id> <level>`\nContoh: `123456 50`")
    elif data == "owp_usr_setadmin":
        await wait("set_admin", "Masukkan user_id untuk dijadikan Admin:\nContoh: `123456`")
    elif data == "owp_usr_removeadmin":
        await wait("remove_admin", "Masukkan user_id untuk dihapus dari Admin:\nContoh: `123456`")
    elif data == "owp_usr_reset":
        await wait(
            "reset_user",
            "Reset semua stats, Pokemon, item user — akun tetap ada.\n\n"
            "Masukkan user_id:\nContoh: `123456`"
        )
    elif data == "owp_usr_delete":
        await wait(
            "delete_user",
            "HAPUS PERMANEN dari database:\n"
            "- Semua Pokemon\n"
            "- Achievements, inventory, battle records\n"
            "- Guild membership\n\n"
            "TIDAK BISA DIBATALKAN!\n\n"
            "Masukkan user_id:\nContoh: `123456`"
        )

    # ── System ──────────────────────────────────────────────────────────────
    elif data == "owp_system":
        await edit(_system_text(), _kb_system())

    elif data == "owp_sys_maintenance":
        cfg.MAINTENANCE_MODE = not cfg.MAINTENANCE_MODE
        status = "🔴 AKTIF" if cfg.MAINTENANCE_MODE else "🟢 MATI"
        await query.answer(f"Maintenance {status}", show_alert=True)
        await edit(_system_text(), _kb_system())

    elif data == "owp_sys_shinyrate":
        await wait("set_shinyrate", f"Shiny Rate saat ini: *{cfg.SHINY_RATE:.4f}* ({cfg.SHINY_RATE*100:.2f}%)\n\nMasukkan rate baru (contoh: `0.002` = 0.2%):")
    elif data == "owp_sys_alpharate":
        await wait("set_alpharate", f"Alpha Rate saat ini: *{cfg.ALPHA_RATE:.4f}* ({cfg.ALPHA_RATE*100:.2f}%)\n\nMasukkan rate baru (contoh: `0.005`):")
    elif data == "owp_sys_spawninterval":
        await wait("set_spawninterval", f"Spawn Interval saat ini: *{cfg.SPAWN_INTERVAL_MINUTES} menit*\n\nMasukkan interval baru (1-120 menit):")

    elif data == "owp_sys_battledifficulty":
        from database.engine import get_setting
        cur = get_setting("battle_difficulty", "normal")
        await wait(
            "set_battledifficulty",
            f"⚔️ *Battle Difficulty*\n\nSaat ini: *{cur.upper()}*\n\n"
            f"Pilihan: `easy` | `normal` | `hard` | `brutal`\n\n"
            f"Masukkan difficulty baru:"
        )

    elif data == "owp_sys_healcost":
        from database.engine import get_setting
        cur = get_setting("heal_cost", "50")
        await wait(
            "set_healcost",
            f"💊 *Heal Cost*\n\nBiaya /heal saat ini: *{int(cur):,} 💰*\n\n"
            f"Masukkan biaya baru (angka):"
        )

    elif data == "owp_sys_guildcost":
        from database.engine import get_setting
        cur = get_setting("guild_create_cost", "2000")
        await wait(
            "set_guildcost",
            f"🏰 *Guild Creation Cost*\n\nBiaya buat guild saat ini: *{int(cur):,} 💰*\n\n"
            f"Masukkan biaya baru (angka):"
        )

    elif data == "owp_sys_globalstats":
        from database.engine import get_session
        from database.models import User, Pokemon, RegisteredGroup, ActiveSpawn
        with get_session() as session:
            total_users  = session.query(User).count()
            total_pkmn   = session.query(Pokemon).count()
            total_groups = session.query(RegisteredGroup).count()
            shiny_count  = session.query(Pokemon).filter_by(is_shiny=True).count()
            alpha_count  = session.query(Pokemon).filter_by(is_alpha=True).count()
            total_catches = session.query(User).with_entities(
                __import__("sqlalchemy").func.sum(User.total_catches)
            ).scalar() or 0
            total_battles = session.query(User).with_entities(
                __import__("sqlalchemy").func.sum(User.total_battles)
            ).scalar() or 0
        await edit(
            f"📊 *GLOBAL STATS*\n{'─'*28}\n\n"
            f"👥 Total Users: *{total_users}*\n"
            f"🎒 Total Pokemon: *{total_pkmn}*\n"
            f"✨ Total Shiny: *{shiny_count}*\n"
            f"👑 Total Alpha: *{alpha_count}*\n"
            f"💬 Registered Groups: *{total_groups}*\n"
            f"🎯 Total Catches (all): *{total_catches:,}*\n"
            f"⚔️ Total Battles (all): *{total_battles:,}*",
            InlineKeyboardMarkup([_kb_back("owp_system")])
        )

    # ── Broadcast ───────────────────────────────────────────────────────────
    elif data == "owp_broadcast":
        await edit(f"📢 *BROADCAST*\n{'─'*28}\n\nPilih jenis broadcast:", _kb_broadcast())

    elif data == "owp_bc_all":
        await wait("broadcast", "Masukkan pesan broadcast untuk *semua user* (personal chat):\n_(Markdown didukung)_")
    elif data == "owp_bc_groups":
        await wait("broadcast_groups", "Masukkan pesan broadcast untuk *semua grup* yang terdaftar:\n_(Markdown didukung)_")
    elif data == "owp_bc_both":
        await wait("broadcast_both", "Masukkan pesan broadcast untuk *semua user + semua grup*:\n_(Markdown didukung)_")
    elif data == "owp_bc_onegroup":
        await wait("announce_onegroup", "Masukkan: `<chat_id> <pesan>`\nContoh: `-100123456789 Halo semua!`")

    # ── Logs ────────────────────────────────────────────────────────────────
    elif data == "owp_logs":
        try:
            with open("logs/bot.log", "r", encoding="utf-8") as f:
                lines = f.readlines()
            last_lines = "".join(lines[-30:])
            # Trim to fit Telegram limit
            if len(last_lines) > 3500:
                last_lines = last_lines[-3500:]
            text = f"📋 *LOG TERAKHIR (30 baris):*\n\n```\n{last_lines}\n```"
        except Exception as e:
            text = f"❌ Gagal baca log: {e}"
        await edit(text, InlineKeyboardMarkup([_kb_back()]))

    else:
        await query.answer("Aksi tidak dikenal.", show_alert=True)

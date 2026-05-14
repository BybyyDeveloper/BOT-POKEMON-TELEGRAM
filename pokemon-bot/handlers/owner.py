from __future__ import annotations
import json
import logging
import time
import random
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from config import OWNER_IDS, RARITY_EMOJI, SHOP_ITEMS
from database.engine import get_session, get_or_create_user
from database.models import User, Pokemon, RegisteredGroup, ActiveSpawn, Guild
from services.pokemon_service import fetch_pokemon, spawn_pokemon, generate_ivs, random_nature, calculate_stat
from systems.event_system import (
    start_event, stop_event, get_active_event, format_event_status,
    get_event_history, EVENT_CATALOG,
)
from systems.level_system import add_exp_and_coins
from systems.economy_system import add_item
import config as cfg

logger = logging.getLogger(__name__)


# ─── Auth ─────────────────────────────────────────────────────────────────────

def is_owner(user_id: int) -> bool:
    return user_id in OWNER_IDS


def owner_only(func):
    from functools import wraps
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        user = update.effective_user
        if not user or not is_owner(user.id):
            await update.message.reply_text(
                "👑 *AKSES DITOLAK*\n\nPerintah ini hanya untuk Owner bot.",
                parse_mode="Markdown"
            )
            return
        return await func(update, context, *args, **kwargs)
    return wrapper


# ─── Main Panel ───────────────────────────────────────────────────────────────

@owner_only
async def owner_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ev = get_active_event()
    ev_text = f"🎉 *{ev.name}* ({ev.remaining_minutes}m)" if ev else "Tidak ada"

    with get_session() as session:
        total_users = session.query(User).count()
        total_pokemon = session.query(Pokemon).count()
        total_groups = session.query(RegisteredGroup).count()
        banned = session.query(User).filter_by(is_banned=True).count()
        active_spawns = session.query(ActiveSpawn).count()

    text = (
        f"👑 *OWNER PANEL*\n"
        f"{'═' * 30}\n\n"
        f"📊 *Statistik Bot:*\n"
        f"  👥 Users: *{total_users}* (banned: {banned})\n"
        f"  🎒 Pokemon: *{total_pokemon}*\n"
        f"  💬 Groups: *{total_groups}*\n"
        f"  🌿 Active spawns: *{active_spawns}*\n\n"
        f"🎉 *Event:* {ev_text}\n"
        f"🔧 *Maintenance:* {'ON 🔴' if cfg.MAINTENANCE_MODE else 'OFF 🟢'}\n\n"
        f"{'─' * 30}\n"
        f"📋 *Perintah Owner:*\n\n"
        f"*🎒 Pokemon Management:*\n"
        f"  `/givepokemon` <id> <nama/id> [shiny]\n"
        f"  `/giverandompokemon` <id> [rarity]\n"
        f"  `/takepokemon` <user_id> <no_pokemon>\n"
        f"  `/editpokemon` <user_id> <no> <stat> <val>\n"
        f"  `/resetpokemon` <user_id>\n\n"
        f"*💰 Economy:*\n"
        f"  `/owgive` <user_id> coins|gems|exp <amount>\n"
        f"  `/owgiveitem` <user_id> <item> <qty>\n"
        f"  `/owgiveall` coins|gems <amount>\n"
        f"  `/owsetcoin` <user_id> <amount>\n\n"
        f"*🌿 Spawn:*\n"
        f"  `/owspawn` [chat_id] [rarity] [pokemon]\n"
        f"  `/owspawnall` [rarity]\n"
        f"  `/owclearspawn` [chat_id]\n"
        f"  `/setspawnrate` <menit>\n\n"
        f"*🎉 Event:*\n"
        f"  `/owevent` <type> <durasi_menit> [pesan]\n"
        f"  `/owstop` — Stop event aktif\n"
        f"  `/eventlist` — Semua jenis event\n"
        f"  `/eventstatus` — Status event aktif\n\n"
        f"*👤 User Management:*\n"
        f"  `/owban` <user_id> [alasan]\n"
        f"  `/owunban` <user_id>\n"
        f"  `/owwipe` <user_id>\n"
        f"  `/setlevel` <user_id> <level>\n"
        f"  `/setadmin` <user_id>\n"
        f"  `/removeadmin` <user_id>\n\n"
        f"*📢 Broadcast:*\n"
        f"  `/owbroadcast` <pesan>\n"
        f"  `/owannounce` <chat_id> <pesan>\n\n"
        f"*⚙️ System:*\n"
        f"  `/maintenance` on|off\n"
        f"  `/setshinyrate` <rate: 0.001-0.5>\n"
        f"  `/setalpha` <rate>\n"
        f"  `/owstats` — Statistik lengkap\n"
        f"  `/owlogs` — Log terakhir\n"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ─── Pokemon Management ───────────────────────────────────────────────────────

@owner_only
async def give_pokemon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /givepokemon <user_id> <pokemon_name_or_id> [shiny]"""
    if len(context.args) < 2:
        await update.message.reply_text(
            "❌ Penggunaan:\n`/givepokemon <user_id> <nama/id_pokemon> [shiny]`\n"
            "Contoh: `/givepokemon 123456 pikachu shiny`",
            parse_mode="Markdown"
        )
        return

    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return

    pkmn_arg = context.args[1].lower()
    force_shiny = len(context.args) > 2 and context.args[2].lower() == "shiny"

    msg = await update.message.reply_text("🔄 Mengambil data Pokemon dari PokeAPI...")

    try:
        pkmn_id = int(pkmn_arg)
    except ValueError:
        pkmn_id = None
        pkmn_arg_slug = pkmn_arg.replace(" ", "-")

    pkmn_data = None
    if pkmn_id:
        pkmn_data = fetch_pokemon(pkmn_id)
    else:
        for pid in range(1, 899):
            d = fetch_pokemon(pid)
            if d and d["name"].lower() == pkmn_arg_slug:
                pkmn_data = d
                break

    if not pkmn_data:
        await msg.edit_text(f"❌ Pokemon *{pkmn_arg}* tidak ditemukan.", parse_mode="Markdown")
        return

    from services.pokemon_service import get_type_effectiveness
    ivs = generate_ivs()
    nature = random_nature()
    level = 50

    max_hp = calculate_stat(pkmn_data["hp"], ivs["iv_hp"], level, is_hp=True)
    atk = calculate_stat(pkmn_data["attack"], ivs["iv_atk"], level)
    def_ = calculate_stat(pkmn_data["defense"], ivs["iv_def"], level)

    from services.pokemon_service import _get_rarity_for_id
    rarity = _get_rarity_for_id(pkmn_data["pokemon_id"])
    is_shiny = force_shiny or random.random() < 0.002

    with get_session() as session:
        target_user = session.get(User, target_id)
        if not target_user:
            await msg.edit_text(f"❌ User *{target_id}* tidak ditemukan di database.", parse_mode="Markdown")
            return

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
            is_shiny=is_shiny, is_alpha=False,
            ability=pkmn_data.get("ability", ""),
            types=",".join(pkmn_data.get("types", ["normal"])),
            moves=json.dumps(pkmn_data.get("moves", [])),
            sprite_url=pkmn_data.get("sprite") or "",
        )
        session.add(pkmn)
        target_name = target_user.first_name or target_user.username or str(target_id)

    rarity_e = RARITY_EMOJI.get(rarity, "⬜")
    shiny_text = " ✨ SHINY" if is_shiny else ""
    iv_total = sum(ivs.values())
    await msg.edit_text(
        f"✅ *Pokemon diberikan!*\n\n"
        f"{rarity_e} *{pkmn_data['name']}*{shiny_text}\n"
        f"👤 Kepada: *{target_name}* (`{target_id}`)\n"
        f"📊 Level: *{level}* | IV: *{iv_total}/186*\n"
        f"🌿 Nature: *{nature.capitalize()}*",
        parse_mode="Markdown"
    )
    logger.info(f"Owner {update.effective_user.id} gave {pkmn_data['name']} to {target_id}")


@owner_only
async def give_random_pokemon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /giverandompokemon <user_id> [rarity]"""
    if not context.args:
        await update.message.reply_text("❌ `/giverandompokemon <user_id> [rarity]`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return
    rarity = context.args[1].lower() if len(context.args) > 1 else None

    msg = await update.message.reply_text("🎲 Mengacak Pokemon...")
    pkmn_data = spawn_pokemon(rarity)
    if not pkmn_data:
        await msg.edit_text("❌ Gagal mendapatkan Pokemon. Coba lagi.")
        return

    ivs = generate_ivs()
    nature = random_nature()
    level = 30
    max_hp = calculate_stat(pkmn_data["hp"], ivs["iv_hp"], level, is_hp=True)

    with get_session() as session:
        target_user = session.get(User, target_id)
        if not target_user:
            await msg.edit_text(f"❌ User *{target_id}* tidak ditemukan.", parse_mode="Markdown")
            return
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
            moves=json.dumps(pkmn_data.get("moves", [])),
            sprite_url=pkmn_data.get("display_sprite") or pkmn_data.get("sprite") or "",
        )
        session.add(pkmn)
        target_name = target_user.first_name or target_user.username or str(target_id)

    re = RARITY_EMOJI.get(pkmn_data["rarity"], "⬜")
    await msg.edit_text(
        f"✅ *Random Pokemon diberikan!*\n\n"
        f"{re} *{pkmn_data['name']}* ({pkmn_data['rarity'].upper()})\n"
        f"👤 Kepada: *{target_name}* (`{target_id}`)\n"
        f"📊 Level: {level}",
        parse_mode="Markdown"
    )


@owner_only
async def take_pokemon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /takepokemon <user_id> <no_pokemon>"""
    if len(context.args) < 2:
        await update.message.reply_text("❌ `/takepokemon <user_id> <no_pokemon>`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
        idx = int(context.args[1]) - 1
    except ValueError:
        await update.message.reply_text("❌ Parameter tidak valid.")
        return

    with get_session() as session:
        pokemon_list = (
            session.query(Pokemon)
            .filter_by(owner_id=target_id)
            .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
            .all()
        )
        if idx < 0 or idx >= len(pokemon_list):
            await update.message.reply_text(f"❌ Pokemon nomor {idx+1} tidak ada.")
            return
        p = pokemon_list[idx]
        name = p.name
        session.delete(p)

    await update.message.reply_text(
        f"✅ *{name}* diambil dari user *{target_id}*.",
        parse_mode="Markdown"
    )


@owner_only
async def edit_pokemon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /editpokemon <user_id> <no> <stat> <value>
    Stats: level, hp, attack, defense, spatk, spdef, speed, iv_all"""
    if len(context.args) < 4:
        await update.message.reply_text(
            "❌ `/editpokemon <user_id> <no> <stat> <value>`\n"
            "Stats: `level hp attack defense spatk spdef speed iv_all shiny alpha`",
            parse_mode="Markdown"
        )
        return
    try:
        target_id = int(context.args[0])
        idx = int(context.args[1]) - 1
        stat = context.args[2].lower()
        value = context.args[3]
    except (ValueError, IndexError):
        await update.message.reply_text("❌ Parameter tidak valid.")
        return

    with get_session() as session:
        pokemon_list = (
            session.query(Pokemon)
            .filter_by(owner_id=target_id)
            .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
            .all()
        )
        if idx < 0 or idx >= len(pokemon_list):
            await update.message.reply_text(f"❌ Pokemon nomor {idx+1} tidak ada.")
            return
        p = pokemon_list[idx]
        name = p.name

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
            # recalc max_hp
            p.max_hp = calculate_stat(p.base_hp, iv_val, p.level, is_hp=True)
            p.current_hp = p.max_hp
            msg_text = f"✅ Semua IV *{name}* diset ke *{iv_val}*"
        elif stat == "shiny":
            p.is_shiny = value.lower() in ("true", "1", "yes", "on")
            msg_text = f"✅ *{name}* shiny = *{p.is_shiny}*"
        elif stat == "alpha":
            p.is_alpha = value.lower() in ("true", "1", "yes", "on")
            msg_text = f"✅ *{name}* alpha = *{p.is_alpha}*"
        elif stat == "rarity":
            valid_rarities = ("common", "uncommon", "rare", "epic", "legendary", "mythical", "ultra_beast")
            if value.lower() not in valid_rarities:
                await update.message.reply_text(f"❌ Rarity tidak valid. Pilih: {', '.join(valid_rarities)}")
                return
            p.rarity = value.lower()
            msg_text = f"✅ Rarity *{name}* diubah ke *{p.rarity}*"
        elif stat in stat_map:
            setattr(p, stat_map[stat], max(1, val))
            if stat == "hp":
                p.max_hp = calculate_stat(val, p.iv_hp, p.level, is_hp=True)
                p.current_hp = p.max_hp
            if stat == "level":
                p.level = max(1, min(100, val))
            msg_text = f"✅ *{name}* {stat} = *{val}*"
        else:
            await update.message.reply_text(f"❌ Stat *{stat}* tidak dikenal.")
            return

    await update.message.reply_text(msg_text, parse_mode="Markdown")


@owner_only
async def reset_pokemon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /resetpokemon <user_id>"""
    if not context.args:
        await update.message.reply_text("❌ `/resetpokemon <user_id>`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return

    with get_session() as session:
        count = session.query(Pokemon).filter_by(owner_id=target_id).count()
        session.query(Pokemon).filter_by(owner_id=target_id).delete()
        user = session.get(User, target_id)
        if user:
            user.total_catches = 0

    await update.message.reply_text(
        f"✅ Koleksi Pokemon user *{target_id}* dihapus. (*{count}* Pokemon dihapus)",
        parse_mode="Markdown"
    )


# ─── Economy Management ───────────────────────────────────────────────────────

@owner_only
async def ow_give(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /owgive <user_id> coins|gems|exp <amount>"""
    if len(context.args) < 3:
        await update.message.reply_text(
            "❌ `/owgive <user_id> coins|gems|exp <amount>`",
            parse_mode="Markdown"
        )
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
            await update.message.reply_text(f"❌ User *{target_id}* tidak ditemukan.", parse_mode="Markdown")
            return
        name = user.first_name or user.username or str(target_id)
        if currency == "coins":
            user.coins += amount
            emoji = "💰"
        elif currency == "gems":
            user.gems += amount
            emoji = "💎"
        elif currency == "exp":
            leveled, new_lv = add_exp_and_coins(session, user, amount, 0)
            emoji = "⭐"
            extra = f" → Level {new_lv}" if leveled else ""
            await update.message.reply_text(
                f"✅ {emoji} +{amount:,} EXP diberikan ke *{name}*{extra}",
                parse_mode="Markdown"
            )
            return
        else:
            await update.message.reply_text("❌ Currency: `coins`, `gems`, atau `exp`", parse_mode="Markdown")
            return

    await update.message.reply_text(
        f"✅ {emoji} +{amount:,} {currency} diberikan ke *{name}* (`{target_id}`)",
        parse_mode="Markdown"
    )


@owner_only
async def ow_give_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /owgiveitem <user_id> <item> <qty>"""
    if len(context.args) < 3:
        await update.message.reply_text(
            "❌ `/owgiveitem <user_id> <item> <qty>`\n"
            "Items: " + ", ".join(f"`{k}`" for k in SHOP_ITEMS),
            parse_mode="Markdown"
        )
        return
    try:
        target_id = int(context.args[0])
        item_name = context.args[1].lower()
        qty = max(1, int(context.args[2]))
    except ValueError:
        await update.message.reply_text("❌ Parameter tidak valid.")
        return

    if item_name not in SHOP_ITEMS:
        await update.message.reply_text(f"❌ Item *{item_name}* tidak ditemukan.", parse_mode="Markdown")
        return

    with get_session() as session:
        user = session.get(User, target_id)
        if not user:
            await update.message.reply_text(f"❌ User *{target_id}* tidak ditemukan.", parse_mode="Markdown")
            return
        name = user.first_name or user.username or str(target_id)
        add_item(user, item_name, qty)

    item_info = SHOP_ITEMS[item_name]
    await update.message.reply_text(
        f"✅ {item_info['emoji']} *{qty}x {item_name.capitalize()}* diberikan ke *{name}*",
        parse_mode="Markdown"
    )


@owner_only
async def ow_give_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /owgiveall coins|gems <amount>"""
    if len(context.args) < 2:
        await update.message.reply_text("❌ `/owgiveall coins|gems <amount>`", parse_mode="Markdown")
        return
    try:
        currency = context.args[0].lower()
        amount = int(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ Parameter tidak valid.")
        return

    with get_session() as session:
        users = session.query(User).filter_by(is_banned=False).all()
        count = len(users)
        for u in users:
            if currency == "coins":
                u.coins += amount
            elif currency == "gems":
                u.gems += amount

    emoji = "💰" if currency == "coins" else "💎"
    await update.message.reply_text(
        f"✅ {emoji} +{amount:,} {currency} diberikan ke *{count}* user!",
        parse_mode="Markdown"
    )


@owner_only
async def ow_set_coin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /owsetcoin <user_id> <amount>"""
    if len(context.args) < 2:
        await update.message.reply_text("❌ `/owsetcoin <user_id> <amount>`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
        amount = max(0, int(context.args[1]))
    except ValueError:
        await update.message.reply_text("❌ Parameter tidak valid.")
        return

    with get_session() as session:
        user = session.get(User, target_id)
        if not user:
            await update.message.reply_text(f"❌ User *{target_id}* tidak ditemukan.", parse_mode="Markdown")
            return
        old = user.coins
        user.coins = amount
        name = user.first_name or user.username or str(target_id)

    await update.message.reply_text(
        f"✅ Koin *{name}* diset: *{old:,}* → *{amount:,}*",
        parse_mode="Markdown"
    )


# ─── Spawn Control ────────────────────────────────────────────────────────────

@owner_only
async def ow_spawn(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /owspawn [chat_id] [rarity] [pokemon_name]
    Contoh: /owspawn 123 legendary pikachu"""
    chat_id = update.effective_chat.id
    rarity = None
    pokemon_name = None

    args = list(context.args)
    if args:
        try:
            chat_id = int(args[0])
            args = args[1:]
        except ValueError:
            pass

    if args:
        r = args[0].lower()
        valid_rarities = ("common", "uncommon", "rare", "epic", "legendary", "mythical", "ultra_beast")
        if r in valid_rarities:
            rarity = r
            args = args[1:]

    if args:
        pokemon_name = args[0].lower()

    msg = await update.message.reply_text(f"🌿 Spawning Pokemon di chat `{chat_id}`...", parse_mode="Markdown")

    if pokemon_name:
        pkmn_data = None
        try:
            pid = int(pokemon_name)
            pkmn_data = fetch_pokemon(pid)
        except ValueError:
            slug = pokemon_name.replace(" ", "-")
            for pid in range(1, 899):
                d = fetch_pokemon(pid)
                if d and d["name"].lower() == slug:
                    pkmn_data = d
                    break

        if pkmn_data:
            from services.pokemon_service import _get_rarity_for_id, get_type_emoji
            pkmn_data["rarity"] = rarity or _get_rarity_for_id(pkmn_data["pokemon_id"])
            pkmn_data["is_shiny"] = False
            pkmn_data["is_alpha"] = False
            pkmn_data["display_sprite"] = pkmn_data.get("sprite")

            from scheduler.tasks import do_spawn_in_chat
            from systems.spawn_system import save_spawn, remove_spawn
            remove_spawn(chat_id)
            from services.image_service import make_silhouette
            from systems.spawn_system import format_spawn_message
            from systems.weather_system import format_weather_status

            caption = format_spawn_message(pkmn_data)
            sprite_url = pkmn_data.get("sprite")
            sent = None
            if sprite_url:
                sil = make_silhouette(sprite_url)
                if sil:
                    try:
                        sent = await context.bot.send_photo(chat_id=chat_id, photo=sil, caption=caption, parse_mode="Markdown")
                    except Exception:
                        pass
            if not sent:
                try:
                    sent = await context.bot.send_message(chat_id=chat_id, text=caption, parse_mode="Markdown")
                except Exception as e:
                    await msg.edit_text(f"❌ Gagal spawn: {e}")
                    return
            save_spawn(chat_id, pkmn_data, sent.message_id if sent else None)
            await msg.edit_text(f"✅ *{pkmn_data['name']}* di-spawn di chat `{chat_id}`!", parse_mode="Markdown")
            return

    from scheduler.tasks import do_spawn_in_chat
    try:
        await do_spawn_in_chat(context.bot, chat_id, rarity)
        await msg.edit_text(f"✅ Pokemon di-spawn di chat `{chat_id}`!" + (f" ({rarity})" if rarity else ""), parse_mode="Markdown")
    except Exception as e:
        await msg.edit_text(f"❌ Gagal spawn: {e}", parse_mode="Markdown")


@owner_only
async def ow_spawn_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /owspawnall [rarity]"""
    rarity = context.args[0].lower() if context.args else None
    from systems.spawn_system import get_all_active_groups
    from scheduler.tasks import do_spawn_in_chat

    group_ids = get_all_active_groups()
    if not group_ids:
        await update.message.reply_text("❌ Tidak ada group yang terdaftar.")
        return

    msg = await update.message.reply_text(f"🌿 Spawning di *{len(group_ids)}* group...", parse_mode="Markdown")
    success, failed = 0, 0
    for cid in group_ids:
        try:
            await do_spawn_in_chat(context.bot, cid, rarity)
            success += 1
        except Exception:
            failed += 1

    await msg.edit_text(
        f"✅ Spawn selesai!\n✅ Berhasil: *{success}* | ❌ Gagal: *{failed}*",
        parse_mode="Markdown"
    )


@owner_only
async def ow_clear_spawn(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /owclearspawn [chat_id]"""
    if context.args:
        try:
            chat_id = int(context.args[0])
        except ValueError:
            await update.message.reply_text("❌ Chat ID tidak valid.")
            return
        from systems.spawn_system import remove_spawn
        remove_spawn(chat_id)
        await update.message.reply_text(f"✅ Spawn di chat `{chat_id}` dihapus.", parse_mode="Markdown")
    else:
        with get_session() as session:
            count = session.query(ActiveSpawn).count()
            session.query(ActiveSpawn).delete()
        await update.message.reply_text(f"✅ Semua *{count}* active spawn dihapus.", parse_mode="Markdown")


@owner_only
async def set_spawn_rate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /setspawnrate <menit>"""
    if not context.args:
        await update.message.reply_text(
            f"❌ `/setspawnrate <menit>`\nSekarang: *{cfg.SPAWN_INTERVAL_MINUTES} menit*",
            parse_mode="Markdown"
        )
        return
    try:
        minutes = max(1, min(60, int(context.args[0])))
    except ValueError:
        await update.message.reply_text("❌ Menit tidak valid.")
        return
    old = cfg.SPAWN_INTERVAL_MINUTES
    cfg.SPAWN_INTERVAL_MINUTES = minutes

    from database.engine import set_setting
    set_setting("spawn_interval", str(minutes))

    jq = context.application.job_queue
    if jq:
        for job in jq.get_jobs_by_name("spawn_job"):
            job.schedule_removal()
        from main import spawn_job
        jq.run_repeating(spawn_job, interval=minutes * 60, first=10, name="spawn_job")

    await update.message.reply_text(
        f"✅ Spawn rate diubah: *{old} menit* → *{minutes} menit*\n"
        f"_Scheduler sudah diupdate, langsung berlaku!_",
        parse_mode="Markdown"
    )


@owner_only
async def set_battle_difficulty(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /setbattledifficulty easy|normal|hard|brutal"""
    valid = ("easy", "normal", "hard", "brutal")
    from database.engine import get_setting, set_setting
    if not context.args or context.args[0].lower() not in valid:
        current = get_setting("battle_difficulty", "hard")
        await update.message.reply_text(
            f"❌ `/setbattledifficulty <level>`\n"
            f"Pilihan: `easy` | `normal` | `hard` | `brutal`\n"
            f"Sekarang: *{current}*\n\n"
            f"📊 *Penjelasan:*\n"
            f"  `easy` — Lawan selalu lebih lemah\n"
            f"  `normal` — Seimbang, bisa lemah/kuat\n"
            f"  `hard` — 70% lawan lebih kuat _(default)_\n"
            f"  `brutal` — 90% lawan jauh lebih kuat",
            parse_mode="Markdown"
        )
        return
    level = context.args[0].lower()
    set_setting("battle_difficulty", level)
    emoji_map = {"easy": "😌", "normal": "⚖️", "hard": "💪", "brutal": "💀"}
    await update.message.reply_text(
        f"✅ Difficulty battle diubah ke *{level}* {emoji_map[level]}\n"
        f"_Berlaku untuk semua battle wild mulai sekarang._",
        parse_mode="Markdown"
    )


# ─── Event Management ─────────────────────────────────────────────────────────

@owner_only
async def ow_event(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /owevent <type> <durasi_menit> [pesan_custom]"""
    if len(context.args) < 2:
        await update.message.reply_text(
            "❌ `/owevent <type> <durasi_menit> [pesan]`\n\n"
            "Gunakan `/eventlist` untuk melihat semua jenis event.",
            parse_mode="Markdown"
        )
        return

    event_type = context.args[0].lower()
    try:
        duration = max(1, min(1440, int(context.args[1])))
    except ValueError:
        await update.message.reply_text("❌ Durasi tidak valid (menit).")
        return

    custom_msg = " ".join(context.args[2:]) if len(context.args) > 2 else ""
    user = update.effective_user
    owner_name = user.first_name or user.username or "Owner"

    success, err = start_event(event_type, duration, user.id, owner_name, custom_msg)
    if not success:
        await update.message.reply_text(err, parse_mode="Markdown")
        return

    ev = get_active_event()
    broadcast_text = (
        f"{ev.emoji} *EVENT DIMULAI!*\n\n"
        f"*{ev.name}*\n"
        f"_{ev.desc}_\n\n"
        f"⏳ Durasi: *{duration} menit*\n"
        + (f"\n💬 _{custom_msg}_\n" if custom_msg else "")
        + f"\n_Nikmati event ini, Trainer!_ 🎮"
    )

    from systems.spawn_system import get_all_active_groups
    group_ids = get_all_active_groups()
    sent_groups = 0
    for cid in group_ids:
        try:
            await context.bot.send_message(cid, broadcast_text, parse_mode="Markdown")
            sent_groups += 1
        except Exception:
            pass

    with get_session() as session:
        all_users = session.query(User).filter_by(is_banned=False).all()
        user_ids_to_notify = [u.id for u in all_users[:50]]

    await update.message.reply_text(
        f"✅ *Event dimulai!*\n\n"
        f"{ev.emoji} *{ev.name}*\n"
        f"⏳ Durasi: *{duration} menit*\n"
        f"📢 Broadcast ke *{sent_groups}* group",
        parse_mode="Markdown"
    )
    logger.info(f"Event {event_type} started by {user.id} for {duration}min")


@owner_only
async def ow_stop_event(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ev = stop_event()
    if not ev:
        await update.message.reply_text("❌ Tidak ada event yang sedang aktif.")
        return

    stop_text = (
        f"🏁 *Event Selesai!*\n\n"
        f"{ev.emoji} *{ev.name}* telah berakhir.\n"
        f"_Terima kasih sudah berpartisipasi!_"
    )
    from systems.spawn_system import get_all_active_groups
    for cid in get_all_active_groups():
        try:
            await context.bot.send_message(cid, stop_text, parse_mode="Markdown")
        except Exception:
            pass

    await update.message.reply_text(f"✅ Event *{ev.name}* dihentikan.", parse_mode="Markdown")


@owner_only
async def event_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = ["🎉 *DAFTAR EVENT*\n", "─" * 30 + "\n\n"]
    for key, ev in EVENT_CATALOG.items():
        lines.append(f"{ev['emoji']} `{key}`\n")
        lines.append(f"  _{ev['desc']}_\n")
        bonuses = []
        if ev.get("shiny_mult", 1) > 1:
            bonuses.append(f"Shiny x{ev['shiny_mult']}")
        if ev.get("exp_mult", 1) > 1:
            bonuses.append(f"EXP x{ev['exp_mult']}")
        if ev.get("coin_mult", 1) > 1:
            bonuses.append(f"Coin x{ev['coin_mult']}")
        if ev.get("spawn_rarity"):
            bonuses.append(f"Spawn: {ev['spawn_rarity'].upper()}")
        if bonuses:
            lines.append(f"  🎁 {' | '.join(bonuses)}\n")
        lines.append("\n")
    lines.append("_Gunakan: /owevent <type> <menit>_")
    await update.message.reply_text("".join(lines), parse_mode="Markdown")


async def event_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(format_event_status(), parse_mode="Markdown")


# ─── User Management ─────────────────────────────────────────────────────────

@owner_only
async def ow_ban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ `/owban <user_id> [alasan]`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return
    reason = " ".join(context.args[1:]) or "Dibanned oleh owner"
    with get_session() as session:
        user = session.get(User, target_id)
        if not user:
            await update.message.reply_text(f"❌ User *{target_id}* tidak ditemukan.", parse_mode="Markdown")
            return
        user.is_banned = True
        user.ban_reason = reason
        name = user.first_name or user.username or str(target_id)
    await update.message.reply_text(
        f"🔨 *{name}* (`{target_id}`) dibanned.\nAlasan: _{reason}_",
        parse_mode="Markdown"
    )
    logger.warning(f"Owner banned user {target_id}: {reason}")


@owner_only
async def ow_unban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ `/owunban <user_id>`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return
    with get_session() as session:
        user = session.get(User, target_id)
        if not user:
            await update.message.reply_text(f"❌ User *{target_id}* tidak ditemukan.", parse_mode="Markdown")
            return
        user.is_banned = False
        user.ban_reason = ""
        name = user.first_name or user.username or str(target_id)
    await update.message.reply_text(f"✅ *{name}* di-unban.", parse_mode="Markdown")


@owner_only
async def ow_wipe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Hapus semua data user (coins, exp, pokemon, guild)"""
    if not context.args:
        await update.message.reply_text("❌ `/owwipe <user_id>`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return

    confirm_arg = context.args[1] if len(context.args) > 1 else ""
    if confirm_arg.lower() != "confirm":
        await update.message.reply_text(
            f"⚠️ Ini akan menghapus SEMUA data user *{target_id}*!\n"
            f"Gunakan `/owwipe {target_id} confirm` untuk konfirmasi.",
            parse_mode="Markdown"
        )
        return

    with get_session() as session:
        user = session.get(User, target_id)
        if not user:
            await update.message.reply_text(f"❌ User *{target_id}* tidak ditemukan.", parse_mode="Markdown")
            return
        name = user.first_name or user.username or str(target_id)
        pcount = session.query(Pokemon).filter_by(owner_id=target_id).count()
        session.query(Pokemon).filter_by(owner_id=target_id).delete()
        user.level = 1
        user.exp = 0
        user.coins = 500
        user.gems = 10
        user.guild_id = None
        user.total_catches = 0
        user.total_battles = 0
        user.total_wins = 0
        user.daily_streak = 0
        user.inventory = "{}"
        user.active_quest = "{}"
        user.quest_progress = "{}"

    await update.message.reply_text(
        f"🗑️ Data *{name}* (`{target_id}`) diwipe!\n"
        f"  🎒 {pcount} Pokemon dihapus\n"
        f"  📊 Stats di-reset",
        parse_mode="Markdown"
    )
    logger.warning(f"Owner wiped user {target_id}")


@owner_only
async def set_level(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /setlevel <user_id> <level>"""
    if len(context.args) < 2:
        await update.message.reply_text("❌ `/setlevel <user_id> <level>`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
        level = max(1, min(999, int(context.args[1])))
    except ValueError:
        await update.message.reply_text("❌ Parameter tidak valid.")
        return
    with get_session() as session:
        user = session.get(User, target_id)
        if not user:
            await update.message.reply_text(f"❌ User *{target_id}* tidak ditemukan.", parse_mode="Markdown")
            return
        old = user.level
        user.level = level
        user.exp = 0
        name = user.first_name or user.username or str(target_id)
    await update.message.reply_text(
        f"✅ Level *{name}*: *{old}* → *{level}*",
        parse_mode="Markdown"
    )


@owner_only
async def set_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ `/setadmin <user_id>`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return
    if target_id not in cfg.ADMIN_IDS:
        cfg.ADMIN_IDS.append(target_id)
        await update.message.reply_text(f"✅ User *{target_id}* dijadikan Admin.", parse_mode="Markdown")
    else:
        await update.message.reply_text(f"ℹ️ User *{target_id}* sudah Admin.", parse_mode="Markdown")


@owner_only
async def remove_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ `/removeadmin <user_id>`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return
    if target_id in cfg.ADMIN_IDS:
        cfg.ADMIN_IDS.remove(target_id)
        await update.message.reply_text(f"✅ User *{target_id}* dicopot dari Admin.", parse_mode="Markdown")
    else:
        await update.message.reply_text(f"ℹ️ User *{target_id}* bukan Admin.", parse_mode="Markdown")


# ─── Broadcast & System ───────────────────────────────────────────────────────

@owner_only
async def ow_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ `/owbroadcast <pesan>`", parse_mode="Markdown")
        return
    message = " ".join(context.args)
    with get_session() as session:
        user_ids = [u.id for u in session.query(User).filter_by(is_banned=False).all()]

    msg = await update.message.reply_text(f"📢 Mengirim broadcast ke *{len(user_ids)}* user...", parse_mode="Markdown")
    sent, failed = 0, 0
    for uid in user_ids:
        try:
            await context.bot.send_message(
                uid,
                f"📢 *PENGUMUMAN*\n\n{message}",
                parse_mode="Markdown"
            )
            sent += 1
        except Exception:
            failed += 1
    await msg.edit_text(
        f"✅ Broadcast selesai!\n✅ Terkirim: *{sent}* | ❌ Gagal: *{failed}*",
        parse_mode="Markdown"
    )


@owner_only
async def ow_announce(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /owannounce <chat_id> <pesan>"""
    if len(context.args) < 2:
        await update.message.reply_text("❌ `/owannounce <chat_id> <pesan>`", parse_mode="Markdown")
        return
    try:
        chat_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Chat ID tidak valid.")
        return
    message = " ".join(context.args[1:])
    try:
        await context.bot.send_message(
            chat_id,
            f"📢 *PENGUMUMAN*\n\n{message}",
            parse_mode="Markdown"
        )
        await update.message.reply_text(f"✅ Pengumuman terkirim ke `{chat_id}`.", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ Gagal: {e}")


@owner_only
async def maintenance_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    mode = context.args[0].lower() if context.args else "status"
    if mode == "on":
        cfg.MAINTENANCE_MODE = True
        await update.message.reply_text("🔴 *Maintenance Mode: ON*\nSemua command user dinonaktifkan.", parse_mode="Markdown")
    elif mode == "off":
        cfg.MAINTENANCE_MODE = False
        await update.message.reply_text("🟢 *Maintenance Mode: OFF*\nBot kembali normal.", parse_mode="Markdown")
    else:
        status = "🔴 ON" if cfg.MAINTENANCE_MODE else "🟢 OFF"
        await update.message.reply_text(f"🔧 Maintenance Mode: *{status}*\nGunakan `/maintenance on|off`", parse_mode="Markdown")


@owner_only
async def set_shiny_rate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            f"❌ `/setshinyrate <rate>`\nSekarang: *{cfg.SHINY_RATE}* ({cfg.SHINY_RATE*100:.3f}%)",
            parse_mode="Markdown"
        )
        return
    try:
        rate = max(0.0001, min(1.0, float(context.args[0])))
    except ValueError:
        await update.message.reply_text("❌ Rate tidak valid (contoh: 0.002)")
        return
    old = cfg.SHINY_RATE
    cfg.SHINY_RATE = rate
    await update.message.reply_text(
        f"✅ Shiny rate: *{old}* → *{rate}* ({rate*100:.3f}%)",
        parse_mode="Markdown"
    )


@owner_only
async def set_alpha_rate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            f"❌ `/setalpha <rate>`\nSekarang: *{cfg.ALPHA_RATE}*",
            parse_mode="Markdown"
        )
        return
    try:
        rate = max(0.0001, min(1.0, float(context.args[0])))
    except ValueError:
        await update.message.reply_text("❌ Rate tidak valid.")
        return
    old = cfg.ALPHA_RATE
    cfg.ALPHA_RATE = rate
    await update.message.reply_text(
        f"✅ Alpha rate: *{old}* → *{rate}* ({rate*100:.3f}%)",
        parse_mode="Markdown"
    )


@owner_only
async def ow_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with get_session() as session:
        total_users = session.query(User).count()
        banned = session.query(User).filter_by(is_banned=True).count()
        total_pokemon = session.query(Pokemon).count()
        shiny_count = session.query(Pokemon).filter_by(is_shiny=True).count()
        alpha_count = session.query(Pokemon).filter_by(is_alpha=True).count()
        total_groups = session.query(RegisteredGroup).count()
        total_guilds = session.query(Guild).count()
        active_spawns = session.query(ActiveSpawn).count()
        top_user = session.query(User).order_by(User.level.desc()).first()
        top_catcher = session.query(User).order_by(User.total_catches.desc()).first()

    ev = get_active_event()
    ev_text = f"{ev.emoji} {ev.name} ({ev.remaining_minutes}m)" if ev else "Tidak ada"

    top_name = (top_user.first_name or top_user.username or "?") if top_user else "?"
    top_catch_name = (top_catcher.first_name or top_catcher.username or "?") if top_catcher else "?"

    history = get_event_history()
    hist_text = "\n".join(
        f"  • {h['name']} oleh {h['started_by']}" for h in history[:3]
    ) or "  Belum ada"

    text = (
        f"📊 *STATISTIK GLOBAL*\n"
        f"{'═' * 30}\n\n"
        f"👥 *Users:* {total_users} (banned: {banned})\n"
        f"🎒 *Pokemon:* {total_pokemon}\n"
        f"  ✨ Shiny: {shiny_count} | 👑 Alpha: {alpha_count}\n"
        f"💬 *Groups:* {total_groups}\n"
        f"🏰 *Guilds:* {total_guilds}\n"
        f"🌿 *Active Spawns:* {active_spawns}\n\n"
        f"🏆 *Top Level:* {top_name} (Lv.{top_user.level if top_user else '?'})\n"
        f"🎯 *Top Catcher:* {top_catch_name} ({top_catcher.total_catches if top_catcher else '?'} catches)\n\n"
        f"⚙️ *Config:*\n"
        f"  🌿 Spawn Rate: {cfg.SPAWN_INTERVAL_MINUTES} menit\n"
        f"  ✨ Shiny Rate: {cfg.SHINY_RATE*100:.3f}%\n"
        f"  👑 Alpha Rate: {cfg.ALPHA_RATE*100:.3f}%\n"
        f"  🔧 Maintenance: {'ON 🔴' if cfg.MAINTENANCE_MODE else 'OFF 🟢'}\n\n"
        f"🎉 *Event Aktif:* {ev_text}\n\n"
        f"📜 *Riwayat Event Terakhir:*\n{hist_text}"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


@owner_only
async def ow_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        with open("logs/bot.log", "r", encoding="utf-8") as f:
            lines = f.readlines()
        last_lines = lines[-30:] if len(lines) > 30 else lines
        log_text = "".join(last_lines)
        if len(log_text) > 3500:
            log_text = "...\n" + log_text[-3500:]
        await update.message.reply_text(
            f"📋 *LOG TERAKHIR:*\n```\n{log_text}\n```",
            parse_mode="Markdown"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Gagal baca log: {e}")


@owner_only
async def set_guild_cost(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /setguildcost <jumlah_koin>"""
    from database.engine import get_setting, set_setting
    if not context.args:
        current = get_setting("guild_create_cost", "2000")
        await update.message.reply_text(
            f"❌ `/setguildcost <jumlah>`\nBiaya buat guild sekarang: *{int(current):,} 💰*",
            parse_mode="Markdown"
        )
        return
    try:
        cost = max(0, int(context.args[0]))
    except ValueError:
        await update.message.reply_text("❌ Masukkan angka yang valid. Contoh: `/setguildcost 1000`", parse_mode="Markdown")
        return
    set_setting("guild_create_cost", str(cost))
    await update.message.reply_text(
        f"✅ Biaya buat guild diset ke *{cost:,} 💰*",
        parse_mode="Markdown"
    )


@owner_only
async def set_heal_cost(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /sethealcost <jumlah_koin>"""
    from database.engine import get_setting, set_setting
    if not context.args:
        current = get_setting("heal_cost", "50")
        await update.message.reply_text(
            f"❌ `/sethealcost <jumlah>`\nHarga heal sekarang: *{current} 💰*",
            parse_mode="Markdown"
        )
        return
    try:
        cost = max(0, int(context.args[0]))
    except ValueError:
        await update.message.reply_text("❌ Masukkan angka yang valid. Contoh: `/sethealcost 100`", parse_mode="Markdown")
        return
    set_setting("heal_cost", str(cost))
    await update.message.reply_text(
        f"✅ Harga /heal diset ke *{cost:,} 💰*\n"
        f"_(Gratis jika pemain punya Potion di inventory)_",
        parse_mode="Markdown"
    )


@owner_only
async def ow_user_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /owuserinfo <user_id>"""
    if not context.args:
        await update.message.reply_text("❌ `/owuserinfo <user_id>`", parse_mode="Markdown")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ User ID tidak valid.")
        return

    with get_session() as session:
        user = session.get(User, target_id)
        if not user:
            await update.message.reply_text(f"❌ User *{target_id}* tidak ditemukan.", parse_mode="Markdown")
            return
        pcount = session.query(Pokemon).filter_by(owner_id=target_id).count()
        shiny = session.query(Pokemon).filter_by(owner_id=target_id, is_shiny=True).count()

        import json as _json
        inv = _json.loads(user.inventory or "{}")
        inv_str = ", ".join(f"{v}x {k}" for k, v in list(inv.items())[:5]) or "Kosong"

        u_first = user.first_name or "—"
        u_uname = user.username or "—"
        u_banned = user.is_banned
        u_ban_reason = user.ban_reason or ""
        u_level = user.level
        u_exp = user.exp
        u_coins = user.coins
        u_gems = user.gems
        u_catches = user.total_catches
        u_battles = user.total_battles
        u_wins = user.total_wins
        u_streak = user.daily_streak
        u_guild_id = user.guild_id

    text = (
        f"👤 *USER INFO*\n"
        f"{'─' * 25}\n"
        f"🆔 ID: `{target_id}`\n"
        f"👤 Nama: *{u_first}* (@{u_uname})\n"
        f"🚫 Banned: *{'Ya' if u_banned else 'Tidak'}*"
        + (f"\n  Alasan: _{u_ban_reason}_" if u_banned else "") + "\n\n"
        f"📊 *Stats:*\n"
        f"  ⭐ Level: {u_level} | EXP: {u_exp}\n"
        f"  💰 Coins: {u_coins:,} | 💎 Gems: {u_gems}\n"
        f"  🎯 Catches: {u_catches}\n"
        f"  ⚔️ Battles: {u_battles} (Wins: {u_wins})\n"
        f"  🔥 Streak: {u_streak}\n\n"
        f"🎒 Pokemon: *{pcount}* (✨ {shiny} shiny)\n"
        f"🎒 Inventori: _{inv_str}_\n"
        f"🏰 Guild ID: {u_guild_id or '—'}"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


@owner_only
async def set_tm_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/settmprice <tm_type> <harga> — Atur harga TM di shop."""
    if len(context.args or []) < 2:
        from systems.api_cache import TM_CONFIG
        tm_list = " | ".join(TM_CONFIG.keys())
        await update.message.reply_text(
            f"❌ Penggunaan: `/settmprice <tm_type> <harga>`\n"
            f"TM tersedia: `{tm_list}`\n"
            f"Contoh: `/settmprice tm_rare 2000`",
            parse_mode="Markdown"
        )
        return

    tm_type = context.args[0].lower()
    try:
        new_price = int(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ Harga harus berupa angka.")
        return

    from systems.api_cache import TM_CONFIG
    if tm_type not in TM_CONFIG:
        tm_list = ", ".join(TM_CONFIG.keys())
        await update.message.reply_text(
            f"❌ TM tidak valid. Pilih: `{tm_list}`",
            parse_mode="Markdown"
        )
        return

    if new_price < 0:
        await update.message.reply_text("❌ Harga tidak boleh negatif.")
        return

    old_price = TM_CONFIG[tm_type]["price"]
    TM_CONFIG[tm_type]["price"] = new_price

    if tm_type in cfg.SHOP_ITEMS:
        cfg.SHOP_ITEMS[tm_type]["price"] = new_price

    from database.engine import set_setting
    set_setting(f"tm_price_{tm_type}", str(new_price))

    logger.info(f"Owner {update.effective_user.id} set {tm_type} price: {old_price} → {new_price}")
    await update.message.reply_text(
        f"✅ Harga *{TM_CONFIG[tm_type]['name']}* diubah:\n"
        f"  `{old_price:,}` → `{new_price:,}` 💰\n\n"
        f"_Perubahan langsung berlaku di /tmshop dan /shop_",
        parse_mode="Markdown"
    )


# ─── Raid Boss ──────────────────────────────────────────────────────────────

_RAID_RARITY_IDS = {
    "legendary":   None,
    "mythical":    None,
    "ultra_beast": None,
}


@owner_only
async def ow_raid_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/owraidstart <chat_id> [rarity] [pokemon_id]

    Contoh:
      /owraidstart -100123456789
      /owraidstart -100123456789 mythical
      /owraidstart -100123456789 legendary 150
    """
    user = update.effective_user
    args = context.args or []
    if not args:
        await update.message.reply_text(
            "❌ Penggunaan: `/owraidstart <chat_id> [rarity] [pokemon_id]`\n\n"
            "Rarity: legendary (default), mythical, ultra\\_beast\n"
            "Contoh: `/owraidstart -100123456789 mythical`",
            parse_mode="Markdown"
        )
        return

    try:
        chat_id = int(args[0])
    except ValueError:
        await update.message.reply_text("❌ chat\\_id harus berupa angka.", parse_mode="Markdown")
        return

    rarity = "legendary"
    if len(args) >= 2 and args[1] in ("legendary", "mythical", "ultra_beast"):
        rarity = args[1]

    pokemon_id_forced: int | None = None
    if len(args) >= 3:
        try:
            pokemon_id_forced = int(args[2])
        except ValueError:
            pass

    await update.message.reply_text(
        f"⏳ Menyiapkan Raid Boss *{rarity}* di chat `{chat_id}`...",
        parse_mode="Markdown"
    )

    from config import LEGENDARY_IDS, MYTHICAL_IDS, ULTRA_BEAST_IDS
    id_pool = {
        "legendary":   list(LEGENDARY_IDS),
        "mythical":    list(MYTHICAL_IDS),
        "ultra_beast": list(ULTRA_BEAST_IDS),
    }

    if pokemon_id_forced:
        pid = pokemon_id_forced
    else:
        pool = id_pool.get(rarity, list(LEGENDARY_IDS))
        pid = random.choice(pool)

    pkmn_data = fetch_pokemon(pid)
    if not pkmn_data:
        await update.message.reply_text(f"❌ Gagal fetch Pokemon ID {pid} dari PokeAPI. Coba lagi.")
        return

    pkmn_data["rarity"] = rarity

    from systems.raid_system import start_raid, get_active_raid
    active = get_active_raid(chat_id)
    if active:
        await update.message.reply_text(
            f"⚠️ Sudah ada Raid Boss *{active['pokemon_name']}* aktif di chat itu!\n"
            f"HP: {active['current_hp']:,}/{active['max_hp']:,}",
            parse_mode="Markdown"
        )
        return

    raid_info = start_raid(chat_id, pkmn_data, user.id)
    raid_id = raid_info["raid_id"]
    max_hp = raid_info["max_hp"]
    pkmn_name = raid_info["pokemon_name"]

    from config import RARITY_EMOJI
    from services.pokemon_service import get_type_emoji as _gte
    type_list = pkmn_data.get("types", ["normal"])
    type_str = " ".join(_gte(t) for t in type_list)
    rarity_e = RARITY_EMOJI.get(rarity, "🌟")

    hp_bar = "█" * 16
    announce_text = (
        f"🚨 *RAID BOSS MUNCUL!*\n"
        f"{'═' * 30}\n\n"
        f"{rarity_e} *{pkmn_name.upper()}*\n"
        f"Rarity: {rarity.upper()}\n"
        f"Tipe: {type_str}\n\n"
        f"❤️ HP: *{max_hp:,}/{max_hp:,}* (100%)\n"
        f"`{hp_bar}`\n\n"
        f"⚔️ Gunakan */raidattack* untuk menyerang!\n"
        f"📊 Cek status: */raidstatus*\n\n"
        f"_HP Total: {max_hp:,} (anti-cheat)_\n"
        f"_Ketika boss kalah, Pokemon akan bisa ditangkap!_"
    )

    try:
        sprite = pkmn_data.get("sprite") or pkmn_data.get("display_sprite")
        if sprite:
            sent = await context.bot.send_photo(
                chat_id=chat_id,
                photo=sprite,
                caption=announce_text,
                parse_mode="Markdown",
            )
        else:
            sent = await context.bot.send_message(
                chat_id=chat_id,
                text=announce_text,
                parse_mode="Markdown",
            )
        try:
            await context.bot.pin_chat_message(
                chat_id=chat_id, message_id=sent.message_id, disable_notification=False
            )
        except Exception:
            pass

        from systems.raid_system import update_raid_message_id
        update_raid_message_id(raid_id, sent.message_id)

        await update.message.reply_text(
            f"✅ Raid Boss *{pkmn_name}* ({rarity}) berhasil di-spawn!\n"
            f"❤️ HP: *{max_hp:,}*\n"
            f"📍 Chat ID: `{chat_id}`",
            parse_mode="Markdown"
        )
    except Exception as e:
        await update.message.reply_text(
            f"❌ Gagal kirim pesan ke chat {chat_id}.\n"
            f"Pastikan bot adalah admin di grup tsb.\nError: {e}"
        )


@owner_only
async def ow_raid_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/owraidstop <chat_id> — Force stop active raid in a group."""
    args = context.args or []
    if not args:
        await update.message.reply_text("❌ Penggunaan: `/owraidstop <chat_id>`", parse_mode="Markdown")
        return
    try:
        chat_id = int(args[0])
    except ValueError:
        await update.message.reply_text("❌ chat\\_id harus angka.", parse_mode="Markdown")
        return

    from database.engine import get_session
    from database.models import RaidBoss
    with get_session() as session:
        boss = session.query(RaidBoss).filter_by(chat_id=chat_id, status="active").first()
        if not boss:
            await update.message.reply_text("❌ Tidak ada raid aktif di chat tersebut.")
            return
        boss_name = boss.pokemon_name
        boss.status = "expired"

    await update.message.reply_text(
        f"✅ Raid Boss *{boss_name}* di chat `{chat_id}` telah dihentikan.",
        parse_mode="Markdown"
    )
    try:
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"⚠️ *Raid Boss {boss_name} telah berakhir!*\n_Raid dihentikan oleh admin._",
            parse_mode="Markdown",
        )
    except Exception:
        pass


@owner_only
async def ow_raid_toggle_attack(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/owraidtoggle — Toggle boss counter-attack on/off."""
    from database.engine import get_setting, set_setting
    current = get_setting("raid_boss_can_attack", "0")
    new_val = "0" if current == "1" else "1"
    set_setting("raid_boss_can_attack", new_val)
    status = "AKTIF 🔴" if new_val == "1" else "NONAKTIF 🟢"
    await update.message.reply_text(
        f"⚙️ Boss Counter-Attack: *{status}*\n"
        f"_(Berlaku untuk raid berikutnya)_",
        parse_mode="Markdown"
    )

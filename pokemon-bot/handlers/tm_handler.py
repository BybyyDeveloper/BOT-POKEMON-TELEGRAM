"""TM Handler: /tmshop, /usetm"""
from __future__ import annotations
import json
import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from database.engine import get_session, get_or_create_user
from database.models import Pokemon, User
from systems.api_cache import TM_CONFIG, TM_MOVES
from systems.move_system import use_tm_on_pokemon
from middlewares.cooldown import cooldown

logger = logging.getLogger(__name__)


@cooldown(3)
async def tmshop_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/tmshop — Browse and buy TMs."""
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        user_coins = db_user.coins
        user_gems = db_user.gems
        inv = json.loads(db_user.inventory or "{}")

    lines = [
        "💿 *TM SHOP*\n",
        f"💰 Koin: *{user_coins:,}* | 💎 Gems: *{user_gems}*\n",
        f"{'─' * 28}\n\n"
    ]

    keyboard = []
    for tm_id, cfg in TM_CONFIG.items():
        owned = inv.get(tm_id, 0)
        move_preview = ", ".join(m.replace("-", " ").title() for m in TM_MOVES.get(tm_id, [])[:3])
        lines.append(
            f"{cfg['emoji']} *{cfg['name']}* — {cfg['price']:,} 💰 / {cfg['gem_price']} 💎\n"
            f"  _{cfg['desc']}_\n"
            f"  Move: _{move_preview}_\n"
            f"  Punya: *{owned}*\n\n"
        )
        keyboard.append([
            InlineKeyboardButton(f"{cfg['emoji']} Beli {cfg['name']} (💰)", callback_data=f"tm_buy_{tm_id}_coin"),
            InlineKeyboardButton(f"💎 ({cfg['gem_price']})", callback_data=f"tm_buy_{tm_id}_gem"),
        ])

    lines.append("_Gunakan /usetm <no_pokemon> <tm_type> untuk memakai TM_")
    await update.message.reply_text(
        "".join(lines),
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def tm_buy_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    parts = data.split("_")
    if len(parts) < 4 or parts[0] != "tm" or parts[1] != "buy":
        return

    tm_id = "_".join(parts[2:-1])
    currency = parts[-1]

    cfg = TM_CONFIG.get(tm_id)
    if not cfg:
        await query.edit_message_text("❌ TM tidak valid.")
        return

    user = query.from_user
    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        inv = json.loads(db_user.inventory or "{}")

        if currency == "coin":
            price = cfg["price"]
            if db_user.coins < price:
                await query.answer(f"❌ Butuh {price:,} 💰, kamu punya {db_user.coins:,}", show_alert=True)
                return
            db_user.coins -= price
        else:
            price = cfg["gem_price"]
            if db_user.gems < price:
                await query.answer(f"❌ Butuh {price} 💎, kamu punya {db_user.gems}", show_alert=True)
                return
            db_user.gems -= price

        inv[tm_id] = inv.get(tm_id, 0) + 1
        db_user.inventory = json.dumps(inv)

    currency_str = f"{cfg['price']:,} 💰" if currency == "coin" else f"{cfg['gem_price']} 💎"
    await query.edit_message_text(
        f"✅ Berhasil membeli *{cfg['name']}*! (-{currency_str})\n"
        f"Gunakan `/usetm <no_pokemon> {tm_id}` untuk memakai.",
        parse_mode="Markdown"
    )


@cooldown(5)
async def usetm_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/usetm <pokemon_no> <tm_type>"""
    user = update.effective_user
    if not user:
        return

    if len((context.args or [])) < 2:
        tm_list = " | ".join(tm_id for tm_id in TM_CONFIG.keys())
        await update.message.reply_text(
            f"❌ Penggunaan: `/usetm <nomor_pokemon> <tm_type>`\n"
            f"TM tersedia: `{tm_list}`\n"
            f"Contoh: `/usetm 1 tm_rare`",
            parse_mode="Markdown"
        )
        return

    try:
        num = int(context.args[0]) - 1
    except ValueError:
        await update.message.reply_text("❌ Nomor Pokemon tidak valid.")
        return

    tm_type = context.args[1].lower()
    if tm_type not in TM_CONFIG:
        tm_list = ", ".join(TM_CONFIG.keys())
        await update.message.reply_text(
            f"❌ TM tidak valid. Pilih: `{tm_list}`",
            parse_mode="Markdown"
        )
        return

    with get_session() as session:
        all_pkmn = list(session.query(Pokemon).filter_by(owner_id=user.id).order_by(Pokemon.id).all())
        if num < 0 or num >= len(all_pkmn):
            await update.message.reply_text("❌ Nomor Pokemon tidak valid.")
            return
        pkmn = all_pkmn[num]
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        ok, msg = use_tm_on_pokemon(db_user, pkmn, tm_type)

    await update.message.reply_text(f"{'✅' if ok else '❌'} {msg}", parse_mode="Markdown")

"""Move Handler: /moves, /setmove, /forgetmove"""
from __future__ import annotations
import json
import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from database.engine import get_session, get_or_create_user
from database.models import Pokemon, LearnedMove
from systems.move_system import (
    get_pokemon_active_moves, get_pokemon_all_moves,
    set_active_move, forget_move, get_starter_moves,
)
from services.pokemon_service import get_type_emoji
from middlewares.cooldown import cooldown

logger = logging.getLogger(__name__)


def _get_active_pokemon(user_id: int) -> tuple[Pokemon | None, str]:
    """Get user's active battle pokemon."""
    with get_session() as session:
        from database.engine import get_or_create_user
        user = get_or_create_user(session, user_id, "", "")
        team = json.loads(user.active_team or "[]")
        if not team:
            all_pokemon = session.query(Pokemon).filter_by(owner_id=user_id).first()
            if not all_pokemon:
                return None, "Kamu belum punya Pokemon!"
            return all_pokemon, ""
        p = session.get(Pokemon, team[0])
        if not p:
            return None, "Pokemon aktif tidak ditemukan"
        return p, ""


@cooldown(3)
async def moves_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show moves for a pokemon. /moves [pokemon_number]"""
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        team = json.loads(db_user.active_team or "[]")

        if context.args:
            try:
                num = int(context.args[0]) - 1
                all_pkmn = list(session.query(Pokemon).filter_by(owner_id=user.id).order_by(Pokemon.id).all())
                if num < 0 or num >= len(all_pkmn):
                    await update.message.reply_text("❌ Nomor Pokemon tidak valid.")
                    return
                pkmn = all_pkmn[num]
            except ValueError:
                await update.message.reply_text("❌ Penggunaan: `/moves [nomor_pokemon]`", parse_mode="Markdown")
                return
        else:
            if not team:
                first = session.query(Pokemon).filter_by(owner_id=user.id).first()
                if not first:
                    await update.message.reply_text("❌ Kamu belum punya Pokemon!")
                    return
                pkmn = first
            else:
                pkmn = session.get(Pokemon, team[0])
                if not pkmn:
                    await update.message.reply_text("❌ Pokemon aktif tidak ditemukan.")
                    return

        p_id = pkmn.id
        p_name = pkmn.nickname or pkmn.name

    active = get_pokemon_active_moves(p_id)
    all_moves = get_pokemon_all_moves(p_id)

    lines = [f"📖 *Move {p_name}*\n{'─' * 25}\n"]
    lines.append("🔷 *Move Aktif (Slot 1-4):*\n")
    for i in range(4):
        found = next((m for m in active if m["slot"] == i), None)
        if found:
            te = get_type_emoji(found["type"])
            lines.append(
                f"  `{i+1}.` {te} *{found['display_name']}* — {found['type'].capitalize()} — "
                f"PWR:{found['power']} PP:{found['current_pp']}/{found['max_pp']}\n"
            )
        else:
            lines.append(f"  `{i+1}.` _(kosong)_\n")

    inactive = [m for m in all_moves if not m["is_active"]]
    if inactive:
        lines.append(f"\n📚 *Move Tidak Aktif:*\n")
        for m in inactive[:10]:
            te = get_type_emoji(m["type"])
            lines.append(f"  ▪ {te} {m['display_name']} — {m['type'].capitalize()} — PWR:{m['power']}\n")

    lines.append(f"\n_Gunakan /setmove untuk atur move_")
    await update.message.reply_text("".join(lines), parse_mode="Markdown")


@cooldown(3)
async def setmove_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/setmove <pokemon_no> — Show move slot menu."""
    user = update.effective_user
    if not user:
        return

    if not context.args:
        await update.message.reply_text(
            "❌ Penggunaan:\n`/setmove <nomor_pokemon>`\n\nContoh: `/setmove 1`",
            parse_mode="Markdown"
        )
        return

    try:
        num = int(context.args[0]) - 1
    except ValueError:
        await update.message.reply_text("❌ Masukkan nomor Pokemon yang valid.", parse_mode="Markdown")
        return

    with get_session() as session:
        all_pkmn = list(session.query(Pokemon).filter_by(owner_id=user.id).order_by(Pokemon.id).all())
        if num < 0 or num >= len(all_pkmn):
            await update.message.reply_text("❌ Nomor Pokemon tidak valid.")
            return
        pkmn = all_pkmn[num]
        p_id = pkmn.id
        p_name = pkmn.nickname or pkmn.name
        p_num = num

    all_moves = get_pokemon_all_moves(p_id)
    if not all_moves:
        await update.message.reply_text(f"❌ *{p_name}* belum punya move yang dipelajari.", parse_mode="Markdown")
        return

    keyboard = []
    for slot in range(4):
        row = []
        for move in all_moves[:4]:
            display = move["display_name"][:12]
            row.append(InlineKeyboardButton(
                f"S{slot+1}←{display}",
                callback_data=f"setmove_{p_id}_{move['name']}_{slot}"
            ))
            if len(row) == 2:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)
        keyboard.append([InlineKeyboardButton("─── ─── ───", callback_data="noop")])

    inactive = [m for m in all_moves if not m["is_active"]]
    if inactive:
        for move in inactive[:8]:
            display = move["display_name"][:14]
            te = get_type_emoji(move["type"])
            keyboard.append([
                InlineKeyboardButton(f"{te} {display}", callback_data=f"setmove_pick_{p_id}_{move['name']}")
            ])

    active = get_pokemon_active_moves(p_id)
    active_text = "\n".join(
        f"  `{m['slot']+1}.` {m['display_name']} (PP {m['current_pp']}/{m['max_pp']})"
        for m in active
    ) or "  _(belum ada)_"

    inactive_text = "\n".join(
        f"  ▪ {m['display_name']}"
        for m in inactive[:8]
    ) or "  _(semua sudah aktif)_"

    text = (
        f"⚙️ *Atur Move {p_name}*\n{'─' * 25}\n"
        f"🔷 *Aktif:*\n{active_text}\n\n"
        f"📚 *Tidak Aktif:*\n{inactive_text}\n\n"
        f"_Pilih move untuk dimasukkan ke slot:_"
    )
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))


async def setmove_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "noop":
        return

    parts = data.split("_")
    if parts[0] == "setmove" and len(parts) == 4:
        _, p_id_str, move_name, slot_str = parts
        p_id = int(p_id_str)
        slot = int(slot_str)
        ok, msg = set_active_move(p_id, move_name, slot)
        await query.edit_message_text(
            f"{'✅' if ok else '❌'} {msg}",
            parse_mode="Markdown"
        )
    elif parts[0] == "setmove" and parts[1] == "pick" and len(parts) == 4:
        _, _, p_id_str, move_name = parts
        p_id = int(p_id_str)
        keyboard = [
            [InlineKeyboardButton(f"Slot {i+1}", callback_data=f"setmove_{p_id}_{move_name}_{i}")]
            for i in range(4)
        ]
        keyboard.append([InlineKeyboardButton("❌ Batal", callback_data="setmove_cancel")])
        await query.edit_message_text(
            f"Pilih slot untuk *{move_name.replace('-', ' ').title()}*:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    elif data == "setmove_cancel":
        await query.edit_message_text("❌ Dibatalkan.")


@cooldown(3)
async def forgetmove_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/forgetmove <pokemon_no> <move_name>"""
    user = update.effective_user
    if not user:
        return

    if len((context.args or [])) < 2:
        await update.message.reply_text(
            "❌ Penggunaan: `/forgetmove <nomor_pokemon> <nama_move>`\nContoh: `/forgetmove 1 tackle`",
            parse_mode="Markdown"
        )
        return

    try:
        num = int(context.args[0]) - 1
    except ValueError:
        await update.message.reply_text("❌ Nomor Pokemon tidak valid.")
        return

    move_name = "-".join(context.args[1:]).lower()

    with get_session() as session:
        all_pkmn = list(session.query(Pokemon).filter_by(owner_id=user.id).order_by(Pokemon.id).all())
        if num < 0 or num >= len(all_pkmn):
            await update.message.reply_text("❌ Nomor Pokemon tidak valid.")
            return
        pkmn = all_pkmn[num]
        p_id = pkmn.id

    ok, msg = forget_move(p_id, move_name)
    await update.message.reply_text(f"{'✅' if ok else '❌'} {msg}", parse_mode="Markdown")

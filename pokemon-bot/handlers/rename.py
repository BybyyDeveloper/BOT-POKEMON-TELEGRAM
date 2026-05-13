from __future__ import annotations
from telegram import Update
from telegram.ext import ContextTypes
from database.engine import get_session, get_or_create_user
from database.models import Pokemon
from middlewares.cooldown import cooldown


@cooldown(5)
async def rename_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    if len(context.args) < 2:
        await update.message.reply_text(
            "❌ Penggunaan: `/renamepokemon <nomor> <nama baru>`\n"
            "Contoh: `/renamepokemon 1 Sparky`",
            parse_mode="Markdown"
        )
        return
    try:
        idx = int(context.args[0]) - 1
    except ValueError:
        await update.message.reply_text("❌ Nomor tidak valid.")
        return
    new_name = " ".join(context.args[1:]).strip()[:20]
    if not new_name:
        await update.message.reply_text("❌ Nama tidak boleh kosong.")
        return

    with get_session() as session:
        get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        pokemon_list = (
            session.query(Pokemon)
            .filter_by(owner_id=user.id)
            .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
            .all()
        )
        if idx < 0 or idx >= len(pokemon_list):
            await update.message.reply_text("❌ Nomor Pokemon tidak valid.")
            return
        p = pokemon_list[idx]
        old_name = p.nickname or p.name
        p.nickname = new_name

    await update.message.reply_text(
        f"✏️ *{old_name}* berganti nama menjadi *{new_name}*!",
        parse_mode="Markdown"
    )


@cooldown(5)
async def favorite_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    if not context.args:
        await update.message.reply_text("❌ Penggunaan: `/favorite <nomor>`", parse_mode="Markdown")
        return
    try:
        idx = int(context.args[0]) - 1
    except ValueError:
        await update.message.reply_text("❌ Nomor tidak valid.")
        return

    with get_session() as session:
        get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        pokemon_list = (
            session.query(Pokemon)
            .filter_by(owner_id=user.id)
            .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
            .all()
        )
        if idx < 0 or idx >= len(pokemon_list):
            await update.message.reply_text("❌ Nomor Pokemon tidak valid.")
            return
        p = pokemon_list[idx]
        p.is_favorite = not p.is_favorite
        state = "❤️ ditambahkan ke" if p.is_favorite else "💔 dihapus dari"
        name = p.nickname or p.name

    await update.message.reply_text(
        f"⭐ *{name}* {state} favorit!",
        parse_mode="Markdown"
    )


@cooldown(10)
async def release_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    if not context.args:
        await update.message.reply_text("❌ Penggunaan: `/release <nomor>`", parse_mode="Markdown")
        return
    try:
        idx = int(context.args[0]) - 1
    except ValueError:
        await update.message.reply_text("❌ Nomor tidak valid.")
        return

    with get_session() as session:
        get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        pokemon_list = (
            session.query(Pokemon)
            .filter_by(owner_id=user.id)
            .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
            .all()
        )
        if idx < 0 or idx >= len(pokemon_list):
            await update.message.reply_text("❌ Nomor Pokemon tidak valid.")
            return
        p = pokemon_list[idx]
        if p.is_locked:
            await update.message.reply_text(f"🔒 *{p.name}* terkunci! Unlock dulu.", parse_mode="Markdown")
            return
        if p.is_favorite:
            await update.message.reply_text(f"❤️ *{p.name}* adalah favorit! Hapus dari favorit dulu.", parse_mode="Markdown")
            return
        name = p.nickname or p.name
        session.delete(p)

    await update.message.reply_text(
        f"👋 *{name}* dilepaskan ke alam liar.\n_Selamat jalan, {name}!_",
        parse_mode="Markdown"
    )

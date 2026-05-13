from __future__ import annotations
from telegram import Update
from telegram.ext import ContextTypes
from database.engine import get_session, get_or_create_user
from systems.economy_system import buy_item, sell_item, format_shop, format_inventory
from middlewares.cooldown import cooldown


@cooldown(3)
async def shop_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(format_shop(), parse_mode="Markdown")


@cooldown(3)
async def buy_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    if not context.args:
        await update.message.reply_text(
            "❌ Penggunaan: `/buy <item> [qty]`\nContoh: `/buy pokeball 5`",
            parse_mode="Markdown"
        )
        return

    item_name = context.args[0].lower()
    qty = 1
    if len(context.args) > 1:
        try:
            qty = max(1, min(99, int(context.args[1])))
        except ValueError:
            qty = 1

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        success, msg = buy_item(session, db_user, item_name, qty)

    await update.message.reply_text(msg, parse_mode="Markdown")


@cooldown(3)
async def sell_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    if not context.args:
        await update.message.reply_text(
            "❌ Penggunaan: `/sell <item> [qty]`",
            parse_mode="Markdown"
        )
        return
    item_name = context.args[0].lower()
    qty = 1
    if len(context.args) > 1:
        try:
            qty = max(1, min(99, int(context.args[1])))
        except ValueError:
            qty = 1

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        success, msg = sell_item(session, db_user, item_name, qty)

    await update.message.reply_text(msg, parse_mode="Markdown")


@cooldown(3)
async def inventory_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        text = format_inventory(db_user)
    await update.message.reply_text(text, parse_mode="Markdown")

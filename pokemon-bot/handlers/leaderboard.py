from __future__ import annotations
from telegram import Update
from telegram.ext import ContextTypes
from database.engine import get_session
from database.models import User, Pokemon
from middlewares.cooldown import cooldown


@cooldown(10)
async def leaderboard_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    mode = context.args[0].lower() if context.args else "level"

    with get_session() as session:
        if mode == "catch":
            users = session.query(User).order_by(User.total_catches.desc()).limit(10).all()
            title = "🎯 TOP CATCHER"
            def stat(u): return f"{u.total_catches} catches"
        elif mode == "battle":
            users = session.query(User).order_by(User.total_wins.desc()).limit(10).all()
            title = "⚔️ TOP WARRIOR"
            def stat(u): return f"{u.total_wins} wins"
        elif mode == "coin":
            users = session.query(User).order_by(User.coins.desc()).limit(10).all()
            title = "💰 TOP RICHEST"
            def stat(u): return f"{u.coins:,} coins"
        elif mode == "pokemon":
            result = (
                session.query(User.id, User.first_name, User.username)
                .join(Pokemon, Pokemon.owner_id == User.id)
                .group_by(User.id)
                .order_by(__import__("sqlalchemy").func.count(Pokemon.id).desc())
                .limit(10)
                .all()
            )
            title = "🎒 MOST POKEMON"
            lines = [f"🏆 *{title}*\n{'─' * 25}\n"]
            medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
            for i, (uid, fname, uname) in enumerate(result):
                cnt = session.query(Pokemon).filter_by(owner_id=uid).count()
                name = fname or uname or "Trainer"
                lines.append(f"{medals[i]} *{name}* — {cnt} Pokemon\n")
            await update.message.reply_text("".join(lines), parse_mode="Markdown")
            return
        else:
            users = session.query(User).order_by(User.level.desc(), User.exp.desc()).limit(10).all()
            title = "⭐ TOP LEVEL"
            def stat(u): return f"Lv.{u.level}"

        medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
        lines = [f"🏆 *{title}*\n{'─' * 25}\n"]
        for i, u in enumerate(users):
            name = u.first_name or u.username or "Trainer"
            lines.append(f"{medals[i]} *{name}* — {stat(u)}\n")

    footer = "\n_/leaderboard [level|catch|battle|coin|pokemon]_"
    await update.message.reply_text("".join(lines) + footer, parse_mode="Markdown")

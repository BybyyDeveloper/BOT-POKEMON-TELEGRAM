from __future__ import annotations
import time
from collections import defaultdict
from functools import wraps
from telegram import Update
from telegram.ext import ContextTypes

_cooldowns: dict[str, dict[int, float]] = defaultdict(dict)


def is_on_cooldown(user_id: int, command: str, seconds: int) -> tuple[bool, int]:
    last = _cooldowns[command].get(user_id, 0)
    remaining = int(seconds - (time.time() - last))
    if remaining > 0:
        return True, remaining
    return False, 0


def set_cooldown(user_id: int, command: str):
    _cooldowns[command][user_id] = time.time()


def cooldown(seconds: int, message: str = "⏳ Cooldown aktif! Tunggu *{remaining}* detik lagi."):
    def decorator(func):
        @wraps(func)
        async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
            if not update.effective_user:
                return await func(update, context, *args, **kwargs)
            user_id = update.effective_user.id
            cmd = func.__name__
            on_cd, remaining = is_on_cooldown(user_id, cmd, seconds)
            if on_cd:
                if update.message:
                    await update.message.reply_text(
                        message.format(remaining=remaining),
                        parse_mode="Markdown"
                    )
                return
            set_cooldown(user_id, cmd)
            return await func(update, context, *args, **kwargs)
        return wrapper
    return decorator


def anti_spam(max_calls: int = 3, window: int = 10):
    _counts: dict[int, list[float]] = defaultdict(list)
    def decorator(func):
        @wraps(func)
        async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
            if not update.effective_user:
                return await func(update, context, *args, **kwargs)
            user_id = update.effective_user.id
            now = time.time()
            calls = [t for t in _counts[user_id] if now - t < window]
            calls.append(now)
            _counts[user_id] = calls
            if len(calls) > max_calls:
                if update.message:
                    await update.message.reply_text(
                        "🚫 Terlalu banyak request! Tunggu sebentar.",
                        parse_mode="Markdown"
                    )
                return
            return await func(update, context, *args, **kwargs)
        return wrapper
    return decorator

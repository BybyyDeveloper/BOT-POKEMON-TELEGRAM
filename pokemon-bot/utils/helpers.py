from __future__ import annotations
import re


def mention_user(user_id: int, name: str) -> str:
    safe_name = re.sub(r'[_*\[\]()~`>#+\-=|{}.!]', '', name)
    return f"[{safe_name}](tg://user?id={user_id})"


def chunk_list(lst: list, n: int) -> list[list]:
    return [lst[i:i + n] for i in range(0, len(lst), n)]


def truncate(text: str, max_len: int = 200) -> str:
    return text[:max_len] + "..." if len(text) > max_len else text


def safe_int(val, default: int = 0) -> int:
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def format_number(n: int) -> str:
    if n >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n/1_000:.1f}K"
    return str(n)

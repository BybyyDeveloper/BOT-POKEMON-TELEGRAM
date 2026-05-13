from __future__ import annotations
import json
import random
import time
from typing import Optional

DAILY_QUESTS = [
    {"key": "catch_5", "desc": "Tangkap 5 Pokemon", "goal": 5, "type": "catch",
     "reward_coins": 300, "reward_exp": 150, "emoji": "🎯"},
    {"key": "battle_3", "desc": "Menangkan 3 battle", "goal": 3, "type": "battle_win",
     "reward_coins": 400, "reward_exp": 200, "emoji": "⚔️"},
    {"key": "catch_rare", "desc": "Tangkap 1 Pokemon Rare+", "goal": 1, "type": "catch_rare",
     "reward_coins": 500, "reward_exp": 300, "emoji": "💙"},
    {"key": "login_daily", "desc": "Login hari ini", "goal": 1, "type": "login",
     "reward_coins": 100, "reward_exp": 50, "emoji": "📅"},
    {"key": "catch_10", "desc": "Tangkap 10 Pokemon", "goal": 10, "type": "catch",
     "reward_coins": 600, "reward_exp": 300, "emoji": "🎯"},
    {"key": "battle_5", "desc": "Menangkan 5 battle", "goal": 5, "type": "battle_win",
     "reward_coins": 700, "reward_exp": 400, "emoji": "⚔️"},
]

WEEKLY_QUESTS = [
    {"key": "catch_50", "desc": "Tangkap 50 Pokemon", "goal": 50, "type": "catch",
     "reward_coins": 2000, "reward_exp": 1000, "reward_gems": 5, "emoji": "🌟"},
    {"key": "win_20", "desc": "Menangkan 20 battle", "goal": 20, "type": "battle_win",
     "reward_coins": 3000, "reward_exp": 1500, "reward_gems": 8, "emoji": "🏆"},
    {"key": "catch_legendary", "desc": "Tangkap 1 Legendary", "goal": 1, "type": "catch_legendary",
     "reward_coins": 5000, "reward_exp": 2000, "reward_gems": 20, "emoji": "🌟"},
]


def get_active_quest(user) -> Optional[dict]:
    try:
        return json.loads(user.active_quest or "{}")
    except Exception:
        return {}


def get_quest_progress(user) -> dict:
    try:
        return json.loads(user.quest_progress or "{}")
    except Exception:
        return {}


def assign_daily_quest(user):
    quest = random.choice(DAILY_QUESTS)
    user.active_quest = json.dumps(quest)
    user.quest_progress = json.dumps({"current": 0, "assigned_at": int(time.time())})
    return quest


def update_quest_progress(user, event_type: str, rarity: str = "common") -> Optional[dict]:
    quest = get_active_quest(user)
    if not quest:
        return None
    progress = get_quest_progress(user)
    if progress.get("completed"):
        return None

    qt = quest.get("type")
    matched = False
    if qt == "catch" and event_type == "catch":
        matched = True
    elif qt == "battle_win" and event_type == "battle_win":
        matched = True
    elif qt == "catch_rare" and event_type == "catch" and rarity in ("rare", "epic", "legendary", "mythical", "ultra_beast"):
        matched = True
    elif qt == "catch_legendary" and event_type == "catch" and rarity in ("legendary", "mythical", "ultra_beast"):
        matched = True
    elif qt == "login" and event_type == "login":
        matched = True

    if matched:
        progress["current"] = progress.get("current", 0) + 1
        if progress["current"] >= quest.get("goal", 1):
            progress["completed"] = True

    user.quest_progress = json.dumps(progress)
    return quest if matched else None


def claim_quest_reward(session, user) -> tuple[bool, dict]:
    quest = get_active_quest(user)
    progress = get_quest_progress(user)
    if not quest or not progress.get("completed"):
        return False, {}
    if progress.get("claimed"):
        return False, {}
    progress["claimed"] = True
    user.quest_progress = json.dumps(progress)
    user.coins += quest.get("reward_coins", 0)
    user.gems += quest.get("reward_gems", 0)
    return True, quest


def format_quest_status(user) -> str:
    quest = get_active_quest(user)
    if not quest:
        return "📋 *QUEST*\n\nKamu belum punya quest aktif.\nGunakan /quest untuk assign quest baru!"
    progress = get_quest_progress(user)
    current = progress.get("current", 0)
    goal = quest.get("goal", 1)
    completed = progress.get("completed", False)
    claimed = progress.get("claimed", False)
    status = "✅ SELESAI" if completed else f"{current}/{goal}"
    claim_hint = "\n_Gunakan /claim untuk ambil reward!_" if completed and not claimed else ""
    bar_filled = min(10, int((current / goal) * 10))
    bar = "▰" * bar_filled + "▱" * (10 - bar_filled)
    return (
        f"📋 *QUEST HARIAN*\n{'─' * 20}\n"
        f"{quest.get('emoji','📌')} {quest['desc']}\n"
        f"Progress: [{bar}] {status}\n\n"
        f"🎁 *Reward:*\n"
        f"  💰 {quest.get('reward_coins', 0):,} Koin\n"
        f"  ⭐ {quest.get('reward_exp', 0):,} EXP"
        + (f"\n  💎 {quest.get('reward_gems', 0)} Gems" if quest.get("reward_gems") else "")
        + claim_hint
    )

"""Modern Guild System: ranks, contributions, leveling, buffs, logs."""
from __future__ import annotations
import json
import time
import logging
from typing import Optional

from database.engine import get_session
from database.models import Guild, User, GuildLog, GuildContribution

logger = logging.getLogger(__name__)

GUILD_ROLES = ["member", "officer", "co_leader", "leader"]
ROLE_EMOJI = {
    "member":    "👤",
    "officer":   "⭐",
    "co_leader": "💠",
    "leader":    "👑",
}
ROLE_DISPLAY = {
    "member":    "Member",
    "officer":   "Officer",
    "co_leader": "Co-Leader",
    "leader":    "Leader",
}

GUILD_LEVEL_EXP = {
    1: 0, 2: 1000, 3: 3000, 4: 7000, 5: 15000,
    6: 30000, 7: 60000, 8: 100000, 9: 150000, 10: 250000,
}

GUILD_LEVEL_MAX_MEMBERS = {
    1: 20, 2: 25, 3: 30, 4: 35, 5: 40,
    6: 45, 7: 50, 8: 55, 9: 60, 10: 70,
}

GUILD_LEVEL_BUFFS = {
    1:  {"buff_exp": 1.0,  "buff_coin": 1.0,  "buff_catch": 1.0,  "buff_shiny": 1.0},
    2:  {"buff_exp": 1.05, "buff_coin": 1.05, "buff_catch": 1.02, "buff_shiny": 1.02},
    3:  {"buff_exp": 1.10, "buff_coin": 1.10, "buff_catch": 1.05, "buff_shiny": 1.05},
    4:  {"buff_exp": 1.15, "buff_coin": 1.15, "buff_catch": 1.08, "buff_shiny": 1.08},
    5:  {"buff_exp": 1.20, "buff_coin": 1.20, "buff_catch": 1.10, "buff_shiny": 1.10},
    6:  {"buff_exp": 1.25, "buff_coin": 1.25, "buff_catch": 1.15, "buff_shiny": 1.15},
    7:  {"buff_exp": 1.30, "buff_coin": 1.30, "buff_catch": 1.18, "buff_shiny": 1.18},
    8:  {"buff_exp": 1.40, "buff_coin": 1.40, "buff_catch": 1.20, "buff_shiny": 1.20},
    9:  {"buff_exp": 1.50, "buff_coin": 1.50, "buff_catch": 1.25, "buff_shiny": 1.25},
    10: {"buff_exp": 2.00, "buff_coin": 2.00, "buff_catch": 1.50, "buff_shiny": 2.00},
}


def add_guild_exp(guild_id: int, exp_amount: int) -> Optional[int]:
    """Add EXP to guild, handle level up. Returns new level if leveled up."""
    with get_session() as session:
        guild = session.get(Guild, guild_id)
        if not guild:
            return None
        guild.exp += exp_amount
        leveled_up = False
        while guild.level < 10:
            next_level = guild.level + 1
            needed = GUILD_LEVEL_EXP.get(next_level, 999999)
            if guild.exp >= needed:
                guild.level = next_level
                guild.max_members = GUILD_LEVEL_MAX_MEMBERS.get(next_level, guild.max_members)
                buffs = GUILD_LEVEL_BUFFS.get(next_level, {})
                guild.buff_exp = buffs.get("buff_exp", guild.buff_exp)
                guild.buff_coin = buffs.get("buff_coin", guild.buff_coin)
                guild.buff_catch = buffs.get("buff_catch", guild.buff_catch)
                guild.buff_shiny = buffs.get("buff_shiny", guild.buff_shiny)
                leveled_up = True
                log_guild_action(guild_id, None, "level_up", f"Guild naik ke Level {next_level}!")
            else:
                break
        return guild.level if leveled_up else None


def get_guild_buffs(guild_id: Optional[int]) -> dict:
    """Get active buff multipliers for a guild member."""
    if not guild_id:
        return {"buff_exp": 1.0, "buff_coin": 1.0, "buff_catch": 1.0, "buff_shiny": 1.0}
    with get_session() as session:
        guild = session.get(Guild, guild_id)
        if not guild:
            return {"buff_exp": 1.0, "buff_coin": 1.0, "buff_catch": 1.0, "buff_shiny": 1.0}
        return {
            "buff_exp":   guild.buff_exp,
            "buff_coin":  guild.buff_coin,
            "buff_catch": guild.buff_catch,
            "buff_shiny": guild.buff_shiny,
        }


def log_guild_action(guild_id: int, user_id: Optional[int], action: str, detail: str = "", username: str = ""):
    with get_session() as session:
        entry = GuildLog(
            guild_id=guild_id,
            user_id=user_id,
            username=username,
            action=action,
            detail=detail,
        )
        session.add(entry)


def donate_to_guild(user_id: int, guild_id: int, coins: int = 0, gems: int = 0) -> tuple[bool, str]:
    """Donate coins/gems to guild."""
    with get_session() as session:
        user = session.get(User, user_id)
        guild = session.get(Guild, guild_id)
        if not user or not guild:
            return False, "Data tidak ditemukan"
        if user.guild_id != guild_id:
            return False, "Kamu tidak bergabung ke guild ini"
        if coins > 0 and user.coins < coins:
            return False, f"Koin tidak cukup (punya: {user.coins:,})"
        if gems > 0 and user.gems < gems:
            return False, f"Gems tidak cukup (punya: {user.gems})"
        if coins == 0 and gems == 0:
            return False, "Masukkan jumlah donasi"

        user.coins -= coins
        user.gems -= gems
        guild.coins += coins
        guild.gems += gems

        score = coins + gems * 100
        user.guild_contribution = (user.guild_contribution or 0) + score

        contrib = session.query(GuildContribution).filter_by(
            guild_id=guild_id, user_id=user_id
        ).first()
        if not contrib:
            contrib = GuildContribution(guild_id=guild_id, user_id=user_id)
            session.add(contrib)
        contrib.coins_donated += coins
        contrib.gems_donated += gems
        contrib.total_score += score
        contrib.last_donation = int(time.time())

        guild_exp = score // 10
        session.flush()

    add_guild_exp(guild_id, guild_exp)
    parts = []
    if coins: parts.append(f"{coins:,} 💰")
    if gems: parts.append(f"{gems} 💎")
    log_guild_action(guild_id, user_id, "donate", " + ".join(parts), user.username or user.first_name)
    return True, f"✅ Donasi {'+ '.join(parts)} berhasil!\n+{guild_exp} Guild EXP"


def get_contribution_leaderboard(guild_id: int, limit: int = 10) -> list[dict]:
    with get_session() as session:
        contribs = (
            session.query(GuildContribution)
            .filter_by(guild_id=guild_id)
            .order_by(GuildContribution.total_score.desc())
            .limit(limit)
            .all()
        )
        result = []
        for c in contribs:
            user = session.get(User, c.user_id)
            name = (user.first_name or user.username or "Unknown") if user else "Unknown"
            result.append({
                "user_id": c.user_id,
                "name": name,
                "coins": c.coins_donated,
                "gems": c.gems_donated,
                "score": c.total_score,
            })
        return result


def can_promote(requester_role: str, target_role: str) -> bool:
    """Check if requester can promote target one step."""
    req_idx = GUILD_ROLES.index(requester_role) if requester_role in GUILD_ROLES else 0
    tgt_idx = GUILD_ROLES.index(target_role) if target_role in GUILD_ROLES else 0
    return req_idx >= 3 or (req_idx == 2 and tgt_idx < 2)


def promote_member(guild_id: int, requester_id: int, target_id: int) -> tuple[bool, str]:
    with get_session() as session:
        guild = session.get(Guild, guild_id)
        requester = session.get(User, requester_id)
        target = session.get(User, target_id)
        if not guild or not requester or not target:
            return False, "User tidak ditemukan"
        if target.guild_id != guild_id:
            return False, "Target bukan member guild ini"
        req_role = requester.guild_role or "member"
        tgt_role = target.guild_role or "member"
        if req_role not in ("leader", "co_leader"):
            return False, "Kamu tidak punya izin untuk promote"
        tgt_idx = GUILD_ROLES.index(tgt_role) if tgt_role in GUILD_ROLES else 0
        if tgt_idx >= len(GUILD_ROLES) - 2:
            return False, "Tidak bisa di-promote lagi"
        new_role = GUILD_ROLES[tgt_idx + 1]
        target.guild_role = new_role
        name = target.first_name or target.username or f"User {target_id}"
    log_guild_action(guild_id, requester_id, "promote", f"Promoted {name} to {new_role}")
    return True, f"✅ *{name}* di-promote menjadi *{ROLE_DISPLAY[new_role]}*"


def demote_member(guild_id: int, requester_id: int, target_id: int) -> tuple[bool, str]:
    with get_session() as session:
        guild = session.get(Guild, guild_id)
        requester = session.get(User, requester_id)
        target = session.get(User, target_id)
        if not guild or not requester or not target:
            return False, "User tidak ditemukan"
        if target.guild_id != guild_id:
            return False, "Target bukan member guild ini"
        req_role = requester.guild_role or "member"
        tgt_role = target.guild_role or "member"
        if req_role not in ("leader", "co_leader"):
            return False, "Kamu tidak punya izin"
        if tgt_role == "member":
            return False, "Sudah di level terendah"
        if tgt_role == "leader":
            return False, "Tidak bisa demote leader"
        tgt_idx = GUILD_ROLES.index(tgt_role) if tgt_role in GUILD_ROLES else 0
        new_role = GUILD_ROLES[max(0, tgt_idx - 1)]
        target.guild_role = new_role
        name = target.first_name or target.username or f"User {target_id}"
    log_guild_action(guild_id, requester_id, "demote", f"Demoted {name} to {new_role}")
    return True, f"✅ *{name}* di-demote menjadi *{ROLE_DISPLAY[new_role]}*"


def kick_member(guild_id: int, requester_id: int, target_id: int) -> tuple[bool, str]:
    with get_session() as session:
        guild = session.get(Guild, guild_id)
        requester = session.get(User, requester_id)
        target = session.get(User, target_id)
        if not guild or not requester or not target:
            return False, "User tidak ditemukan"
        if target.guild_id != guild_id:
            return False, "Target bukan member guild ini"
        req_role = requester.guild_role or "member"
        if req_role not in ("leader", "co_leader", "officer"):
            return False, "Kamu tidak punya izin kick"
        tgt_role = target.guild_role or "member"
        if tgt_role in ("leader", "co_leader") and req_role != "leader":
            return False, "Tidak bisa kick Co-Leader atau Leader"
        name = target.first_name or target.username or f"User {target_id}"
        target.guild_id = None
        target.guild_role = "member"
        target.last_guild_leave = int(time.time())
    log_guild_action(guild_id, requester_id, "kick", f"Kicked {name}")
    return True, f"✅ *{name}* dikeluarkan dari guild"


def transfer_leadership(guild_id: int, leader_id: int, new_leader_id: int) -> tuple[bool, str]:
    with get_session() as session:
        guild = session.get(Guild, guild_id)
        if not guild or guild.leader_id != leader_id:
            return False, "Kamu bukan leader guild"
        old_leader = session.get(User, leader_id)
        new_leader = session.get(User, new_leader_id)
        if not old_leader or not new_leader:
            return False, "User tidak ditemukan"
        if new_leader.guild_id != guild_id:
            return False, "Target bukan member guild ini"
        guild.leader_id = new_leader_id
        new_leader.guild_role = "leader"
        old_leader.guild_role = "co_leader"
        name = new_leader.first_name or new_leader.username
    log_guild_action(guild_id, leader_id, "transfer_leadership", f"Leadership transferred to {name}")
    return True, f"✅ Kepemimpinan dialihkan ke *{name}*"


def get_guild_logs(guild_id: int, limit: int = 20) -> list[dict]:
    with get_session() as session:
        logs = (
            session.query(GuildLog)
            .filter_by(guild_id=guild_id)
            .order_by(GuildLog.timestamp.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "action": l.action,
                "detail": l.detail,
                "username": l.username,
                "timestamp": l.timestamp,
            }
            for l in logs
        ]

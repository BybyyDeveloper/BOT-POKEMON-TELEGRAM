"""Guild War System: declare war, battle, scoring, rewards."""
from __future__ import annotations
import time
import random
import logging

from database.engine import get_session
from database.models import Guild, User, GuildWar

logger = logging.getLogger(__name__)

WAR_DURATION = 24 * 3600
WAR_WIN_REWARD_COINS = 2000
WAR_WIN_REWARD_EXP = 500
WAR_LOSS_REWARD_EXP = 100


def declare_war(attacker_guild_id: int, defender_guild_id: int) -> tuple[bool, str]:
    if attacker_guild_id == defender_guild_id:
        return False, "Tidak bisa berperang dengan guild sendiri"

    with get_session() as session:
        attacker = session.get(Guild, attacker_guild_id)
        defender = session.get(Guild, defender_guild_id)
        if not attacker or not defender:
            return False, "Guild tidak ditemukan"

        existing = session.query(GuildWar).filter(
            GuildWar.status == "active",
            (
                (GuildWar.attacker_guild_id == attacker_guild_id) |
                (GuildWar.defender_guild_id == attacker_guild_id) |
                (GuildWar.attacker_guild_id == defender_guild_id) |
                (GuildWar.defender_guild_id == defender_guild_id)
            )
        ).first()
        if existing:
            return False, "Salah satu guild sedang dalam perang lain"

        war = GuildWar(
            attacker_guild_id=attacker_guild_id,
            defender_guild_id=defender_guild_id,
            status="active",
            reward_coins=WAR_WIN_REWARD_COINS,
        )
        session.add(war)
        session.flush()
        war_id = war.id

    logger.info(f"Guild war declared: {attacker_guild_id} vs {defender_guild_id} (war_id={war_id})")
    return True, f"⚔️ Perang dimulai! Guild *{attacker.name}* vs *{defender.name}*\n⏱️ Durasi: 24 jam"


def contribute_war_score(guild_id: int, user_id: int, score: int) -> bool:
    """Add war score for a guild."""
    with get_session() as session:
        user = session.get(User, user_id)
        if not user or user.guild_id != guild_id:
            return False

        war = session.query(GuildWar).filter(
            GuildWar.status == "active",
            (
                (GuildWar.attacker_guild_id == guild_id) |
                (GuildWar.defender_guild_id == guild_id)
            )
        ).first()
        if not war:
            return False

        if war.attacker_guild_id == guild_id:
            war.attacker_score += score
        else:
            war.defender_score += score

        return True


def check_and_end_wars() -> list[dict]:
    """Check for expired wars and end them. Returns list of ended wars."""
    ended = []
    now = int(time.time())
    with get_session() as session:
        active_wars = session.query(GuildWar).filter_by(status="active").all()
        for war in active_wars:
            if now - war.started_at >= WAR_DURATION:
                if war.attacker_score > war.defender_score:
                    war.winner_guild_id = war.attacker_guild_id
                elif war.defender_score > war.attacker_score:
                    war.winner_guild_id = war.defender_guild_id
                else:
                    war.winner_guild_id = None

                war.status = "ended"
                war.ended_at = now

                attacker = session.get(Guild, war.attacker_guild_id)
                defender = session.get(Guild, war.defender_guild_id)

                if war.winner_guild_id and attacker and defender:
                    winner = attacker if war.winner_guild_id == attacker.id else defender
                    loser = defender if winner == attacker else attacker
                    winner.coins += WAR_WIN_REWARD_COINS
                    winner.war_points = (winner.war_points or 0) + 3
                    loser.war_points = max(0, (loser.war_points or 0) - 1)

                ended.append({
                    "war_id": war.id,
                    "attacker_name": attacker.name if attacker else "Unknown",
                    "defender_name": defender.name if defender else "Unknown",
                    "attacker_score": war.attacker_score,
                    "defender_score": war.defender_score,
                    "winner_guild_id": war.winner_guild_id,
                })
    return ended


def get_active_war(guild_id: int) -> dict | None:
    with get_session() as session:
        war = session.query(GuildWar).filter(
            GuildWar.status == "active",
            (
                (GuildWar.attacker_guild_id == guild_id) |
                (GuildWar.defender_guild_id == guild_id)
            )
        ).first()
        if not war:
            return None
        attacker = session.get(Guild, war.attacker_guild_id)
        defender = session.get(Guild, war.defender_guild_id)
        return {
            "war_id": war.id,
            "attacker_id": war.attacker_guild_id,
            "defender_id": war.defender_guild_id,
            "attacker_name": attacker.name if attacker else "Unknown",
            "defender_name": defender.name if defender else "Unknown",
            "attacker_score": war.attacker_score,
            "defender_score": war.defender_score,
            "started_at": war.started_at,
            "remaining": max(0, WAR_DURATION - (int(time.time()) - war.started_at)),
        }


def get_war_leaderboard() -> list[dict]:
    with get_session() as session:
        guilds = session.query(Guild).order_by(Guild.war_points.desc()).limit(10).all()
        return [
            {"name": g.name, "emblem": g.emblem, "war_points": g.war_points or 0, "level": g.level}
            for g in guilds
        ]

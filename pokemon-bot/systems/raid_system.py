"""Raid Boss System — collaborative boss fight for all group players."""
from __future__ import annotations
import logging
import random
import time
from typing import Optional

from database.engine import get_session, get_setting
from database.models import RaidBoss, RaidParticipant

logger = logging.getLogger(__name__)

RAID_ATTACK_COOLDOWN = 30
MIN_BOSS_HP = 8000
MAX_BOSS_HP = 30000
MAX_DAMAGE_PER_HIT = 900
MIN_DAMAGE_PER_HIT = 50


def get_active_raid(chat_id: int) -> Optional[dict]:
    with get_session() as session:
        boss = session.query(RaidBoss).filter_by(chat_id=chat_id, status="active").first()
        if not boss:
            return None
        parts = list(session.query(RaidParticipant).filter_by(raid_id=boss.id).all())
        participant_count = len(parts)
        top_dmg = max((p.damage_dealt for p in parts), default=0)
        top_user = next((p for p in parts if p.damage_dealt == top_dmg), None)
        return {
            "id": boss.id,
            "chat_id": boss.chat_id,
            "pokemon_id": boss.pokemon_id,
            "pokemon_name": boss.pokemon_name,
            "rarity": boss.rarity,
            "max_hp": boss.max_hp,
            "current_hp": boss.current_hp,
            "types": boss.types.split(","),
            "sprite_url": boss.sprite_url,
            "hp_base": boss.hp_base,
            "atk_base": boss.atk_base,
            "def_base": boss.def_base,
            "status": boss.status,
            "started_at": boss.started_at,
            "message_id": boss.message_id,
            "boss_can_attack": boss.boss_can_attack,
            "participant_count": participant_count,
            "top_attacker": (top_user.first_name or top_user.username or "?") if top_user else None,
            "top_damage": top_dmg,
        }


def start_raid(chat_id: int, pokemon_data: dict, started_by: int, message_id: int | None = None) -> dict:
    boss_can_attack = get_setting("raid_boss_can_attack", "0") == "1"
    max_hp = random.randint(MIN_BOSS_HP, MAX_BOSS_HP)
    with get_session() as session:
        existing = session.query(RaidBoss).filter_by(chat_id=chat_id, status="active").first()
        if existing:
            existing.status = "expired"
        boss = RaidBoss(
            chat_id=chat_id,
            pokemon_id=pokemon_data["pokemon_id"],
            pokemon_name=pokemon_data["name"],
            rarity=pokemon_data.get("rarity", "legendary"),
            max_hp=max_hp,
            current_hp=max_hp,
            types=",".join(pokemon_data.get("types", ["normal"])),
            sprite_url=pokemon_data.get("display_sprite") or pokemon_data.get("sprite") or "",
            hp_base=pokemon_data.get("hp", 100),
            atk_base=pokemon_data.get("attack", 100),
            def_base=pokemon_data.get("defense", 80),
            started_by=started_by,
            boss_can_attack=boss_can_attack,
            message_id=message_id,
        )
        session.add(boss)
        session.flush()
        raid_id = boss.id
    return {
        "raid_id": raid_id,
        "max_hp": max_hp,
        "pokemon_name": pokemon_data["name"],
        "boss_can_attack": boss_can_attack,
    }


def update_raid_message_id(raid_id: int, message_id: int):
    with get_session() as session:
        boss = session.get(RaidBoss, raid_id)
        if boss:
            boss.message_id = message_id


def attack_raid_boss(
    chat_id: int, user_id: int, username: str, first_name: str, pokemon_atk: int
) -> tuple[bool, str, Optional[dict]]:
    """Attack the active raid boss. Returns (success, message, raid_data_if_defeated)."""
    with get_session() as session:
        boss = session.query(RaidBoss).filter_by(chat_id=chat_id, status="active").first()
        if not boss:
            return False, "❌ Tidak ada Raid Boss aktif di grup ini!", None

        now = int(time.time())
        participant = session.query(RaidParticipant).filter_by(
            raid_id=boss.id, user_id=user_id
        ).first()

        if participant:
            cooldown_remaining = RAID_ATTACK_COOLDOWN - (now - participant.last_attack)
            if cooldown_remaining > 0:
                return False, f"⏳ Cooldown serangan: *{cooldown_remaining}* detik lagi!", None

        damage = int(pokemon_atk * random.uniform(0.9, 1.6))
        damage = max(MIN_DAMAGE_PER_HIT, min(MAX_DAMAGE_PER_HIT, damage))

        boss.current_hp = max(0, boss.current_hp - damage)
        current_hp = boss.current_hp
        max_hp = boss.max_hp
        boss_name = boss.pokemon_name

        if participant:
            participant.damage_dealt += damage
            participant.last_attack = now
        else:
            participant = RaidParticipant(
                raid_id=boss.id, user_id=user_id,
                username=username, first_name=first_name,
                damage_dealt=damage, last_attack=now,
            )
            session.add(participant)

        is_defeated = current_hp <= 0
        if is_defeated:
            boss.status = "defeated"

        parts = list(session.query(RaidParticipant).filter_by(raid_id=boss.id).all())
        participant_count = len(parts)
        top_user = max(parts, key=lambda p: p.damage_dealt, default=None)
        top_name = (top_user.first_name or top_user.username or "?") if top_user else "?"
        top_dmg = top_user.damage_dealt if top_user else 0

        spawn_data = None
        if is_defeated:
            spawn_data = {
                "pokemon_id": boss.pokemon_id,
                "name": boss.pokemon_name,
                "rarity": boss.rarity,
                "hp": boss.hp_base,
                "attack": boss.atk_base,
                "defense": boss.def_base,
                "types": boss.types.split(","),
                "sprite_url": boss.sprite_url,
                "display_sprite": boss.sprite_url,
                "base_experience": 500,
                "is_shiny": False,
                "is_alpha": False,
            }
            rewards = _calculate_raid_rewards(parts)
            _apply_raid_rewards(session, rewards)

    hp_pct = int(current_hp / max_hp * 100) if max_hp > 0 else 0
    hp_bar_len = 16
    filled = int(hp_pct / 100 * hp_bar_len)
    hp_bar = "█" * filled + "░" * (hp_bar_len - filled)

    if not is_defeated:
        msg = (
            f"⚔️ Serangan mengenai *{boss_name}*!\n"
            f"💥 Damage: *{damage:,}*\n\n"
            f"❤️ HP Boss: *{current_hp:,}/{max_hp:,}* ({hp_pct}%)\n"
            f"`{hp_bar}`\n\n"
            f"👥 Peserta: *{participant_count}* trainer\n"
            f"🏆 Top: *{top_name}* ({top_dmg:,} dmg)\n\n"
            f"_HP Total Awal: {max_hp:,} (anti-cheat)_"
        )
    else:
        msg = (
            f"💥 *RAID BOSS DIKALAHKAN!*\n\n"
            f"⚔️ Pukulan terakhir dari *{first_name}*!\n"
            f"💀 *{boss_name}* telah dikalahkan!\n\n"
            f"👥 *{participant_count}* trainer ikut bertempur!\n"
            f"🏆 Top: *{top_name}* ({top_dmg:,} dmg)\n\n"
            f"🌿 *{boss_name}* muncul di grup — tangkap sekarang!"
        )
    return True, msg, spawn_data


def _calculate_raid_rewards(parts: list) -> list[dict]:
    total_dmg = sum(p.damage_dealt for p in parts) or 1
    rewards = []
    for p in parts:
        pct = p.damage_dealt / total_dmg
        coins = int(500 + pct * 2000)
        exp = int(200 + pct * 800)
        rewards.append({"user_id": p.user_id, "coins": coins, "exp": exp})
    return rewards


def _apply_raid_rewards(session, rewards: list[dict]):
    from database.models import User
    from systems.level_system import add_exp_and_coins
    for r in rewards:
        user = session.get(User, r["user_id"])
        if user:
            add_exp_and_coins(session, user, r["exp"], r["coins"])


def get_raid_leaderboard(chat_id: int) -> list[dict]:
    with get_session() as session:
        boss = session.query(RaidBoss).filter_by(chat_id=chat_id).order_by(
            RaidBoss.started_at.desc()
        ).first()
        if not boss:
            return []
        parts = session.query(RaidParticipant).filter_by(raid_id=boss.id).order_by(
            RaidParticipant.damage_dealt.desc()
        ).limit(10).all()
        return [
            {
                "user_id": p.user_id,
                "name": p.first_name or p.username or f"User {p.user_id}",
                "damage": p.damage_dealt,
            }
            for p in parts
        ]


def expire_old_raids():
    """Expire raids older than 4 hours."""
    cutoff = int(time.time()) - 4 * 3600
    with get_session() as session:
        old = session.query(RaidBoss).filter(
            RaidBoss.status == "active",
            RaidBoss.started_at < cutoff,
        ).all()
        for boss in old:
            boss.status = "expired"
            logger.info(f"Raid boss {boss.id} expired in chat {boss.chat_id}")

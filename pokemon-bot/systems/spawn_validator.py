"""Spawn validator: prevents duplicate spawn, ghost spawn, and desync."""
from __future__ import annotations
import time
import logging
from typing import Optional

from database.engine import get_session
from database.models import ActiveSpawn, PersonalSpawn

logger = logging.getLogger(__name__)

_spawn_lock_set: set[int] = set()


def acquire_spawn_lock(chat_id: int) -> bool:
    """Acquire lock to prevent duplicate spawn in same chat. Returns True if acquired."""
    if chat_id in _spawn_lock_set:
        return False
    _spawn_lock_set.add(chat_id)
    return True


def release_spawn_lock(chat_id: int):
    """Release spawn lock after spawn is complete."""
    _spawn_lock_set.discard(chat_id)


def has_active_spawn(chat_id: int) -> bool:
    """Check if there's a valid active spawn in chat."""
    with get_session() as session:
        spawn = session.query(ActiveSpawn).filter_by(chat_id=chat_id).first()
        if not spawn:
            return False
        from config import SPAWN_TIMEOUT_MINUTES
        age = int(time.time()) - spawn.spawned_at
        if age > SPAWN_TIMEOUT_MINUTES * 60:
            session.delete(spawn)
            return False
        return True


def has_active_personal_spawn(owner_id: int, chat_id: int) -> bool:
    """Check if user has active personal spawn in chat."""
    with get_session() as session:
        spawn = session.query(PersonalSpawn).filter_by(
            owner_id=owner_id, chat_id=chat_id, is_caught=False
        ).first()
        if not spawn:
            return False
        age = int(time.time()) - spawn.spawned_at
        if age > 180:
            session.delete(spawn)
            return False
        return True


def cleanup_expired_spawns():
    """Remove all expired spawns from DB."""
    from config import SPAWN_TIMEOUT_MINUTES
    now = int(time.time())
    group_timeout = SPAWN_TIMEOUT_MINUTES * 60
    personal_timeout = 180

    with get_session() as session:
        expired_group = session.query(ActiveSpawn).filter(
            ActiveSpawn.spawned_at < now - group_timeout
        ).all()
        for s in expired_group:
            session.delete(s)

        expired_personal = session.query(PersonalSpawn).filter(
            PersonalSpawn.spawned_at < now - personal_timeout,
            PersonalSpawn.is_caught == False
        ).all()
        for s in expired_personal:
            session.delete(s)


def recover_spawns_after_restart():
    """Clean up stale spawns that survived bot restart."""
    cleanup_expired_spawns()
    _spawn_lock_set.clear()
    logger.info("✅ Spawn validator: recovered after restart")

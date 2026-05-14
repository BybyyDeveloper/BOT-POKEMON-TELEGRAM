"""Safe database migration - adds new columns/tables without breaking existing data."""
from __future__ import annotations
import logging
from sqlalchemy import inspect, text
from database.engine import engine

logger = logging.getLogger(__name__)

_MIGRATIONS = [
    # Users — base columns that might be missing in old DBs
    ("users", "prestige", "INTEGER DEFAULT 0"),
    ("users", "stamina", "INTEGER DEFAULT 100"),
    ("users", "energy", "INTEGER DEFAULT 100"),
    ("users", "last_spawn_msg", "INTEGER DEFAULT 0"),
    ("users", "reputation", "INTEGER DEFAULT 0"),
    ("users", "title", "VARCHAR(64) DEFAULT 'Rookie Trainer'"),
    ("users", "badges", "TEXT DEFAULT '[]'"),
    ("users", "achievements", "TEXT DEFAULT '[]'"),
    ("users", "active_quest", "TEXT DEFAULT '{}'"),
    ("users", "quest_progress", "TEXT DEFAULT '{}'"),
    ("users", "weekly_quest", "TEXT DEFAULT '{}'"),
    ("users", "is_banned", "BOOLEAN DEFAULT 0"),
    ("users", "ban_reason", "VARCHAR(255) DEFAULT ''"),
    ("users", "last_guild_join", "INTEGER DEFAULT 0"),
    ("users", "last_guild_leave", "INTEGER DEFAULT 0"),
    ("users", "guild_role", "VARCHAR(20) DEFAULT 'member'"),
    ("users", "guild_contribution", "INTEGER DEFAULT 0"),
    ("users", "move_inventory", "TEXT DEFAULT '[]'"),
    # Pokemon
    ("pokemon", "active_moves", "TEXT DEFAULT '[]'"),
    ("pokemon", "base_spatk", "INTEGER DEFAULT 50"),
    ("pokemon", "base_spdef", "INTEGER DEFAULT 50"),
    ("pokemon", "base_spd", "INTEGER DEFAULT 50"),
    ("pokemon", "status_effect", "VARCHAR(20) DEFAULT NULL"),
    ("pokemon", "sprite_url", "TEXT DEFAULT ''"),
    # Battles
    ("battles", "challenger_atk_stage", "INTEGER DEFAULT 0"),
    ("battles", "challenger_def_stage", "INTEGER DEFAULT 0"),
    ("battles", "opponent_atk_stage", "INTEGER DEFAULT 0"),
    ("battles", "opponent_def_stage", "INTEGER DEFAULT 0"),
    ("battles", "weather_effect", "VARCHAR(20) DEFAULT 'none'"),
    # Guilds
    ("guilds", "min_level", "INTEGER DEFAULT 1"),
    ("guilds", "is_public", "BOOLEAN DEFAULT 1"),
    ("guilds", "total_wins", "INTEGER DEFAULT 0"),
    ("guilds", "war_points", "INTEGER DEFAULT 0"),
    ("guilds", "buff_exp", "REAL DEFAULT 1.0"),
    ("guilds", "buff_coin", "REAL DEFAULT 1.0"),
    ("guilds", "buff_catch", "REAL DEFAULT 1.0"),
    ("guilds", "buff_shiny", "REAL DEFAULT 1.0"),
    ("guilds", "notice", "TEXT DEFAULT ''"),
    ("guilds", "gems", "INTEGER DEFAULT 0"),
    # Active spawns
    ("active_spawns", "spawn_lock", "BOOLEAN DEFAULT 0"),
]


def run_migrations():
    """Run all safe ALTER TABLE migrations."""
    inspector = inspect(engine)
    existing_tables = inspector.get_table_names()

    with engine.connect() as conn:
        for table, column, col_def in _MIGRATIONS:
            if table not in existing_tables:
                continue
            existing_cols = [c["name"] for c in inspector.get_columns(table)]
            if column not in existing_cols:
                try:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}"))
                    conn.commit()
                    logger.info(f"✅ Migration: Added {table}.{column}")
                except Exception as e:
                    logger.warning(f"Migration skip {table}.{column}: {e}")

    # Create new tables
    from database.models import Base
    Base.metadata.create_all(bind=engine)
    logger.info("✅ All migrations applied.")

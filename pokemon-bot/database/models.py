from __future__ import annotations
import time
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, Text, BigInteger, ForeignKey, JSON, UniqueConstraint
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = Column(BigInteger, primary_key=True)
    username = Column(String(64), default="")
    first_name = Column(String(64), default="")
    level = Column(Integer, default=1)
    exp = Column(Integer, default=0)
    prestige = Column(Integer, default=0)
    coins = Column(Integer, default=500)
    gems = Column(Integer, default=10)
    stamina = Column(Integer, default=100)
    energy = Column(Integer, default=100)
    last_daily = Column(Integer, default=0)
    daily_streak = Column(Integer, default=0)
    last_catch = Column(Integer, default=0)
    last_battle = Column(Integer, default=0)
    last_spawn_msg = Column(Integer, default=0)
    last_guild_join = Column(Integer, default=0)
    last_guild_leave = Column(Integer, default=0)
    pokedex_count = Column(Integer, default=0)
    total_catches = Column(Integer, default=0)
    total_battles = Column(Integer, default=0)
    total_wins = Column(Integer, default=0)
    reputation = Column(Integer, default=0)
    title = Column(String(64), default="Rookie Trainer")
    badges = Column(Text, default="[]")
    achievements = Column(Text, default="[]")
    guild_id = Column(Integer, ForeignKey("guilds.id"), nullable=True)
    guild_role = Column(String(20), default="member")
    guild_contribution = Column(Integer, default=0)
    active_team = Column(Text, default="[]")
    inventory = Column(Text, default="{}")
    move_inventory = Column(Text, default="[]")
    registered_at = Column(Integer, default=lambda: int(time.time()))
    active_quest = Column(Text, default="{}")
    quest_progress = Column(Text, default="{}")
    weekly_quest = Column(Text, default="{}")
    is_banned = Column(Boolean, default=False)
    ban_reason = Column(String(255), default="")
    pokemon = relationship("Pokemon", back_populates="owner", lazy="dynamic")
    guild = relationship("Guild", back_populates="members", foreign_keys=[guild_id])


class Pokemon(Base):
    __tablename__ = "pokemon"
    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    pokemon_id = Column(Integer, nullable=False)
    name = Column(String(64), nullable=False)
    nickname = Column(String(64), nullable=True)
    rarity = Column(String(20), default="common")
    level = Column(Integer, default=1)
    exp = Column(Integer, default=0)
    iv_hp = Column(Integer, default=0)
    iv_atk = Column(Integer, default=0)
    iv_def = Column(Integer, default=0)
    iv_spatk = Column(Integer, default=0)
    iv_spdef = Column(Integer, default=0)
    iv_spd = Column(Integer, default=0)
    base_hp = Column(Integer, default=50)
    base_atk = Column(Integer, default=50)
    base_def = Column(Integer, default=50)
    base_spatk = Column(Integer, default=50)
    base_spdef = Column(Integer, default=50)
    base_spd = Column(Integer, default=50)
    current_hp = Column(Integer, default=100)
    max_hp = Column(Integer, default=100)
    nature = Column(String(20), default="hardy")
    gender = Column(String(10), default="male")
    is_shiny = Column(Boolean, default=False)
    is_alpha = Column(Boolean, default=False)
    is_favorite = Column(Boolean, default=False)
    is_locked = Column(Boolean, default=False)
    ability = Column(String(64), default="")
    types = Column(String(64), default="normal")
    moves = Column(Text, default="[]")
    active_moves = Column(Text, default="[]")
    held_item = Column(String(64), nullable=True)
    happiness = Column(Integer, default=70)
    status_effect = Column(String(20), nullable=True)
    caught_at = Column(Integer, default=lambda: int(time.time()))
    sprite_url = Column(Text, default="")
    owner = relationship("User", back_populates="pokemon")


class Guild(Base):
    __tablename__ = "guilds"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(64), unique=True)
    description = Column(Text, default="")
    leader_id = Column(BigInteger, nullable=False)
    level = Column(Integer, default=1)
    exp = Column(Integer, default=0)
    coins = Column(Integer, default=0)
    gems = Column(Integer, default=0)
    emblem = Column(String(10), default="🏰")
    created_at = Column(Integer, default=lambda: int(time.time()))
    max_members = Column(Integer, default=20)
    min_level = Column(Integer, default=1)
    is_public = Column(Boolean, default=True)
    win_streak = Column(Integer, default=0)
    total_battles = Column(Integer, default=0)
    total_wins = Column(Integer, default=0)
    war_points = Column(Integer, default=0)
    buff_exp = Column(Float, default=1.0)
    buff_coin = Column(Float, default=1.0)
    buff_catch = Column(Float, default=1.0)
    buff_shiny = Column(Float, default=1.0)
    notice = Column(Text, default="")
    members = relationship("User", back_populates="guild", foreign_keys=[User.guild_id])
    logs = relationship("GuildLog", back_populates="guild", lazy="dynamic")


class GuildLog(Base):
    __tablename__ = "guild_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    guild_id = Column(Integer, ForeignKey("guilds.id"), nullable=False)
    user_id = Column(BigInteger, nullable=True)
    username = Column(String(64), default="")
    action = Column(String(64), nullable=False)
    detail = Column(Text, default="")
    timestamp = Column(Integer, default=lambda: int(time.time()))
    guild = relationship("Guild", back_populates="logs")


class GuildWar(Base):
    __tablename__ = "guild_wars"
    id = Column(Integer, primary_key=True, autoincrement=True)
    attacker_guild_id = Column(Integer, ForeignKey("guilds.id"), nullable=False)
    defender_guild_id = Column(Integer, ForeignKey("guilds.id"), nullable=False)
    attacker_score = Column(Integer, default=0)
    defender_score = Column(Integer, default=0)
    status = Column(String(20), default="pending")
    started_at = Column(Integer, default=lambda: int(time.time()))
    ended_at = Column(Integer, nullable=True)
    winner_guild_id = Column(Integer, nullable=True)
    reward_coins = Column(Integer, default=1000)


class GuildContribution(Base):
    __tablename__ = "guild_contributions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    guild_id = Column(Integer, ForeignKey("guilds.id"), nullable=False)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    coins_donated = Column(Integer, default=0)
    gems_donated = Column(Integer, default=0)
    total_score = Column(Integer, default=0)
    last_donation = Column(Integer, default=0)


class ActiveSpawn(Base):
    __tablename__ = "active_spawns"
    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(BigInteger, nullable=False, unique=True)
    pokemon_id = Column(Integer, nullable=False)
    pokemon_name = Column(String(64), nullable=False)
    rarity = Column(String(20), default="common")
    is_shiny = Column(Boolean, default=False)
    is_alpha = Column(Boolean, default=False)
    hp = Column(Integer, default=50)
    attack = Column(Integer, default=50)
    defense = Column(Integer, default=50)
    types = Column(String(64), default="normal")
    sprite_url = Column(Text, default="")
    base_experience = Column(Integer, default=50)
    spawned_at = Column(Integer, default=lambda: int(time.time()))
    message_id = Column(Integer, nullable=True)
    spawn_lock = Column(Boolean, default=False)


class PersonalSpawn(Base):
    __tablename__ = "personal_spawns"
    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    chat_id = Column(BigInteger, nullable=False)
    message_id = Column(Integer, nullable=True)
    pokemon_id = Column(Integer, nullable=False)
    pokemon_name = Column(String(64), nullable=False)
    rarity = Column(String(20), default="common")
    is_shiny = Column(Boolean, default=False)
    is_alpha = Column(Boolean, default=False)
    hp = Column(Integer, default=50)
    attack = Column(Integer, default=50)
    defense = Column(Integer, default=50)
    types = Column(String(64), default="normal")
    sprite_url = Column(Text, default="")
    base_experience = Column(Integer, default=50)
    ball_used = Column(String(20), default="pokeball")
    spawned_at = Column(Integer, default=lambda: int(time.time()))
    is_caught = Column(Boolean, default=False)


class Battle(Base):
    __tablename__ = "battles"
    id = Column(Integer, primary_key=True, autoincrement=True)
    challenger_id = Column(BigInteger, nullable=False)
    opponent_id = Column(BigInteger, nullable=True)
    challenger_pokemon_id = Column(Integer, nullable=True)
    opponent_pokemon_id = Column(Integer, nullable=True)
    challenger_hp = Column(Integer, default=0)
    opponent_hp = Column(Integer, default=0)
    challenger_max_hp = Column(Integer, default=0)
    opponent_max_hp = Column(Integer, default=0)
    turn = Column(Integer, default=1)
    status = Column(String(20), default="active")
    battle_type = Column(String(20), default="wild")
    chat_id = Column(BigInteger, nullable=True)
    message_id = Column(Integer, nullable=True)
    wild_pokemon_data = Column(Text, default="{}")
    started_at = Column(Integer, default=lambda: int(time.time()))
    winner_id = Column(BigInteger, nullable=True)
    challenger_status = Column(String(20), nullable=True)
    opponent_status = Column(String(20), nullable=True)
    challenger_atk_stage = Column(Integer, default=0)
    challenger_def_stage = Column(Integer, default=0)
    opponent_atk_stage = Column(Integer, default=0)
    opponent_def_stage = Column(Integer, default=0)
    weather_effect = Column(String(20), default="none")


class MoveData(Base):
    __tablename__ = "move_data"
    id = Column(Integer, primary_key=True)
    name = Column(String(64), nullable=False, unique=True)
    type_ = Column(String(20), default="normal")
    power = Column(Integer, default=0)
    accuracy = Column(Integer, default=100)
    pp = Column(Integer, default=20)
    damage_class = Column(String(20), default="physical")
    effect = Column(Text, default="")
    effect_chance = Column(Integer, default=0)
    priority = Column(Integer, default=0)
    cached_at = Column(Integer, default=lambda: int(time.time()))


class LearnedMove(Base):
    __tablename__ = "learned_moves"
    id = Column(Integer, primary_key=True, autoincrement=True)
    pokemon_db_id = Column(Integer, ForeignKey("pokemon.id"), nullable=False)
    move_name = Column(String(64), nullable=False)
    current_pp = Column(Integer, default=20)
    max_pp = Column(Integer, default=20)
    slot = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    __table_args__ = (UniqueConstraint("pokemon_db_id", "move_name"),)


class Marketplace(Base):
    __tablename__ = "marketplace"
    id = Column(Integer, primary_key=True, autoincrement=True)
    seller_id = Column(BigInteger, nullable=False)
    pokemon_id = Column(Integer, ForeignKey("pokemon.id"), nullable=False)
    price = Column(Integer, nullable=False)
    listed_at = Column(Integer, default=lambda: int(time.time()))
    is_active = Column(Boolean, default=True)


class Achievement(Base):
    __tablename__ = "achievements"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    achievement_key = Column(String(64), nullable=False)
    unlocked_at = Column(Integer, default=lambda: int(time.time()))


class EconomyLog(Base):
    __tablename__ = "economy_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, nullable=False)
    action = Column(String(64), nullable=False)
    amount = Column(Integer, default=0)
    currency = Column(String(10), default="coins")
    timestamp = Column(Integer, default=lambda: int(time.time()))


class RegisteredGroup(Base):
    __tablename__ = "registered_groups"
    chat_id = Column(BigInteger, primary_key=True)
    chat_title = Column(String(128), default="")
    registered_at = Column(Integer, default=lambda: int(time.time()))
    spawn_enabled = Column(Boolean, default=True)
    last_spawn = Column(Integer, default=0)


class BotSettings(Base):
    __tablename__ = "bot_settings"
    key = Column(String(64), primary_key=True)
    value = Column(String(256), default="")


class RaidBoss(Base):
    __tablename__ = "raid_bosses"
    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(BigInteger, nullable=False)
    pokemon_id = Column(Integer, nullable=False)
    pokemon_name = Column(String(64), nullable=False)
    rarity = Column(String(20), default="legendary")
    max_hp = Column(Integer, nullable=False)
    current_hp = Column(Integer, nullable=False)
    types = Column(String(64), default="normal")
    sprite_url = Column(Text, default="")
    hp_base = Column(Integer, default=100)
    atk_base = Column(Integer, default=100)
    def_base = Column(Integer, default=80)
    status = Column(String(20), default="active")
    started_at = Column(Integer, default=lambda: int(time.time()))
    message_id = Column(Integer, nullable=True)
    started_by = Column(BigInteger, nullable=True)
    boss_can_attack = Column(Boolean, default=False)
    participants = relationship("RaidParticipant", back_populates="raid", lazy="dynamic")


class RaidParticipant(Base):
    __tablename__ = "raid_participants"
    id = Column(Integer, primary_key=True, autoincrement=True)
    raid_id = Column(Integer, ForeignKey("raid_bosses.id"), nullable=False)
    user_id = Column(BigInteger, nullable=False)
    username = Column(String(64), default="")
    first_name = Column(String(64), default="")
    damage_dealt = Column(Integer, default=0)
    last_attack = Column(Integer, default=0)
    raid = relationship("RaidBoss", back_populates="participants")

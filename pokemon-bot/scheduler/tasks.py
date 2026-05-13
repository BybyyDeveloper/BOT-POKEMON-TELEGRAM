from __future__ import annotations
import logging
import time
from telegram import Bot
from telegram.error import TelegramError

from services.pokemon_service import spawn_pokemon
from systems.spawn_system import (
    save_spawn, get_all_active_groups, update_group_last_spawn,
    get_active_spawn, remove_spawn, format_spawn_message
)
from systems.weather_system import rotate_weather, get_weather_emoji
from database.engine import get_session
from database.models import ActiveSpawn, RegisteredGroup, PersonalSpawn
from config import SPAWN_TIMEOUT_MINUTES, RARITY_EMOJI

logger = logging.getLogger(__name__)


async def do_spawn_in_chat(bot: Bot, chat_id: int, rarity: str | None = None):
    from systems.spawn_validator import acquire_spawn_lock, release_spawn_lock, has_active_spawn
    if has_active_spawn(chat_id):
        return
    if not acquire_spawn_lock(chat_id):
        return

    try:
        from systems.event_system import get_event_spawn_rarity
        if rarity is None:
            rarity = get_event_spawn_rarity()

        pokemon = spawn_pokemon(rarity)
        if not pokemon:
            logger.warning(f"Failed to spawn pokemon in {chat_id}")
            return

        caption = format_spawn_message(pokemon)
        sprite_url = pokemon.get("display_sprite") or pokemon.get("sprite")
        sent_message = None

        if sprite_url:
            try:
                sent = await bot.send_photo(
                    chat_id=chat_id,
                    photo=sprite_url,
                    caption=caption,
                    parse_mode="Markdown",
                )
                sent_message = sent
            except TelegramError as e:
                logger.warning(f"Photo send failed for {chat_id}: {e}")

        if not sent_message:
            try:
                sent_message = await bot.send_message(
                    chat_id=chat_id,
                    text=caption,
                    parse_mode="Markdown",
                )
            except TelegramError as e:
                logger.warning(f"Text send failed for {chat_id}: {e}")
                return

        message_id = sent_message.message_id if sent_message else None
        save_spawn(chat_id, pokemon, message_id)
        update_group_last_spawn(chat_id)

        if message_id:
            try:
                await bot.pin_chat_message(
                    chat_id=chat_id,
                    message_id=message_id,
                    disable_notification=True,
                )
            except Exception:
                pass

        logger.info(f"Spawned {pokemon['name']} ({pokemon['rarity']}) in chat {chat_id}")
    finally:
        release_spawn_lock(chat_id)


async def run_spawn_cycle(bot: Bot):
    group_ids = get_all_active_groups()
    if not group_ids:
        logger.info("No registered groups for spawn.")
        return
    for chat_id in group_ids:
        try:
            await do_spawn_in_chat(bot, chat_id)
        except Exception as e:
            logger.error(f"Spawn error in {chat_id}: {e}", exc_info=True)


async def run_timeout_cleanup(bot: Bot):
    now = int(time.time())
    timeout_sec = SPAWN_TIMEOUT_MINUTES * 60
    with get_session() as session:
        expired = session.query(ActiveSpawn).filter(
            ActiveSpawn.spawned_at < now - timeout_sec
        ).all()
        for spawn in expired:
            chat_id = spawn.chat_id
            msg_id = spawn.message_id
            name = spawn.pokemon_name
            session.delete(spawn)

            if msg_id:
                try:
                    await bot.unpin_chat_message(chat_id=chat_id, message_id=msg_id)
                except Exception:
                    pass

            try:
                if msg_id:
                    await bot.edit_message_caption(
                        chat_id=chat_id,
                        message_id=msg_id,
                        caption=f"💨 *{name}* kabur sebelum tertangkap!",
                        parse_mode="Markdown",
                    )
                else:
                    await bot.send_message(
                        chat_id=chat_id,
                        text=f"💨 *{name}* kabur sebelum tertangkap!",
                        parse_mode="Markdown",
                    )
            except Exception:
                try:
                    await bot.send_message(
                        chat_id=chat_id,
                        text=f"💨 *{name}* kabur sebelum tertangkap!",
                        parse_mode="Markdown",
                    )
                except Exception:
                    pass
            logger.info(f"Timeout: {name} fled from {chat_id}")


async def run_personal_spawn_cleanup(bot: Bot):
    """Remove expired personal spawns (3 minute timeout)."""
    now = int(time.time())
    personal_timeout = 180
    with get_session() as session:
        expired = session.query(PersonalSpawn).filter(
            PersonalSpawn.spawned_at < now - personal_timeout,
            PersonalSpawn.is_caught == False,
        ).all()
        for spawn in expired:
            chat_id = spawn.chat_id
            msg_id = spawn.message_id
            name = spawn.pokemon_name
            session.delete(spawn)
            try:
                if msg_id:
                    await bot.edit_message_caption(
                        chat_id=chat_id,
                        message_id=msg_id,
                        caption=f"💨 Pokemon pribadimu *{name}* kabur!\n_Ball hangus._",
                        parse_mode="Markdown",
                    )
                else:
                    await bot.send_message(
                        chat_id=chat_id,
                        text=f"💨 Pokemon pribadimu *{name}* kabur!\n_Ball hangus._",
                        parse_mode="Markdown",
                    )
            except Exception:
                pass
            logger.info(f"Personal spawn timeout: {name} in {chat_id}")


async def run_guild_war_check(bot: Bot):
    """Check for expired guild wars and announce results."""
    from systems.guild_war_system import check_and_end_wars
    ended_wars = check_and_end_wars()
    for war in ended_wars:
        logger.info(
            f"War ended: {war['attacker_name']} ({war['attacker_score']}) vs "
            f"{war['defender_name']} ({war['defender_score']}) — "
            f"Winner: {war['winner_guild_id']}"
        )


async def run_weather_rotation(bot: Bot):
    new_weather = rotate_weather()
    emoji = get_weather_emoji()
    logger.info(f"Weather rotated to: {new_weather}")

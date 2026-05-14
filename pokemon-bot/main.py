from __future__ import annotations
import logging
import os
import sys

from telegram import Update, BotCommand
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ChatMemberHandler,
    filters,
    ContextTypes,
)

from config import TOKEN
from database.engine import init_db
from handlers.start import start_handler, info_handler
from handlers.profile import profile_handler, stats_handler
from handlers.catch_detect import message_catch_handler, hint_handler
from handlers.mypokemon import (
    mypokemon_handler, pokemon_detail_handler,
    evolve_callback, collection_sort_callback,
)
from handlers.battle import (
    battle_handler, battle_callback, heal_handler,
    setbattle_handler, pvp_callback,
)
from handlers.daily import daily_handler, quest_handler, claim_handler
from handlers.shop import shop_handler, buy_handler, sell_handler, inventory_handler
from handlers.leaderboard import leaderboard_handler
from handlers.guild import (
    guild_handler, guild_create_handler, guild_join_handler,
    guild_leave_handler, guild_list_handler, guild_callback,
    guild_donate_handler, guild_kick_handler, guild_promote_handler,
    guild_demote_handler, guild_transfer_handler,
)
from handlers.guild_war import (
    guildwar_handler, guildwarscore_handler, guildwarrank_handler,
)
from handlers.personal_spawn import (
    spawn_pokeball_handler, spawn_greatball_handler,
    spawn_ultraball_handler, spawn_masterball_handler,
)
from handlers.move_handler import (
    moves_handler, setmove_handler, forgetmove_handler,
    setmove_callback,
)
from handlers.tm_handler import tmshop_handler, usetm_handler, tm_buy_callback
from handlers.rename import rename_handler, favorite_handler, release_handler
from handlers.menu import menu_handler, menu_callback
from handlers.admin import (
    admin_handler, ban_handler, unban_handler, give_handler,
    broadcast_handler, global_stats_handler, admin_spawn_handler,
)
from handlers.owner import (
    give_pokemon, give_random_pokemon, take_pokemon, edit_pokemon, reset_pokemon,
    ow_give, ow_give_item, ow_give_all, ow_set_coin,
    ow_spawn, ow_spawn_all, ow_clear_spawn, set_spawn_rate,
    ow_event, ow_stop_event, event_list, event_status,
    ow_ban, ow_unban, ow_wipe, set_level, set_admin, remove_admin,
    ow_broadcast, ow_announce, maintenance_handler,
    set_shiny_rate, set_alpha_rate,
    ow_stats, ow_logs, ow_user_info,
    set_battle_difficulty,
    set_heal_cost,
    set_guild_cost,
    set_tm_price,
    ow_raid_start, ow_raid_stop, ow_raid_toggle_attack,
)
from handlers.raid_boss import raidattack_handler, raidstatus_handler, raidrank_handler
from handlers.owner_panel import (
    owner_panel_command, owner_panel_callback, owner_waiting_handler,
)
from handlers.group_events import bot_chat_member_handler

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/bot.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)
os.makedirs("logs", exist_ok=True)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error("Exception while handling update:", exc_info=context.error)
    if isinstance(update, Update) and update.message:
        try:
            await update.message.reply_text("⚠️ Terjadi kesalahan internal. Coba lagi nanti.")
        except Exception:
            pass


async def post_init(application: Application):
    from systems.shop_config import apply_price_overrides
    apply_price_overrides()

    from database.migration import run_migrations
    run_migrations()

    from systems.spawn_validator import recover_spawns_after_restart
    recover_spawns_after_restart()

    player_commands = [
        BotCommand("start",             "Mulai / registrasi"),
        BotCommand("menu",              "Menu utama interaktif"),
        BotCommand("profile",           "Profil trainer"),
        BotCommand("mypokemon",         "Koleksi Pokemon kamu"),
        BotCommand("pokemon",           "Detail Pokemon (nomor)"),
        BotCommand("setbattle",         "Pilih Pokemon untuk battle"),
        BotCommand("battle",            "Battle lawan Pokemon liar"),
        BotCommand("heal",              "Pulihkan Pokemon (50💰)"),
        BotCommand("moves",             "Lihat move Pokemon"),
        BotCommand("setmove",           "Atur move slot Pokemon"),
        BotCommand("forgetmove",        "Lupakan move Pokemon"),
        BotCommand("tmshop",            "Toko TM (Technical Machine)"),
        BotCommand("usetm",             "Gunakan TM pada Pokemon"),
        BotCommand("daily",             "Hadiah harian"),
        BotCommand("quest",             "Quest aktif"),
        BotCommand("claim",             "Claim reward quest"),
        BotCommand("shop",              "Toko item"),
        BotCommand("buy",               "Beli item"),
        BotCommand("inventory",         "Cek inventori"),
        BotCommand("leaderboard",       "Papan peringkat"),
        BotCommand("hint",              "Hint pokemon yang spawn"),
        BotCommand("spawnpokeball",     "Spawn Pokemon dengan Pokeball"),
        BotCommand("spawngreatball",    "Spawn Pokemon dengan Great Ball"),
        BotCommand("spawnultraball",    "Spawn Pokemon dengan Ultra Ball"),
        BotCommand("spawnmasterball",   "Spawn Pokemon dengan Master Ball"),
        BotCommand("guild",             "Info guild kamu"),
        BotCommand("guildcreate",       "Buat guild baru"),
        BotCommand("guildjoin",         "Bergabung ke guild"),
        BotCommand("guildleave",        "Keluar dari guild"),
        BotCommand("guildlist",         "Daftar semua guild"),
        BotCommand("guilddonate",       "Donasi ke guild"),
        BotCommand("guildkick",         "Kick member guild"),
        BotCommand("guildpromote",      "Promote member guild"),
        BotCommand("guilddemote",       "Demote member guild"),
        BotCommand("guildwar",          "Deklarasi/lihat guild war"),
        BotCommand("guildwarscore",     "Skor guild war aktif"),
        BotCommand("guildwarrank",      "Ranking guild war"),
        BotCommand("eventstatus",       "Status event aktif"),
        BotCommand("renamepokemon",     "Ganti nama Pokemon"),
        BotCommand("favorite",          "Tandai Pokemon favorit"),
        BotCommand("release",           "Lepaskan Pokemon"),
    ]
    await application.bot.set_my_commands(player_commands)
    logger.info("✅ Bot commands registered.")


# ── Scheduler callbacks ──────────────────────────────────────────────────────

async def spawn_job(context: ContextTypes.DEFAULT_TYPE):
    from scheduler.tasks import run_spawn_cycle
    await run_spawn_cycle(context.bot)


async def timeout_job(context: ContextTypes.DEFAULT_TYPE):
    from scheduler.tasks import run_timeout_cleanup
    await run_timeout_cleanup(context.bot)


async def weather_job(context: ContextTypes.DEFAULT_TYPE):
    from scheduler.tasks import run_weather_rotation
    await run_weather_rotation(context.bot)


async def event_check_job(context: ContextTypes.DEFAULT_TYPE):
    from systems.event_system import get_active_event
    get_active_event()


async def personal_spawn_timeout_job(context: ContextTypes.DEFAULT_TYPE):
    from scheduler.tasks import run_personal_spawn_cleanup
    await run_personal_spawn_cleanup(context.bot)


async def guild_war_check_job(context: ContextTypes.DEFAULT_TYPE):
    from scheduler.tasks import run_guild_war_check
    await run_guild_war_check(context.bot)


async def raid_expire_job(context: ContextTypes.DEFAULT_TYPE):
    from systems.raid_system import expire_old_raids
    expire_old_raids()


# ── Maintenance guard ───────────────────────────────────────────────────────

async def maintenance_guard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    import config as cfg
    from handlers.owner_panel import is_owner
    if not cfg.MAINTENANCE_MODE:
        return
    user = update.effective_user
    if user and is_owner(user.id):
        return
    if update.message:
        await update.message.reply_text(
            "🔧 *Bot sedang maintenance.*\n_Coba lagi beberapa saat lagi._",
            parse_mode="Markdown"
        )
        raise Exception("maintenance")


# ── Owner waiting-state message interceptor ─────────────────────────────────

async def owner_waiting_interceptor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """High-priority handler: intercepts text messages when owner is in a waiting state."""
    consumed = await owner_waiting_handler(update, context)
    if consumed:
        return
    from handlers.personal_spawn import handle_personal_catch
    caught = await handle_personal_catch(update, context)
    if not caught:
        await message_catch_handler(update, context)


def main():
    if not TOKEN:
        logger.error("❌ TELEGRAM_BOT_TOKEN tidak ditemukan!")
        sys.exit(1)

    init_db()

    from database.engine import get_setting
    import config as _cfg
    saved_interval = get_setting("spawn_interval", "")
    if saved_interval:
        try:
            _cfg.SPAWN_INTERVAL_MINUTES = int(saved_interval)
            logger.info(f"✅ Spawn interval loaded from DB: {_cfg.SPAWN_INTERVAL_MINUTES} menit")
        except ValueError:
            pass

    app = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_error_handler(error_handler)

    app.add_handler(ChatMemberHandler(bot_chat_member_handler, ChatMemberHandler.MY_CHAT_MEMBER))

    # ── Owner Panel ──────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("owner",      owner_panel_command), group=0)
    app.add_handler(CommandHandler("ownerpanel", owner_panel_command), group=0)
    app.add_handler(CallbackQueryHandler(owner_panel_callback, pattern=r"^owp_"), group=0)

    # ── Core ─────────────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("start",         start_handler))
    app.add_handler(CommandHandler("info",          info_handler))
    app.add_handler(CommandHandler("menu",          menu_handler))
    app.add_handler(CommandHandler("profile",       profile_handler))
    app.add_handler(CommandHandler("stats",         stats_handler))
    app.add_handler(CallbackQueryHandler(menu_callback, pattern=r"^menu_"))

    # ── Pokemon management ───────────────────────────────────────────────────
    app.add_handler(CommandHandler("mypokemon",     mypokemon_handler))
    app.add_handler(CommandHandler("pokemon",       pokemon_detail_handler))
    app.add_handler(CommandHandler("renamepokemon", rename_handler))
    app.add_handler(CommandHandler("favorite",      favorite_handler))
    app.add_handler(CommandHandler("release",       release_handler))
    app.add_handler(CallbackQueryHandler(evolve_callback,          pattern=r"^evolve_"))
    app.add_handler(CallbackQueryHandler(collection_sort_callback, pattern=r"^col_"))

    # ── Battle ───────────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("setbattle",     setbattle_handler))
    app.add_handler(CommandHandler("battle",        battle_handler))
    app.add_handler(CommandHandler("heal",          heal_handler))
    app.add_handler(CallbackQueryHandler(battle_callback, pattern=r"^battle_"))
    app.add_handler(CallbackQueryHandler(pvp_callback,    pattern=r"^pvp_|^pvpb_"))

    # ── Move System ──────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("moves",         moves_handler))
    app.add_handler(CommandHandler("setmove",       setmove_handler))
    app.add_handler(CommandHandler("forgetmove",    forgetmove_handler))
    app.add_handler(CallbackQueryHandler(setmove_callback, pattern=r"^setmove_"))

    # ── TM System ────────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("tmshop",        tmshop_handler))
    app.add_handler(CommandHandler("usetm",         usetm_handler))
    app.add_handler(CallbackQueryHandler(tm_buy_callback, pattern=r"^tm_buy_"))

    # ── Personal Spawn ───────────────────────────────────────────────────────
    app.add_handler(CommandHandler("spawnpokeball",   spawn_pokeball_handler))
    app.add_handler(CommandHandler("spawngreatball",  spawn_greatball_handler))
    app.add_handler(CommandHandler("spawnultraball",  spawn_ultraball_handler))
    app.add_handler(CommandHandler("spawnmasterball", spawn_masterball_handler))

    # ── Daily / Quest ────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("daily",         daily_handler))
    app.add_handler(CommandHandler("quest",         quest_handler))
    app.add_handler(CommandHandler("claim",         claim_handler))

    # ── Economy ──────────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("shop",          shop_handler))
    app.add_handler(CommandHandler("buy",           buy_handler))
    app.add_handler(CommandHandler("sell",          sell_handler))
    app.add_handler(CommandHandler("inventory",     inventory_handler))

    # ── Social ───────────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("leaderboard",   leaderboard_handler))

    # ── Events ───────────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("eventstatus",   event_status))
    app.add_handler(CommandHandler("eventlist",     event_list))

    # ── Guild ────────────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("guild",         guild_handler))
    app.add_handler(CommandHandler("guildcreate",   guild_create_handler))
    app.add_handler(CommandHandler("guildjoin",     guild_join_handler))
    app.add_handler(CommandHandler("guildleave",    guild_leave_handler))
    app.add_handler(CommandHandler("guildlist",     guild_list_handler))
    app.add_handler(CommandHandler("guilddonate",   guild_donate_handler))
    app.add_handler(CommandHandler("guildkick",     guild_kick_handler))
    app.add_handler(CommandHandler("guildpromote",  guild_promote_handler))
    app.add_handler(CommandHandler("guilddemote",   guild_demote_handler))
    app.add_handler(CommandHandler("guildtransfer", guild_transfer_handler))
    app.add_handler(CallbackQueryHandler(guild_callback, pattern=r"^guild_"))

    # ── Guild War ────────────────────────────────────────────────────────────
    app.add_handler(CommandHandler("guildwar",      guildwar_handler))
    app.add_handler(CommandHandler("guildwarscore", guildwarscore_handler))
    app.add_handler(CommandHandler("guildwarrank",  guildwarrank_handler))

    # ── Spawn detect + hint ──────────────────────────────────────────────────
    app.add_handler(CommandHandler("hint",          hint_handler))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS,
        owner_waiting_interceptor,
    ))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,
        owner_waiting_handler,
    ))

    # ── Admin commands ───────────────────────────────────────────────────────
    app.add_handler(CommandHandler("admin",         admin_handler))
    app.add_handler(CommandHandler("ban",           ban_handler))
    app.add_handler(CommandHandler("unban",         unban_handler))
    app.add_handler(CommandHandler("give",          give_handler))
    app.add_handler(CommandHandler("broadcast",     broadcast_handler))
    app.add_handler(CommandHandler("stats_global",  global_stats_handler))
    app.add_handler(CommandHandler("spawn_force",   admin_spawn_handler))

    # ── Owner commands ───────────────────────────────────────────────────────
    app.add_handler(CommandHandler("givepokemon",       give_pokemon))
    app.add_handler(CommandHandler("giverandompokemon", give_random_pokemon))
    app.add_handler(CommandHandler("takepokemon",       take_pokemon))
    app.add_handler(CommandHandler("editpokemon",       edit_pokemon))
    app.add_handler(CommandHandler("resetpokemon",      reset_pokemon))
    app.add_handler(CommandHandler("owgive",            ow_give))
    app.add_handler(CommandHandler("owgiveitem",        ow_give_item))
    app.add_handler(CommandHandler("owgiveall",         ow_give_all))
    app.add_handler(CommandHandler("owsetcoin",         ow_set_coin))
    app.add_handler(CommandHandler("owspawn",           ow_spawn))
    app.add_handler(CommandHandler("owspawnall",        ow_spawn_all))
    app.add_handler(CommandHandler("owclearspawn",      ow_clear_spawn))
    app.add_handler(CommandHandler("setspawnrate",      set_spawn_rate))
    app.add_handler(CommandHandler("setbattledifficulty", set_battle_difficulty))
    app.add_handler(CommandHandler("sethealcost",       set_heal_cost))
    app.add_handler(CommandHandler("setguildcost",      set_guild_cost))
    app.add_handler(CommandHandler("owevent",           ow_event))
    app.add_handler(CommandHandler("owstop",            ow_stop_event))
    app.add_handler(CommandHandler("owban",             ow_ban))
    app.add_handler(CommandHandler("owunban",           ow_unban))
    app.add_handler(CommandHandler("owwipe",            ow_wipe))
    app.add_handler(CommandHandler("setlevel",          set_level))
    app.add_handler(CommandHandler("setadmin",          set_admin))
    app.add_handler(CommandHandler("removeadmin",       remove_admin))
    app.add_handler(CommandHandler("owbroadcast",       ow_broadcast))
    app.add_handler(CommandHandler("owannounce",        ow_announce))
    app.add_handler(CommandHandler("maintenance",       maintenance_handler))
    app.add_handler(CommandHandler("setshinyrate",      set_shiny_rate))
    app.add_handler(CommandHandler("setalpha",          set_alpha_rate))
    app.add_handler(CommandHandler("owstats",           ow_stats))
    app.add_handler(CommandHandler("owlogs",            ow_logs))
    app.add_handler(CommandHandler("owuserinfo",        ow_user_info))
    app.add_handler(CommandHandler("settmprice",        set_tm_price))

    # ── Raid Boss commands ────────────────────────────────────────────────────
    app.add_handler(CommandHandler("raidattack",    raidattack_handler))
    app.add_handler(CommandHandler("raidstatus",    raidstatus_handler))
    app.add_handler(CommandHandler("raidrank",      raidrank_handler))
    app.add_handler(CommandHandler("owraidstart",   ow_raid_start))
    app.add_handler(CommandHandler("owraidstop",    ow_raid_stop))
    app.add_handler(CommandHandler("owraidtoggle",  ow_raid_toggle_attack))

    # ── Scheduler ────────────────────────────────────────────────────────────
    jq = app.job_queue
    if jq:
        import config as _spawn_cfg
        jq.run_repeating(spawn_job,                  interval=_spawn_cfg.SPAWN_INTERVAL_MINUTES * 60, first=30,  name="spawn_job")
        jq.run_repeating(timeout_job,                interval=60,   first=60,   name="timeout_job")
        jq.run_repeating(weather_job,                interval=7200, first=10,   name="weather_job")
        jq.run_repeating(event_check_job,            interval=60,   first=30,   name="event_check_job")
        jq.run_repeating(personal_spawn_timeout_job, interval=30,   first=30,   name="personal_spawn_timeout_job")
        jq.run_repeating(guild_war_check_job,        interval=3600, first=300,  name="guild_war_check_job")
        jq.run_repeating(raid_expire_job,            interval=3600, first=600,  name="raid_expire_job")
        logger.info(f"✅ Scheduler jobs registered. Spawn interval: {_spawn_cfg.SPAWN_INTERVAL_MINUTES} menit")
    else:
        logger.warning("⚠️ JobQueue tidak tersedia.")

    logger.info("🚀 Pokemon RPG Bot berjalan...")
    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
    )


if __name__ == "__main__":
    main()

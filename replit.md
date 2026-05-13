# Pokemon RPG Telegram Bot

Bot RPG Pokemon berbasis Telegram dengan battle system nyata, move system dari PokeAPI, guild modern, personal spawn system, dan TM system.

## Run & Operate

- `cd pokemon-bot && python main.py` — jalankan bot (workflow: "Pokemon Bot")
- Bot token dan owner ID ada di `pokemon-bot/.env`
- Database: `pokemon-bot/pokemon_rpg.db` (SQLite)

## Stack

- Python 3.11
- python-telegram-bot 21.3
- SQLAlchemy 2.0 + SQLite
- APScheduler (job scheduler)
- PokeAPI (data Pokemon & move)
- Modular architecture: handlers/ + systems/ + database/ + scheduler/

## Where things live

```
pokemon-bot/
├── main.py                    # Entry point, registrasi semua handler
├── config.py                  # Token, konstanta, SHOP_ITEMS, TYPE_CHART
├── database/
│   ├── engine.py              # SQLAlchemy engine, session helper
│   ├── models.py              # Semua tabel DB (User, Pokemon, Guild, dll)
│   └── migration.py           # Safe ALTER TABLE migration (auto-run saat startup)
├── systems/
│   ├── battle_engine.py       # Real Pokemon damage formula, status, weather, AI
│   ├── battle_system.py       # Legacy battle system (masih dipakai PvP)
│   ├── move_system.py         # Move system: learn, set, forget, TM
│   ├── api_cache.py           # PokeAPI cache + TM_MOVES config
│   ├── guild_system.py        # Guild ranks, contributions, leveling, buffs, logs
│   ├── guild_war_system.py    # Guild war: declare, score, end, rewards
│   ├── spawn_system.py        # Wild spawn & catch
│   ├── spawn_validator.py     # Anti-duplicate spawn, lock, recovery
│   ├── cooldown_system.py     # Global cooldown manager
│   ├── level_system.py        # Trainer & Pokemon EXP/leveling
│   ├── event_system.py        # Event management (shiny festival, dll)
│   └── weather_system.py      # Weather rotation
├── handlers/
│   ├── battle.py              # /battle, /setbattle, /heal, PvP
│   ├── catch_detect.py        # Auto-catch wild + personal spawn
│   ├── personal_spawn.py      # /spawnpokeball, /spawngreatball, dll
│   ├── move_handler.py        # /moves, /setmove, /forgetmove
│   ├── tm_handler.py          # /tmshop, /usetm
│   ├── guild.py               # Guild lengkap + roles + donate + kick/promote
│   ├── guild_war.py           # /guildwar, /guildwarscore, /guildwarrank
│   ├── shop.py                # /shop, /buy, /sell, /inventory
│   ├── profile.py             # /profile, /stats
│   ├── mypokemon.py           # /mypokemon, /pokemon, evolve
│   ├── daily.py               # /daily, /quest, /claim
│   ├── owner.py               # Command owner (event, spawn, dll)
│   └── admin.py               # Command admin
└── scheduler/
    └── tasks.py               # Spawn cycle, timeout, weather, war check
```

## Architecture Decisions

- **Battle Engine**: Real Pokemon damage formula `((2L/5+2)*PWR*Atk/Def/50+2)*STAB*TypeEff*Crit*Weather*RNG`
- **Move System**: Setiap Pokemon punya LearnedMove di DB, sync dengan PokeAPI
- **Personal Spawn**: Pokeball dipakai untuk spawn Pokemon pribadi (bukan auto-catch), timeout 3 menit
- **Guild Roles**: member → officer → co_leader → leader, dengan permission hierarchy
- **Safe Migration**: `database/migration.py` auto-run ALTER TABLE saat startup, tidak merusak data lama
- **Spawn Validator**: Memory lock + DB check untuk mencegah double spawn

## Product

**Fitur Utama:**
- 🎮 Wild Pokemon spawn di group chat, tangkap dengan ketik namanya
- 🎯 Personal spawn system: /spawnpokeball dll untuk spawn Pokemon pribadi
- ⚔️ Battle system real Pokemon dengan move nyata, status effects, weather effects
- 📚 Move system: max 4 move aktif, PP system, belajar move dari PokeAPI
- 💿 TM system: gacha move baru via /tmshop dan /usetm
- 🏰 Guild modern: ranks (Member/Officer/Co-Leader/Leader), contributions, leveling, buffs
- ⚔️ Guild War: Guild vs Guild, skor-based, reward coins
- 📊 Leaderboard, daily reward, quest system

## User Preferences

- Bahasa: Indonesia (semua pesan bot dalam Bahasa Indonesia)
- Bot token disimpan di `pokemon-bot/.env` (bukan environment secrets Replit)
- Database SQLite di `pokemon-bot/pokemon_rpg.db`

## Gotchas

- Selalu jalankan migration saat ada perubahan schema DB (otomatis di startup)
- `pokemon-bot/.env` harus ada dengan `TELEGRAM_BOT_TOKEN` dan `OWNER_IDS`
- PokeAPI calls di-cache di memory (TTLCache) dan DB (tabel move_data)
- Personal spawn hanya bisa ditangkap oleh owner-nya saja
- Battle engine baru (`battle_engine.py`) dipakai untuk wild battle, PvP masih pakai `pvp_battle.py`

## Pointers

- DB schema: `pokemon-bot/database/models.py`
- Shop items: `pokemon-bot/config.py` → `SHOP_ITEMS`
- TM config: `pokemon-bot/systems/api_cache.py` → `TM_MOVES` dan `TM_CONFIG`
- Guild level config: `pokemon-bot/systems/guild_system.py` → `GUILD_LEVEL_EXP`
- Spawn rarity config: `pokemon-bot/handlers/personal_spawn.py` → `BALL_CONFIG`

"""
Battle Handler - Real Pokemon Battle Engine
- /setbattle <no>  — pilih pokemon untuk battle
- /battle          — lawan Pokemon liar (wild)
- /battle @user    — tantang player lain (PvP)
- /heal            — pulihkan HP pokemon aktif (50 💰)
"""
from __future__ import annotations
import json
import logging
import random

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from database.engine import get_session, get_or_create_user
from database.models import Pokemon, User
from systems.battle_engine import (
    BattleFighter, EngineState, get_engine_battle, set_engine_battle, remove_engine_battle,
    process_turn, process_run, process_heal_action, calculate_battle_rewards, build_engine_battle_ui,
    WEATHER_EMOJI,
)
from systems.pvp_battle import (
    PvPFighter, PvPState,
    get_battle_slot, set_battle_slot,
    get_pvp, get_pvp_by_user, set_pvp, remove_pvp, is_in_pvp,
    _make_key,
    pvp_attack, pvp_heal, pvp_surrender,
    build_pvp_ui, pvp_action_keyboard, pvp_challenge_keyboard,
)
from systems.move_system import get_pokemon_active_moves, init_pokemon_moves
from systems.level_system import add_exp_and_coins, add_pokemon_exp, hp_bar
from systems.guild_war_system import contribute_war_score
from services.pokemon_service import spawn_pokemon, get_type_emoji, calculate_stat
from middlewares.cooldown import cooldown
from config import RARITY_EMOJI

logger = logging.getLogger(__name__)

_DIFFICULTY_SETTINGS = {
    "easy":   {"hard_chance": 0.10, "hard_min": 1,  "hard_max": 3,  "easy_min": 5, "easy_max": 12},
    "normal": {"hard_chance": 0.50, "hard_min": 2,  "hard_max": 6,  "easy_min": 2, "easy_max": 6},
    "hard":   {"hard_chance": 0.70, "hard_min": 3,  "hard_max": 12, "easy_min": 1, "easy_max": 5},
    "brutal": {"hard_chance": 0.90, "hard_min": 8,  "hard_max": 20, "easy_min": 2, "easy_max": 5},
}


def _scale_wild_level(pokemon_level: int) -> int:
    """Scaling level musuh berdasarkan level Pokemon aktif pemain.
    Level rendah (1-10): seimbang ±1-2
    Level 11-20: sedikit lebih sulit, +0 sampai +3
    Level 21-40: sedang, +1 sampai +5
    Level 41+: agak sulit, +2 sampai +6
    """
    if pokemon_level <= 10:
        offset = random.randint(-2, 2)
    elif pokemon_level <= 20:
        offset = random.randint(-1, 3)
    elif pokemon_level <= 40:
        offset = random.randint(0, 5)
    elif pokemon_level <= 60:
        offset = random.randint(1, 6)
    else:
        offset = random.randint(2, 8)
    return max(1, min(100, pokemon_level + offset))


def _battle_keyboard(moves: list[dict]) -> InlineKeyboardMarkup:
    move_buttons = []
    for m in moves[:4]:
        display = m["name"].replace("-", " ").title()[:14]
        te = get_type_emoji(m.get("type", "normal"))
        pp = m.get("current_pp", 0)
        pp_max = m.get("max_pp", 0)
        move_buttons.append(
            InlineKeyboardButton(f"{te}{display} ({pp})", callback_data=f"battle_move_{m['name']}")
        )
    rows = [move_buttons[i:i+2] for i in range(0, len(move_buttons), 2)]
    rows.append([
        InlineKeyboardButton("💊 Heal", callback_data="battle_heal"),
        InlineKeyboardButton("🏃 Kabur", callback_data="battle_run"),
    ])
    return InlineKeyboardMarkup(rows)


def _no_moves_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚔️ Serang", callback_data="battle_move_tackle"),
         InlineKeyboardButton("💊 Heal", callback_data="battle_heal")],
        [InlineKeyboardButton("🏃 Kabur", callback_data="battle_run")],
    ])


def _make_engine_fighter_from_db(p: Pokemon, is_player: bool = True) -> BattleFighter:
    moves = get_pokemon_active_moves(p.id)
    if not moves:
        types_list = p.types.split(",")
        from systems.move_system import get_starter_moves
        starter = get_starter_moves(types_list, p.level)
        moves = [{"name": m, "type": "normal", "power": 40, "accuracy": 100,
                  "damage_class": "physical", "effect": "", "effect_chance": 0,
                  "current_pp": 20, "max_pp": 20} for m in starter]
    return BattleFighter(
        name=p.nickname or p.name,
        max_hp=p.max_hp, current_hp=p.current_hp,
        atk=p.base_atk, def_=p.base_def,
        spatk=p.base_spatk, spdef=p.base_spdef, spd=p.base_spd,
        types=p.types.split(","), moves=moves, level=p.level,
        nature=p.nature or "hardy", status=p.status_effect,
        is_player=is_player, pokemon_db_id=p.id,
    )


def _make_engine_fighter_from_wild(data: dict, level: int = 5) -> BattleFighter:
    from systems.api_cache import fetch_pokemon_move_pool, fetch_move_data
    types = data.get("types", ["normal"])
    move_pool = data.get("moves", [])
    wild_moves = []
    for mn in move_pool[:6]:
        md = fetch_move_data(mn)
        if md and md.get("power", 0) > 0:
            wild_moves.append({
                "name": md["name"], "type": md["type"], "power": md["power"],
                "accuracy": md["accuracy"], "damage_class": md["damage_class"],
                "effect": md["effect"], "effect_chance": md["effect_chance"],
                "current_pp": md["pp"], "max_pp": md["pp"],
            })
    if not wild_moves:
        from systems.move_system import get_starter_moves
        for mn in get_starter_moves(types, level)[:4]:
            md = fetch_move_data(mn)
            if md:
                wild_moves.append({
                    "name": md["name"], "type": md["type"], "power": md.get("power", 40) or 40,
                    "accuracy": md.get("accuracy", 100), "damage_class": md.get("damage_class", "physical"),
                    "effect": md.get("effect", ""), "effect_chance": md.get("effect_chance", 0),
                    "current_pp": md["pp"], "max_pp": md["pp"],
                })

    max_hp = calculate_stat(data.get("hp", 50), random.randint(0, 31), level, is_hp=True)
    return BattleFighter(
        name=data.get("name", "Wild Pokemon"),
        max_hp=max_hp, current_hp=max_hp,
        atk=data.get("attack", 50), def_=data.get("defense", 50),
        spatk=data.get("sp_atk", 50), spdef=data.get("sp_def", 50), spd=data.get("speed", 50),
        types=types, moves=wild_moves, level=level,
        is_player=False,
    )


def _make_pvp_fighter(p: Pokemon, trainer_name: str) -> PvPFighter:
    moves = json.loads(p.moves or "[]")
    return PvPFighter(
        name=p.nickname or p.name, trainer=trainer_name,
        max_hp=p.max_hp, current_hp=p.max_hp,
        attack=p.base_atk, defense=p.base_def,
        sp_atk=p.base_spatk, sp_def=p.base_spdef, speed=p.base_spd,
        types=p.types.split(","), moves=moves, level=p.level, pokemon_db_id=p.id,
    )


@cooldown(5)
async def setbattle_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    # ── Tampilkan list Pokemon jika tidak ada argumen ──────────────────────────
    if not context.args:
        with get_session() as session:
            db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
            all_pkmn = list(session.query(Pokemon).filter_by(owner_id=user.id).order_by(Pokemon.id).all())
            if not all_pkmn:
                await update.message.reply_text(
                    "❌ Kamu belum punya Pokemon! Tangkap dulu di group.",
                    parse_mode="Markdown"
                )
                return
            team = json.loads(db_user.active_team or "[]")
            active_id = team[0] if team else None
            rows: list[str] = ["🎖️ *DAFTAR POKEMON KAMU*\n" + "─" * 28]
            for i, p in enumerate(all_pkmn, 1):
                is_active = (p.id == active_id)
                is_fainted = (p.current_hp <= 0)
                is_shiny = p.is_shiny
                disp = p.nickname or p.name
                shiny_mark = "✨" if is_shiny else ""
                if is_active:
                    status = "✅"
                elif is_fainted:
                    status = "💀"
                else:
                    status = "❤️"
                hp_pct = int(p.current_hp / max(1, p.max_hp) * 100) if not is_fainted else 0
                rows.append(
                    f"`{i:>2}.` {status}{shiny_mark} *{disp}* Lv.{p.level}\n"
                    f"      HP: {p.current_hp}/{p.max_hp} ({hp_pct}%)"
                )
            rows.append("\n_Pilih: /setbattle <nomor>_")
            rows.append("_Ket: ✅ Aktif | ❤️ Sehat | 💀 Pingsan_")
        await update.message.reply_text("\n".join(rows), parse_mode="Markdown")
        return

    # ── Pilih Pokemon berdasarkan nomor ───────────────────────────────────────
    try:
        num = int(context.args[0]) - 1
    except ValueError:
        await update.message.reply_text("❌ Masukkan nomor Pokemon yang valid.")
        return

    pkmn_name = ""
    pkmn_level = 1
    pkmn_hp = 0
    pkmn_max_hp = 0
    pkmn_types: list[str] = []
    pkmn_id = 0
    is_fainted = False
    move_names: list[str] = []

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        all_pkmn = list(session.query(Pokemon).filter_by(owner_id=user.id).order_by(Pokemon.id).all())
        if num < 0 or num >= len(all_pkmn):
            await update.message.reply_text(f"❌ Nomor tidak valid. Kamu punya {len(all_pkmn)} Pokemon.")
            return
        pkmn = all_pkmn[num]
        db_user.active_team = json.dumps([pkmn.id])
        pkmn_id = pkmn.id
        pkmn_name = pkmn.nickname or pkmn.name
        pkmn_level = pkmn.level
        pkmn_hp = pkmn.current_hp
        pkmn_max_hp = pkmn.max_hp
        pkmn_types = pkmn.types.split(",")
        is_fainted = pkmn.current_hp <= 0

    if not is_fainted:
        moves = get_pokemon_active_moves(pkmn_id)
        if not moves:
            init_pokemon_moves(pkmn_id, pkmn_types, pkmn_level)
            moves = get_pokemon_active_moves(pkmn_id)
        move_names = [m["display_name"] for m in moves]
        await update.message.reply_text(
            f"✅ *{pkmn_name}* sekarang jadi Pokemon aktif!\n\n"
            f"⭐ Level: {pkmn_level}\n"
            f"❤️ HP: {pkmn_hp}/{pkmn_max_hp}\n"
            f"📖 Moves: {', '.join(move_names) or 'Belum ada'}",
            parse_mode="Markdown"
        )
    else:
        await update.message.reply_text(
            f"⚠️ *{pkmn_name}* dipilih sebagai aktif, tapi sedang *pingsan*!\n\n"
            f"💀 HP: 0/{pkmn_max_hp}\n\n"
            f"Gunakan /heal terlebih dahulu sebelum bisa battle.\n"
            f"_Heal akan memulihkan HP Pokemon yang sedang aktif._",
            parse_mode="Markdown"
        )


@cooldown(5)
async def battle_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    if get_engine_battle(user.id):
        await update.message.reply_text("❌ Kamu sedang dalam battle! Selesaikan dulu.")
        return
    if is_in_pvp(user.id):
        await update.message.reply_text("❌ Kamu sedang dalam PvP battle!")
        return

    if context.args and context.args[0].startswith("@"):
        await _start_pvp_challenge(update, context)
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        team = json.loads(db_user.active_team or "[]")
        if not team:
            first = session.query(Pokemon).filter_by(owner_id=user.id).first()
            if not first:
                await update.message.reply_text("❌ Kamu belum punya Pokemon! Tangkap dulu di group.")
                return
            db_user.active_team = json.dumps([first.id])
            pkmn = first
        else:
            pkmn = session.get(Pokemon, team[0])
            if not pkmn:
                await update.message.reply_text("❌ Pokemon aktif tidak ditemukan. Gunakan /setbattle.")
                return

        if pkmn.current_hp <= 0:
            await update.message.reply_text("❌ Pokemon kamu pingsan! Heal dulu dengan /heal.")
            return
        if pkmn.current_hp < pkmn.max_hp * 0.2:
            await update.message.reply_text(
                f"⚠️ HP *{pkmn.nickname or pkmn.name}* sangat rendah ({pkmn.current_hp}/{pkmn.max_hp})!\n"
                f"Disarankan /heal dulu.",
                parse_mode="Markdown"
            )

        trainer_name = user.first_name or user.username or "Trainer"
        player_fighter = _make_engine_fighter_from_db(pkmn, is_player=True)
        pkmn_battle_level = pkmn.level

    wild_level = _scale_wild_level(pkmn_battle_level)
    wild_data = spawn_pokemon()
    if not wild_data:
        await update.message.reply_text("❌ Tidak bisa spawn wild Pokemon, coba lagi nanti.")
        return

    from systems.weather_system import get_current_weather
    weather_name = get_current_weather()
    weather_map = {"sunny": "sunny", "rainy": "rain", "snowy": "hail", "stormy": "rain"}
    battle_weather = weather_map.get(weather_name, "none")

    wild_fighter = _make_engine_fighter_from_wild(wild_data, wild_level)
    state = EngineState(
        fighter_a=player_fighter,
        fighter_b=wild_fighter,
        weather=battle_weather,
        battle_type="wild",
        chat_id=update.effective_chat.id if update.effective_chat else None,
    )
    set_engine_battle(user.id, state)

    moves = player_fighter.moves
    kb = _battle_keyboard(moves) if moves else _no_moves_keyboard()
    weather_e = WEATHER_EMOJI.get(battle_weather, "")
    ui_text = build_engine_battle_ui(state, f"⚔️ Wild *{wild_data['name']}* (Lv.{wild_level}) muncul! {weather_e}")
    await update.message.reply_text(ui_text, parse_mode="Markdown", reply_markup=kb)


async def battle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    await query.answer()
    data = query.data

    state = get_engine_battle(user.id)
    if not state:
        try:
            await query.edit_message_reply_markup(None)
        except Exception:
            pass
        return

    if data.startswith("battle_move_"):
        move_name = data[len("battle_move_"):]
        player_move = None
        for m in state.fighter_a.moves:
            if m["name"] == move_name:
                player_move = m
                break
        if not player_move:
            player_move = {"name": "tackle", "type": "normal", "power": 40, "accuracy": 100,
                           "damage_class": "physical", "effect": "", "effect_chance": 0}

        result = process_turn(state, player_move)
        from systems.move_system import consume_pp
        if state.fighter_a.pokemon_db_id:
            consume_pp(state.fighter_a.pokemon_db_id, move_name)

    elif data == "battle_heal":
        result = process_heal_action(state)

    elif data == "battle_run":
        result = process_run(state)

    else:
        return

    if result.get("battle_over"):
        winner = result.get("winner")
        remove_engine_battle(user.id)

        if winner == "run":
            try:
                await query.edit_message_text("🏃 Kamu berhasil kabur dari battle!", parse_mode="Markdown")
            except Exception:
                pass
            return

        if winner == "player":
            wild_data = {"rarity": state.fighter_b.moves[0].get("rarity", "common")} if state.fighter_b.moves else {"rarity": "common"}
            rewards = calculate_battle_rewards(state, wild_data)

            with get_session() as session:
                db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
                team = json.loads(db_user.active_team or "[]")
                if team:
                    pkmn = session.get(Pokemon, team[0])
                    if pkmn:
                        pkmn.current_hp = state.fighter_a.current_hp
                        pkmn.status_effect = state.fighter_a.status
                        lvl_up, new_lvl = add_pokemon_exp(session, pkmn, rewards["exp"] // 2)
                db_user.total_battles += 1
                db_user.total_wins += 1
                leveled_up, new_trainer_lvl = add_exp_and_coins(session, db_user, rewards["exp"], rewards["coin"])

                if db_user.guild_id:
                    contribute_war_score(db_user.guild_id, user.id, 1)

            level_text = f"\n🎊 *LEVEL UP! → Lv.{new_trainer_lvl}!*" if leveled_up else ""
            try:
                await query.edit_message_text(
                    f"🏆 *MENANG!*\n\n"
                    f"🎁 Reward:\n"
                    f"  ✨ +{rewards['exp']} EXP\n"
                    f"  💰 +{rewards['coin']} Koin{level_text}\n\n"
                    f"_{state.fighter_b.name} dikalahkan!_",
                    parse_mode="Markdown"
                )
            except Exception:
                pass

        elif winner == "enemy":
            with get_session() as session:
                db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
                db_user.total_battles += 1
                team = json.loads(db_user.active_team or "[]")
                if team:
                    pkmn = session.get(Pokemon, team[0])
                    if pkmn:
                        pkmn.current_hp = 0
                        pkmn.status_effect = None

            try:
                await query.edit_message_text(
                    f"💀 *KALAH!*\n\n"
                    f"_{state.fighter_a.name} pingsan!_\n"
                    f"Gunakan /heal untuk memulihkan Pokemon.",
                    parse_mode="Markdown"
                )
            except Exception:
                pass

        elif winner == "draw":
            with get_session() as session:
                db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
                db_user.total_battles += 1
            try:
                await query.edit_message_text("🤝 *SERI!* Battle berakhir imbang.", parse_mode="Markdown")
            except Exception:
                pass
        return

    ui = build_engine_battle_ui(state, result.get("log", ""))
    moves = state.fighter_a.moves
    kb = _battle_keyboard(moves) if moves else _no_moves_keyboard()
    try:
        await query.edit_message_text(ui, parse_mode="Markdown", reply_markup=kb)
    except Exception:
        pass


@cooldown(5)
async def heal_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        from database.engine import get_setting
        heal_cost = int(get_setting("heal_cost", "50"))
        team = json.loads(db_user.active_team or "[]")
        if not team:
            first = session.query(Pokemon).filter_by(owner_id=user.id).first()
            if not first:
                await update.message.reply_text("❌ Kamu belum punya Pokemon!")
                return
            db_user.active_team = json.dumps([first.id])
            pkmn = first
        else:
            pkmn = session.get(Pokemon, team[0])
            if not pkmn:
                await update.message.reply_text("❌ Pokemon aktif tidak ditemukan.")
                return

        if pkmn.current_hp >= pkmn.max_hp and not pkmn.status_effect:
            await update.message.reply_text(
                f"✅ *{pkmn.nickname or pkmn.name}* sudah full HP! ({pkmn.current_hp}/{pkmn.max_hp})",
                parse_mode="Markdown"
            )
            return

        if db_user.coins < heal_cost:
            await update.message.reply_text(
                f"❌ Butuh *{heal_cost} 💰* untuk heal.\nKoin kamu: *{db_user.coins:,}*",
                parse_mode="Markdown"
            )
            return

        db_user.coins -= heal_cost
        old_hp = pkmn.current_hp
        pkmn.current_hp = pkmn.max_hp
        old_status = pkmn.status_effect
        pkmn.status_effect = None

        from systems.move_system import restore_pp_for_pokemon
        restore_pp_for_pokemon(pkmn.id)

        name = pkmn.nickname or pkmn.name

    status_text = f"\n✅ Status *{old_status}* disembuhkan!" if old_status else ""
    await update.message.reply_text(
        f"💊 *{name}* dipulihkan!\n"
        f"❤️ HP: {old_hp} → {pkmn.max_hp}{status_text}\n"
        f"🔵 PP semua move dipulihkan!\n"
        f"💰 -{heal_cost} Koin",
        parse_mode="Markdown"
    )


async def _start_pvp_challenge(update: Update, context: ContextTypes.DEFAULT_TYPE):
    challenger = update.effective_user
    if not challenger:
        return

    target_username = context.args[0].lstrip("@")
    with get_session() as session:
        target_user = session.query(User).filter_by(username=target_username).first()
        if not target_user:
            await update.message.reply_text(
                f"❌ User @{target_username} tidak ditemukan. Pastikan mereka sudah pernah /start bot.",
                parse_mode="Markdown"
            )
            return
        if target_user.id == challenger.id:
            await update.message.reply_text("❌ Tidak bisa battle sendiri!")
            return

        challenger_db = get_or_create_user(session, challenger.id, challenger.username or "", challenger.first_name or "")
        c_team = json.loads(challenger_db.active_team or "[]")
        if not c_team:
            c_pkmn = session.query(Pokemon).filter_by(owner_id=challenger.id).first()
        else:
            c_pkmn = session.get(Pokemon, c_team[0])
        if not c_pkmn or c_pkmn.current_hp <= 0:
            await update.message.reply_text("❌ Pokemon kamu pingsan! Heal dulu.")
            return

        challenger_fighter = _make_pvp_fighter(c_pkmn, challenger.first_name or challenger.username or "Challenger")
        target_id = target_user.id
        target_name = target_user.first_name or target_user.username or "Trainer"

    set_battle_slot(challenger.id, challenger_fighter)
    kb = pvp_challenge_keyboard(challenger.id)
    bet = int(context.args[1]) if len(context.args) > 1 else 0

    await update.message.reply_text(
        f"⚔️ *PvP CHALLENGE*\n\n"
        f"🔵 *{challenger.first_name}* menantang *{target_name}*!\n"
        f"Pokemon: *{c_pkmn.nickname or c_pkmn.name}* (Lv.{c_pkmn.level})\n"
        + (f"💰 Taruhan: *{bet:,} koin*\n" if bet else "") +
        f"\n@{target_username} — terima tantangan?",
        parse_mode="Markdown",
        reply_markup=kb
    )


async def pvp_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    data = query.data

    if data.startswith("pvp_accept_"):
        challenger_id = int(data.split("_")[2])
        await query.answer()

        with get_session() as session:
            target_db = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
            t_team = json.loads(target_db.active_team or "[]")
            if not t_team:
                t_pkmn = session.query(Pokemon).filter_by(owner_id=user.id).first()
            else:
                t_pkmn = session.get(Pokemon, t_team[0])
            if not t_pkmn or t_pkmn.current_hp <= 0:
                await query.edit_message_text("❌ Pokemon kamu pingsan! Tidak bisa menerima tantangan.")
                return
            target_fighter = _make_pvp_fighter(t_pkmn, user.first_name or user.username or "Defender")

        challenger_fighter = get_battle_slot(challenger_id)
        if not challenger_fighter:
            await query.edit_message_text("❌ Tantangan sudah kadaluarsa.")
            return

        from systems.pvp_battle import _make_key
        state = PvPState(fighter_a=challenger_fighter, fighter_b=target_fighter,
                         chat_id=query.message.chat_id, message_id=query.message.message_id)
        set_pvp(_make_key(challenger_id, user.id), state)
        set_pvp(str(challenger_id), state)
        set_pvp(str(user.id), state)

        kb = pvp_action_keyboard(challenger_id, user.id)
        ui = build_pvp_ui(state)
        await query.edit_message_text(ui, parse_mode="Markdown", reply_markup=kb)

    elif data.startswith("pvp_decline_"):
        await query.answer("Tantangan ditolak")
        await query.edit_message_text("❌ Tantangan PvP ditolak.")

    elif data.startswith("pvpb_"):
        parts = data.split("_")
        action = parts[1]
        c_id = int(parts[2])
        t_id = int(parts[3])

        state = get_pvp_by_user(user.id)
        if not state:
            await query.answer("Battle sudah selesai.")
            return

        current_turn_id = c_id if state.turn % 2 == 1 else t_id
        if user.id != current_turn_id:
            await query.answer("Bukan giliranmu!", show_alert=True)
            return
        await query.answer()

        is_challenger = (user.id == c_id)
        if action == "attack":
            result = pvp_attack(state, is_challenger)
        elif action == "heal":
            result = pvp_heal(state, is_challenger)
        elif action == "surrender":
            result = pvp_surrender(state, is_challenger)
        else:
            return

        if result.get("battle_over"):
            winner_id = c_id if result.get("winner") == "challenger" else t_id
            loser_id = t_id if winner_id == c_id else c_id
            remove_pvp(str(c_id))
            remove_pvp(str(t_id))
            remove_pvp(_make_key(c_id, t_id))

            win_reward = 500
            with get_session() as session:
                winner_db = session.get(User, winner_id)
                if winner_db:
                    winner_db.total_wins += 1
                    winner_db.total_battles += 1
                    winner_db.coins += win_reward
                loser_db = session.get(User, loser_id)
                if loser_db:
                    loser_db.total_battles += 1

            winner_name = state.fighter_a.trainer if winner_id == c_id else state.fighter_b.trainer
            try:
                await query.edit_message_text(
                    f"🏆 *{winner_name}* MENANG!\n"
                    f"💰 +{win_reward} koin\n\n"
                    f"_{result.get('log', '')}_",
                    parse_mode="Markdown"
                )
            except Exception:
                pass
            return

        ui = build_pvp_ui(state, result.get("log", ""))
        next_turn_id = t_id if is_challenger else c_id
        kb = pvp_action_keyboard(c_id, t_id)
        try:
            await query.edit_message_text(ui, parse_mode="Markdown", reply_markup=kb)
        except Exception:
            pass

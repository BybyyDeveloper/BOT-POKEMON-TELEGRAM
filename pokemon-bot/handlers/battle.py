"""
Battle Handler
- /setbattle <no>       — pilih pokemon untuk battle
- /battle               — lawan Pokemon liar (wild)
- /battle @user [bet]   — tantang player lain (PvP)
- /heal                 — pulihkan HP pokemon aktif (50 💰)
"""
from __future__ import annotations
import json
import logging
import random

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from database.engine import get_session, get_or_create_user
from database.models import Pokemon, User
from systems.battle_system import (
    Fighter, BattleState, get_battle, set_battle, remove_battle,
    process_player_attack, process_player_run, process_player_heal,
    calculate_battle_rewards, build_battle_ui,
)
from systems.pvp_battle import (
    PvPFighter, PvPState,
    get_battle_slot, set_battle_slot,
    get_pvp, get_pvp_by_user, set_pvp, remove_pvp, is_in_pvp,
    _make_key,
    pvp_attack, pvp_heal, pvp_surrender,
    build_pvp_ui, pvp_action_keyboard, pvp_challenge_keyboard,
)
from systems.level_system import add_exp_and_coins, add_pokemon_exp
from services.pokemon_service import spawn_pokemon, get_type_emoji
from middlewares.cooldown import cooldown
from config import RARITY_EMOJI

logger = logging.getLogger(__name__)

_DIFFICULTY_SETTINGS = {
    "easy":   {"hard_chance": 0.10, "hard_min": 1,  "hard_max": 3,  "easy_min": 5, "easy_max": 12},
    "normal": {"hard_chance": 0.50, "hard_min": 2,  "hard_max": 6,  "easy_min": 2, "easy_max": 6},
    "hard":   {"hard_chance": 0.70, "hard_min": 3,  "hard_max": 12, "easy_min": 1, "easy_max": 5},
    "brutal": {"hard_chance": 0.90, "hard_min": 8,  "hard_max": 20, "easy_min": 2, "easy_max": 5},
}


def _scale_wild_level(player_level: int) -> int:
    from database.engine import get_setting
    difficulty = get_setting("battle_difficulty", "hard")
    cfg = _DIFFICULTY_SETTINGS.get(difficulty, _DIFFICULTY_SETTINGS["hard"])

    if random.random() < cfg["hard_chance"]:
        offset = random.randint(cfg["hard_min"], cfg["hard_max"])
        return max(1, player_level + offset)
    else:
        offset = random.randint(cfg["easy_min"], cfg["easy_max"])
        return max(1, player_level - offset)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _make_fighter_from_db(p: Pokemon, trainer_name: str = "") -> Fighter:
    moves = json.loads(p.moves or "[]")
    return Fighter(
        name=p.nickname or p.name,
        max_hp=p.max_hp,
        current_hp=p.current_hp,
        attack=p.base_atk,
        defense=p.base_def,
        sp_atk=p.base_spatk,
        sp_def=p.base_spdef,
        speed=p.base_spd,
        types=p.types.split(","),
        moves=moves,
        level=p.level,
        status=p.status_effect,
        is_player=True,
        pokemon_db_id=p.id,
    )


def _make_pvp_fighter(p: Pokemon, trainer_name: str) -> PvPFighter:
    moves = json.loads(p.moves or "[]")
    return PvPFighter(
        name=p.nickname or p.name,
        trainer=trainer_name,
        max_hp=p.max_hp,
        current_hp=p.max_hp,  # full HP at battle start
        attack=p.base_atk,
        defense=p.base_def,
        sp_atk=p.base_spatk,
        sp_def=p.base_spdef,
        speed=p.base_spd,
        types=p.types.split(","),
        moves=moves,
        level=p.level,
        pokemon_db_id=p.id,
    )


def _make_fighter_from_wild(data: dict, level: int = 5) -> Fighter:
    return Fighter(
        name=data["name"],
        max_hp=data["hp"],
        current_hp=data["hp"],
        attack=data["attack"],
        defense=data["defense"],
        sp_atk=data.get("sp_atk", 50),
        sp_def=data.get("sp_def", 50),
        speed=data.get("speed", 50),
        types=data.get("types", ["normal"]),
        moves=data.get("moves", ["tackle"]),
        level=level,
        is_player=False,
    )


def _get_selected_pokemon(session, user_id: int) -> "Pokemon | None":
    """
    Get the pokemon selected via /setbattle.
    Priority: persisted DB id → in-memory slot → strongest.
    """
    from database.engine import get_setting
    saved_id = get_setting(f"btl_{user_id}", "")
    if saved_id:
        try:
            p = session.get(Pokemon, int(saved_id))
            if p and p.owner_id == user_id:
                return p
        except (ValueError, Exception):
            pass

    # Fallback: in-memory slot
    slot = get_battle_slot(user_id)
    pokemon_list = (
        session.query(Pokemon)
        .filter_by(owner_id=user_id)
        .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
        .all()
    )
    if not pokemon_list:
        return None
    if 0 < slot <= len(pokemon_list):
        return pokemon_list[slot - 1]
    return pokemon_list[0]


def _wild_battle_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⚔️ Serang", callback_data=f"battle_attack_{user_id}"),
            InlineKeyboardButton("💊 Heal",   callback_data=f"battle_heal_{user_id}"),
        ],
        [
            InlineKeyboardButton("🏃 Kabur",  callback_data=f"battle_run_{user_id}"),
        ],
    ])


async def _safe_edit(query, text: str, keyboard=None):
    try:
        if query.message.photo:
            await query.edit_message_caption(
                caption=text, parse_mode="Markdown", reply_markup=keyboard
            )
        else:
            await query.edit_message_text(
                text=text, parse_mode="Markdown", reply_markup=keyboard
            )
    except Exception:
        try:
            await query.edit_message_text(
                text=text, parse_mode="Markdown", reply_markup=keyboard
            )
        except Exception:
            pass


# ── /setbattle ─────────────────────────────────────────────────────────────────

async def setbattle_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    from database.engine import get_setting, set_setting

    if not context.args:
        with get_session() as session:
            get_or_create_user(session, user.id, user.username or "", user.first_name or "")
            pokemon_list = (
                session.query(Pokemon)
                .filter_by(owner_id=user.id)
                .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
                .all()
            )
            total = len(pokemon_list)
            if total == 0:
                await update.message.reply_text("❌ Kamu belum punya Pokemon!")
                return
            saved_id = get_setting(f"btl_{user.id}", "")
            lines = ["🎮 *PILIH POKEMON BATTLE*\n" + "─" * 28 + "\n\n"]
            for i, p in enumerate(pokemon_list[:10], 1):
                re = RARITY_EMOJI.get(p.rarity, "⬜")
                shiny = " ✨" if p.is_shiny else ""
                is_active = saved_id and str(p.id) == saved_id
                selected = " 🎯 *[AKTIF]*" if is_active else ""
                lines.append(f"*{i}.* {re} *{p.name}*{shiny} Lv.{p.level}{selected}\n")
            if total > 10:
                lines.append(f"_... dan {total-10} lainnya_\n")
            lines.append(f"\n💡 Gunakan `/setbattle <nomor>` untuk pilih Pokemon.")
        await update.message.reply_text("".join(lines), parse_mode="Markdown")
        return

    try:
        slot = int(context.args[0])
        if slot < 1:
            raise ValueError
    except ValueError:
        await update.message.reply_text("❌ Masukkan nomor Pokemon yang valid. Contoh: `/setbattle 3`", parse_mode="Markdown")
        return

    with get_session() as session:
        get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        pokemon_list = (
            session.query(Pokemon)
            .filter_by(owner_id=user.id)
            .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
            .all()
        )
        if slot > len(pokemon_list):
            await update.message.reply_text(
                f"❌ Kamu hanya punya *{len(pokemon_list)}* Pokemon. Nomor tidak valid.",
                parse_mode="Markdown"
            )
            return
        p = pokemon_list[slot - 1]
        pkmn_db_id = p.id
        re = RARITY_EMOJI.get(p.rarity, "⬜")
        shiny = " ✨ SHINY" if p.is_shiny else ""
        pkmn_name = p.nickname or p.name
        pkmn_level = p.level
        pkmn_hp = p.current_hp
        pkmn_max_hp = p.max_hp

    set_battle_slot(user.id, slot)
    set_setting(f"btl_{user.id}", str(pkmn_db_id))
    hp_status = "✅ Full HP" if pkmn_hp >= pkmn_max_hp else f"⚠️ HP: {pkmn_hp}/{pkmn_max_hp}"
    await update.message.reply_text(
        f"🎮 *Pokemon Battle diset!*\n\n"
        f"{re} *{pkmn_name}*{shiny}\n"
        f"📊 Level: {pkmn_level} | {hp_status}\n\n"
        f"_Pokemon ini akan digunakan untuk /battle_",
        parse_mode="Markdown"
    )


# ── /battle (wild + PvP) ───────────────────────────────────────────────────────

@cooldown(10, "⏳ Battle cooldown! Tunggu *{remaining}* detik.")
async def battle_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    msg_obj = update.message

    # Check if already in any battle
    if get_battle(user.id):
        await msg_obj.reply_text(
            "⚔️ Kamu masih dalam pertarungan wild!\n_Selesaikan dulu battle yang aktif._",
            parse_mode="Markdown"
        )
        return
    if is_in_pvp(user.id):
        await msg_obj.reply_text(
            "⚔️ Kamu masih dalam pertarungan PvP!\n_Selesaikan dulu battle yang aktif._",
            parse_mode="Markdown"
        )
        return

    # Detect target: reply or @mention in args
    target_user = None
    bet = 0

    # Check if replying to someone
    if msg_obj.reply_to_message and msg_obj.reply_to_message.from_user:
        target_user = msg_obj.reply_to_message.from_user
        # Parse bet from args
        if context.args:
            try:
                bet = max(0, int(context.args[0]))
            except ValueError:
                pass

    # Check if @mention in args
    elif context.args:
        args = list(context.args)
        # Try to get bet (last numeric arg)
        try:
            bet = max(0, int(args[-1]))
            args = args[:-1]
        except (ValueError, IndexError):
            bet = 0

        # Try to find @username or user_id in remaining args
        if args:
            arg0 = args[0]
            if arg0.startswith("@"):
                # Lookup by username in DB
                uname = arg0.lstrip("@").lower()
                with get_session() as session:
                    found = session.query(User).filter(
                        User.username.ilike(uname)
                    ).first()
                    if found:
                        from telegram import User as TGUser
                        # Create a fake "user" object with just id/username/first_name
                        class _FakeUser:
                            def __init__(self, u):
                                self.id = u.id
                                self.username = u.username
                                self.first_name = u.first_name or u.username or str(u.id)
                                self.is_bot = False
                        target_user = _FakeUser(found)
            else:
                # Try numeric user_id
                try:
                    tid = int(arg0)
                    with get_session() as session:
                        found = session.get(User, tid)
                        if found:
                            class _FakeUser:
                                def __init__(self, u):
                                    self.id = u.id
                                    self.username = u.username
                                    self.first_name = u.first_name or u.username or str(u.id)
                                    self.is_bot = False
                            target_user = _FakeUser(found)
                except ValueError:
                    pass

    # PvP mode
    if target_user:
        await _start_pvp_challenge(update, context, user, target_user, bet)
        return

    # Wild battle mode
    await _start_wild_battle(update, context, user)


async def _start_wild_battle(update: Update, context: ContextTypes.DEFAULT_TYPE, user):
    msg_obj = update.message
    fighter_a = None
    slot = get_battle_slot(user.id)

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        if db_user.is_banned:
            await msg_obj.reply_text("🚫 Akunmu dibanned.")
            return

        user_pkmn = _get_selected_pokemon(session, user.id)
        if not user_pkmn:
            await msg_obj.reply_text(
                "❌ Kamu belum punya Pokemon!\n"
                "_Pokemon spawn otomatis di group — ketik namanya untuk menangkap!_",
                parse_mode="Markdown"
            )
            return

        pkmn_name = user_pkmn.nickname or user_pkmn.name
        pkmn_slot = slot if slot > 0 else 1

        if user_pkmn.current_hp <= 0:
            await msg_obj.reply_text(
                f"💔 *{pkmn_name}* HP-nya habis!\n"
                f"Gunakan /heal untuk memulihkan. (50 💰)\n"
                f"Atau pilih Pokemon lain dengan /setbattle",
                parse_mode="Markdown"
            )
            return

        fighter_a = _make_fighter_from_db(user_pkmn)

    msg = await msg_obj.reply_text("🔍 Mencari lawan...", parse_mode="Markdown")
    wild = spawn_pokemon()
    if not wild:
        await msg.edit_text("⚠️ Tidak ada lawan. Coba lagi!")
        return

    wild_level = _scale_wild_level(fighter_a.level)
    fighter_b = _make_fighter_from_wild(wild, level=wild_level)
    state = BattleState(
        fighter_a=fighter_a,
        fighter_b=fighter_b,
        chat_id=update.effective_chat.id if update.effective_chat else None,
        message_id=msg.message_id,
        battle_type="wild",
    )
    state.wild_data = wild
    set_battle(user.id, state)

    types_str = " ".join(get_type_emoji(t) for t in wild.get("types", []))
    rarity_e = RARITY_EMOJI.get(wild["rarity"], "⬜")
    ui_text = build_battle_ui(state)
    info = (
        f"🌿 *Wild {wild['name']}* {types_str}\n"
        f"{rarity_e} {wild['rarity'].upper()} | Lv.{wild_level}\n\n"
        f"🎮 Pokemon kamu: *{fighter_a.name}* (Lv.{fighter_a.level})\n\n"
    )

    keyboard = _wild_battle_keyboard(user.id)
    sprite = wild.get("display_sprite") or wild.get("sprite")
    if sprite:
        try:
            await msg.delete()
            sent = await msg_obj.reply_photo(
                photo=sprite,
                caption=info + ui_text,
                parse_mode="Markdown",
                reply_markup=keyboard,
            )
            state.message_id = sent.message_id
            return
        except Exception:
            pass
    await msg.edit_text(info + ui_text, parse_mode="Markdown", reply_markup=keyboard)


async def _start_pvp_challenge(update: Update, context: ContextTypes.DEFAULT_TYPE,
                                challenger, target, bet: int):
    msg_obj = update.message

    # Validation
    if target.id == challenger.id:
        await msg_obj.reply_text("❌ Tidak bisa battle dengan diri sendiri!")
        return
    if getattr(target, "is_bot", False):
        await msg_obj.reply_text("❌ Tidak bisa battle dengan bot!")
        return

    challenger_name = challenger.first_name or challenger.username or str(challenger.id)
    target_name = target.first_name or target.username or str(target.id)

    # Check target is registered and not banned
    with get_session() as session:
        db_challenger = get_or_create_user(
            session, challenger.id, challenger.username or "", challenger.first_name or ""
        )
        if db_challenger.is_banned:
            await msg_obj.reply_text("🚫 Akunmu dibanned.")
            return

        db_target = session.get(User, target.id)
        if not db_target:
            await msg_obj.reply_text(
                f"❌ *{target_name}* belum terdaftar di bot!\n_Mereka harus /start dulu._",
                parse_mode="Markdown"
            )
            return
        if db_target.is_banned:
            await msg_obj.reply_text(f"❌ *{target_name}* dibanned.", parse_mode="Markdown")
            return

        # Pokemon check (challenger)
        ch_pokemon = _get_selected_pokemon(session, challenger.id)
        if not ch_pokemon:
            await msg_obj.reply_text("❌ Kamu tidak punya Pokemon!")
            return
        if ch_pokemon.current_hp <= 0:
            ch_name = ch_pokemon.nickname or ch_pokemon.name
            await msg_obj.reply_text(
                f"💔 *{ch_name}* HP-nya habis! Heal dulu (/heal) atau pilih Pokemon lain (/setbattle)",
                parse_mode="Markdown"
            )
            return

        # Target pokemon check
        tg_pokemon = _get_selected_pokemon(session, target.id)
        if not tg_pokemon:
            await msg_obj.reply_text(
                f"❌ *{target_name}* belum punya Pokemon!",
                parse_mode="Markdown"
            )
            return

        # Bet validation
        if bet > 0:
            if db_challenger.coins < bet:
                await msg_obj.reply_text(
                    f"❌ Koin tidak cukup untuk taruhan!\n"
                    f"Kamu punya: *{db_challenger.coins:,}* | Taruhan: *{bet:,}*",
                    parse_mode="Markdown"
                )
                return
            # Escrow challenger's bet immediately
            db_challenger.coins -= bet

        # Store pokemon info for display
        ch_pkmn_name = ch_pokemon.nickname or ch_pokemon.name
        ch_pkmn_level = ch_pokemon.level
        tg_pkmn_name = tg_pokemon.nickname or tg_pokemon.name
        tg_pkmn_level = tg_pokemon.level

    # Already in PvP?
    if is_in_pvp(target.id):
        await msg_obj.reply_text(
            f"❌ *{target_name}* sedang dalam battle lain!",
            parse_mode="Markdown"
        )
        if bet > 0:
            # Refund
            with get_session() as session:
                db_challenger = session.get(User, challenger.id)
                if db_challenger:
                    db_challenger.coins += bet
        return

    # Create pending challenge state (fighters built when accepted)
    key = _make_key(challenger.id, target.id)
    state = PvPState(
        a_id=challenger.id,
        b_id=target.id,
        a_name=challenger_name,
        b_name=target_name,
        fighter_a=None,  # built on accept
        fighter_b=None,
        bet=bet,
        status="pending",
        current_turn="a",
        chat_id=update.effective_chat.id,
        message_id=None,
    )
    set_pvp(key, state)

    bet_line = f"\n💰 *Taruhan:* {bet:,} koin per orang" if bet > 0 else "\n🤝 Tanpa taruhan"
    challenge_text = (
        f"⚔️ *TANTANGAN BATTLE PvP!*\n"
        f"{'─' * 30}\n\n"
        f"🔵 *{challenger_name}* menantang *{target_name}!*\n"
        f"{bet_line}\n\n"
        f"🎮 *{challenger_name}*: {ch_pkmn_name} (Lv.{ch_pkmn_level})\n"
        f"🎮 *{target_name}*: {tg_pkmn_name} (Lv.{tg_pkmn_level})\n\n"
        f"_*{target_name}* punya 2 menit untuk menerima!_"
    )

    sent = await msg_obj.reply_text(
        challenge_text,
        parse_mode="Markdown",
        reply_markup=pvp_challenge_keyboard(challenger.id, target.id),
    )
    state.message_id = sent.message_id


# ── Wild battle callbacks ──────────────────────────────────────────────────────

async def battle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split("_")
    action = parts[1]
    target_user_id = int(parts[2])

    if query.from_user.id != target_user_id:
        await query.answer("❌ Ini bukan battle kamu!", show_alert=True)
        return

    state = get_battle(target_user_id)
    if not state or state.finished:
        await _safe_edit(query, "⏰ Battle sudah berakhir.")
        return

    if action == "attack":
        result = process_player_attack(state)
    elif action == "heal":
        result = process_player_heal(state)
    elif action == "run":
        result = process_player_run(state)
    else:
        return

    log = result.get("log", "")

    if result.get("battle_over") or state.finished:
        remove_battle(target_user_id)
        winner = state.winner
        if winner == "player":
            wild_data = getattr(state, "wild_data", {})
            rewards = calculate_battle_rewards(state, wild_data)
            trainer_level_up = False
            trainer_new_level = 0
            pkmn_level_up = False
            pkmn_new_level = 0
            pkmn_name = ""
            with get_session() as session:
                db_user = get_or_create_user(
                    session, target_user_id,
                    query.from_user.username or "",
                    query.from_user.first_name or ""
                )
                trainer_level_up, trainer_new_level = add_exp_and_coins(
                    session, db_user, rewards["exp"], rewards["coin"]
                )
                db_user.total_battles += 1
                db_user.total_wins += 1
                from systems.quest_system import update_quest_progress
                update_quest_progress(db_user, "battle_win")
                if state.fighter_a.pokemon_db_id:
                    p = session.get(Pokemon, state.fighter_a.pokemon_db_id)
                    if p:
                        p.current_hp = max(0, state.fighter_a.current_hp)
                        pkmn_name = p.name.capitalize()
                        wild_level = getattr(state.fighter_b, "level", 5)
                        pkmn_exp = max(20, int(30 + wild_level * 4))
                        pkmn_level_up, pkmn_new_level = add_pokemon_exp(session, p, pkmn_exp)
            trainer_text = f"\n🎊 *Trainer LEVEL UP → Lv.{trainer_new_level}!*" if trainer_level_up else ""
            pkmn_text = f"\n⬆️ *{pkmn_name} LEVEL UP → Lv.{pkmn_new_level}!*" if pkmn_level_up else ""
            final_text = (
                f"🏆 *MENANG!*\n\n{log}\n\n"
                f"🎁 +{rewards['exp']} EXP Trainer | +{rewards['coin']} 💰{trainer_text}{pkmn_text}"
            )
        elif winner == "enemy":
            with get_session() as session:
                db_user = get_or_create_user(
                    session, target_user_id,
                    query.from_user.username or "",
                    query.from_user.first_name or ""
                )
                db_user.total_battles += 1
                if state.fighter_a.pokemon_db_id:
                    p = session.get(Pokemon, state.fighter_a.pokemon_db_id)
                    if p:
                        p.current_hp = 0
            final_text = (
                f"💔 *KALAH!*\n\n{log}\n\n"
                f"_Gunakan /heal untuk memulihkan Pokemon._"
            )
        else:
            final_text = f"🏃 {log}"
        await _safe_edit(query, final_text)
    else:
        ui = build_battle_ui(state, log)
        await _safe_edit(query, ui, keyboard=_wild_battle_keyboard(target_user_id))


# ── PvP callbacks ──────────────────────────────────────────────────────────────

async def pvp_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    actor_id = query.from_user.id

    # ── Challenge accept/decline ────────────────────────────────────────────
    if data.startswith("pvp_acc_") or data.startswith("pvp_dec_"):
        parts = data.split("_")
        # pvp_acc_{a_id}_{b_id}
        a_id = int(parts[2])
        b_id = int(parts[3])
        key = _make_key(a_id, b_id)
        state = get_pvp(key)

        if not state or state.status != "pending":
            await query.answer("⏰ Tantangan sudah kedaluwarsa!", show_alert=True)
            try:
                await query.edit_message_reply_markup(reply_markup=None)
            except Exception:
                pass
            return

        # Decline
        if data.startswith("pvp_dec_"):
            if actor_id != b_id and actor_id != a_id:
                await query.answer("❌ Bukan urusanmu!", show_alert=True)
                return
            # Refund bet to challenger
            if state.bet > 0:
                with get_session() as session:
                    db_a = session.get(User, a_id)
                    if db_a:
                        db_a.coins += state.bet
            remove_pvp(key)
            await query.answer("Tantangan ditolak.", show_alert=True)
            try:
                await query.edit_message_text(
                    f"❌ *{state.b_name}* menolak tantangan battle dari *{state.a_name}*.\n"
                    + (f"💰 Taruhan {state.bet:,} koin dikembalikan." if state.bet > 0 else ""),
                    parse_mode="Markdown"
                )
            except Exception:
                pass
            return

        # Accept — only the target can accept
        if actor_id != b_id:
            await query.answer("❌ Hanya lawan yang bisa menerima tantangan ini!", show_alert=True)
            return

        await query.answer("✅ Tantangan diterima! Battle dimulai!")

        # Build fighters from DB
        with get_session() as session:
            db_a = session.get(User, a_id)
            db_b = session.get(User, b_id)

            if not db_a or not db_b:
                await query.edit_message_text("❌ Data user tidak ditemukan. Battle dibatalkan.")
                remove_pvp(key)
                return

            # Bet check + escrow from target
            if state.bet > 0:
                if db_b.coins < state.bet:
                    await query.edit_message_text(
                        f"❌ *{state.b_name}* tidak punya cukup koin untuk taruhan!\n"
                        f"_(Punya: {db_b.coins:,} | Taruhan: {state.bet:,})_\n\n"
                        f"💰 Taruhan dikembalikan ke *{state.a_name}*.",
                        parse_mode="Markdown"
                    )
                    # Refund challenger
                    db_a.coins += state.bet
                    remove_pvp(key)
                    return
                db_b.coins -= state.bet

            # Get selected pokemons
            ch_pkmn = _get_selected_pokemon(session, a_id)
            tg_pkmn = _get_selected_pokemon(session, b_id)

            if not ch_pkmn or ch_pkmn.current_hp <= 0:
                await query.edit_message_text(
                    f"❌ Pokemon *{state.a_name}* tidak bisa battle! Battle dibatalkan.\n"
                    + (f"💰 Taruhan dikembalikan." if state.bet > 0 else ""),
                    parse_mode="Markdown"
                )
                if state.bet > 0:
                    db_a.coins += state.bet
                    db_b.coins += state.bet
                remove_pvp(key)
                return

            if not tg_pkmn or tg_pkmn.current_hp <= 0:
                await query.edit_message_text(
                    f"❌ Pokemon *{state.b_name}* tidak bisa battle! Battle dibatalkan.\n"
                    + (f"💰 Taruhan dikembalikan." if state.bet > 0 else ""),
                    parse_mode="Markdown"
                )
                if state.bet > 0:
                    db_a.coins += state.bet
                    db_b.coins += state.bet
                remove_pvp(key)
                return

            fighter_a = _make_pvp_fighter(ch_pkmn, state.a_name)
            fighter_b = _make_pvp_fighter(tg_pkmn, state.b_name)

        state.fighter_a = fighter_a
        state.fighter_b = fighter_b
        state.status = "active"

        # First turn: challenger goes first (or faster pokemon)
        if fighter_b.speed > fighter_a.speed:
            state.current_turn = "b"

        ui = build_pvp_ui(state)
        keyboard = pvp_action_keyboard(state)
        cur_name = state.a_name if state.current_turn == "a" else state.b_name

        try:
            sent = await query.edit_message_text(
                ui, parse_mode="Markdown", reply_markup=keyboard
            )
        except Exception:
            sent = await query.message.reply_text(
                ui, parse_mode="Markdown", reply_markup=keyboard
            )
        state.message_id = getattr(sent, "message_id", None)

    # ── Battle action ────────────────────────────────────────────────────────
    elif data.startswith("pvpb_"):
        parts = data.split("_")
        # pvpb_atk_{a_id}_{b_id}
        action = parts[1]  # "atk", "hl", "sur"
        a_id = int(parts[2])
        b_id = int(parts[3])
        key = _make_key(a_id, b_id)
        state = get_pvp(key)

        if not state or state.status != "active":
            await query.answer("⏰ Battle sudah berakhir!", show_alert=True)
            try:
                await query.edit_message_reply_markup(reply_markup=None)
            except Exception:
                pass
            return

        # Check it's the right player's turn
        expected_id = state.current_player_id()
        if actor_id != expected_id:
            other_name = state.a_name if actor_id == a_id else state.b_name
            cur_name = state.a_name if state.current_turn == "a" else state.b_name
            await query.answer(f"⏳ Bukan giliranmu! Giliran {cur_name}.", show_alert=True)
            return

        await query.answer()

        # Process action
        if action == "atk":
            result = pvp_attack(state)
        elif action == "hl":
            result = pvp_heal(state)
        elif action == "sur":
            result = pvp_surrender(state)
        else:
            return

        log = result.get("log", "")

        if result.get("battle_over"):
            winner_id = result.get("winner_id")
            await _finish_pvp(query, state, key, winner_id, log)
        else:
            ui = build_pvp_ui(state, log)
            keyboard = pvp_action_keyboard(state)
            try:
                await query.edit_message_text(
                    ui, parse_mode="Markdown", reply_markup=keyboard
                )
            except Exception:
                pass


async def _finish_pvp(query, state: PvPState, key: str, winner_id: int, log: str):
    """Handle PvP battle end: distribute coins, update stats."""
    a_id, b_id = state.a_id, state.b_id
    a_name, b_name = state.a_name, state.b_name
    loser_id = b_id if winner_id == a_id else a_id
    winner_name = a_name if winner_id == a_id else b_name
    loser_name = b_name if winner_id == a_id else a_name

    bet_text = ""
    with get_session() as session:
        db_winner = session.get(User, winner_id)
        db_loser = session.get(User, loser_id)

        if db_winner:
            db_winner.total_battles += 1
            db_winner.total_wins += 1
            if state.bet > 0:
                db_winner.coins += state.bet * 2  # get own bet back + loser's bet
        if db_loser:
            db_loser.total_battles += 1
            # Loser's bet already escrowed; coins already deducted

    if state.bet > 0:
        bet_text = f"\n💰 *{winner_name}* mendapat *{state.bet * 2:,} koin!*"

    remove_pvp(key)

    final_text = (
        f"🏆 *BATTLE PvP SELESAI!*\n"
        f"{'═' * 30}\n\n"
        f"{log}\n\n"
        f"🥇 *Pemenang: {winner_name}!*\n"
        f"😔 {loser_name} kalah.{bet_text}\n\n"
        f"_Total turns: {state.turn_count}_"
    )

    try:
        await query.edit_message_text(final_text, parse_mode="Markdown")
    except Exception:
        try:
            await query.message.reply_text(final_text, parse_mode="Markdown")
        except Exception:
            pass


# ── /heal ──────────────────────────────────────────────────────────────────────

@cooldown(5)
async def heal_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    from database.engine import get_setting
    heal_cost = int(get_setting("heal_cost", "50"))

    _ITEM_HEAL = {
        "maxpotion":   ("🧪", None),
        "superpotion": ("💉", 150),
        "potion":      ("💊", 50),
    }

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")

        user_pkmn = _get_selected_pokemon(session, user.id)
        if not user_pkmn:
            await update.message.reply_text("❌ Kamu tidak punya Pokemon!")
            return

        pkmn_name = user_pkmn.nickname or user_pkmn.name

        if user_pkmn.current_hp >= user_pkmn.max_hp:
            await update.message.reply_text(
                f"✅ *{pkmn_name}* sudah full HP! ({user_pkmn.current_hp}/{user_pkmn.max_hp})",
                parse_mode="Markdown"
            )
            return

        import json as _json
        inv = _json.loads(db_user.inventory or "{}")

        used_item = None
        item_emoji = ""
        healed = 0

        for item_key, (emoji, restore) in _ITEM_HEAL.items():
            if inv.get(item_key, 0) > 0:
                used_item = item_key
                item_emoji = emoji
                if restore is None:
                    healed = user_pkmn.max_hp - user_pkmn.current_hp
                    user_pkmn.current_hp = user_pkmn.max_hp
                else:
                    healed = min(restore, user_pkmn.max_hp - user_pkmn.current_hp)
                    user_pkmn.current_hp = min(user_pkmn.max_hp, user_pkmn.current_hp + restore)
                inv[item_key] -= 1
                if inv[item_key] <= 0:
                    del inv[item_key]
                db_user.inventory = _json.dumps(inv)
                break

        if not used_item:
            if db_user.coins < heal_cost:
                await update.message.reply_text(
                    f"❌ Butuh *{heal_cost:,} 💰* untuk heal.\n"
                    f"Koin kamu: *{db_user.coins:,}*\n\n"
                    f"_Atau beli Potion di /shop!_",
                    parse_mode="Markdown"
                )
                return
            db_user.coins -= heal_cost
            healed = user_pkmn.max_hp - user_pkmn.current_hp
            user_pkmn.current_hp = user_pkmn.max_hp
            item_emoji = "💰"

        final_hp = user_pkmn.current_hp
        max_hp = user_pkmn.max_hp

    if used_item:
        item_name = used_item.replace("potion", " Potion").strip().title()
        msg = (
            f"{item_emoji} *{item_name}* digunakan!\n\n"
            f"❤️ *{pkmn_name}*: +{healed} HP ({final_hp}/{max_hp})\n"
            f"🎒 {item_name} sisa: {inv.get(used_item, 0) if used_item else 0}"
        )
    else:
        msg = (
            f"💊 *{pkmn_name}* dipulihkan!\n\n"
            f"❤️ HP: {final_hp}/{max_hp} (+{healed})\n"
            f"💰 -{heal_cost} Koin"
        )

    await update.message.reply_text(msg, parse_mode="Markdown")

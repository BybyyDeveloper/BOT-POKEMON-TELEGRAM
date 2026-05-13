from __future__ import annotations
import json
import logging
from dataclasses import dataclass
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database.engine import get_session, get_or_create_user
from database.models import Pokemon
from config import RARITY_EMOJI
from systems.level_system import hp_bar, pokemon_exp_bar, pokemon_exp_for_level
from middlewares.cooldown import cooldown

logger = logging.getLogger(__name__)
PAGE_SIZE = 5

SORT_MODES: dict[str, str] = {
    "rarity": "⭐ Rarity",
    "level":  "📊 Level",
    "iv":     "🧬 IV",
    "time":   "🕒 Terbaru",
}


# ── Snapshot dataclass so we never touch detached ORM objects ──────────────────

@dataclass
class PokemonSnapshot:
    db_id: int
    pokemon_id: int
    name: str
    nickname: str | None
    rarity: str
    level: int
    exp: int
    iv_hp: int
    iv_atk: int
    iv_def: int
    iv_spatk: int
    iv_spdef: int
    iv_spd: int
    current_hp: int
    max_hp: int
    nature: str
    gender: str
    is_shiny: bool
    is_alpha: bool
    ability: str
    types: str
    moves: str
    caught_at: int

    @property
    def iv_total(self) -> int:
        return self.iv_hp + self.iv_atk + self.iv_def + self.iv_spatk + self.iv_spdef + self.iv_spd


def _snap(p: Pokemon) -> PokemonSnapshot:
    return PokemonSnapshot(
        db_id=p.id, pokemon_id=p.pokemon_id, name=p.name, nickname=p.nickname,
        rarity=p.rarity, level=p.level, exp=p.exp,
        iv_hp=p.iv_hp, iv_atk=p.iv_atk, iv_def=p.iv_def,
        iv_spatk=p.iv_spatk, iv_spdef=p.iv_spdef, iv_spd=p.iv_spd,
        current_hp=p.current_hp, max_hp=p.max_hp,
        nature=p.nature, gender=p.gender,
        is_shiny=p.is_shiny, is_alpha=p.is_alpha,
        ability=p.ability or "", types=p.types or "normal",
        moves=p.moves or "[]", caught_at=p.caught_at or 0,
    )


# ── Sort helpers ───────────────────────────────────────────────────────────────

def _rarity_order(r: str) -> int:
    return {"ultra_beast": 0, "mythical": 1, "legendary": 2,
            "epic": 3, "rare": 4, "uncommon": 5, "common": 6}.get(r, 7)


def _sort_snaps(snaps: list[PokemonSnapshot], sort: str) -> list[PokemonSnapshot]:
    if sort == "level":
        return sorted(snaps, key=lambda p: p.level, reverse=True)
    if sort == "iv":
        return sorted(snaps, key=lambda p: p.iv_total, reverse=True)
    if sort == "time":
        return sorted(snaps, key=lambda p: p.caught_at, reverse=True)
    return sorted(snaps, key=lambda p: (_rarity_order(p.rarity), -p.level, not p.is_shiny))


# ── Keyboard builders ──────────────────────────────────────────────────────────

def _sort_keyboard(user_id: int, current_sort: str, page: int) -> list[list[InlineKeyboardButton]]:
    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for key, label in SORT_MODES.items():
        text = f"• {label}" if key == current_sort else label
        row.append(InlineKeyboardButton(text, callback_data=f"col_{key}_{page}_{user_id}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return buttons


def _nav_row(user_id: int, sort: str, page: int, total_pages: int) -> list[InlineKeyboardButton]:
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"col_{sort}_{page - 1}_{user_id}"))
    nav.append(InlineKeyboardButton(f"{page + 1}/{total_pages}", callback_data="col_noop"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"col_{sort}_{page + 1}_{user_id}"))
    return nav


# ── Core builder ───────────────────────────────────────────────────────────────

def _build_list(user_id: int, sort: str, page: int) -> tuple[str, InlineKeyboardMarkup | None, bool]:
    with get_session() as session:
        get_or_create_user(session, user_id, "", "")
        snaps = [_snap(p) for p in session.query(Pokemon).filter_by(owner_id=user_id).all()]

    if not snaps:
        return (
            "🎒 *Koleksi Pokemon*\n\nKamu belum punya Pokemon!\n"
            "_Pokemon spawn otomatis di group — ketik namanya untuk menangkap!_",
            None, False,
        )

    ordered = _sort_snaps(snaps, sort)
    total = len(ordered)
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, total_pages - 1)
    start = page * PAGE_SIZE
    current = ordered[start: start + PAGE_SIZE]

    lines = [f"🎒 *KOLEKSI POKEMON* ({total} ekor)\n{'─' * 28}\n"]
    for i, p in enumerate(current, start=start + 1):
        re = RARITY_EMOJI.get(p.rarity, "⬜")
        shiny = " ✨" if p.is_shiny else ""
        alpha = " 👑" if p.is_alpha else ""
        nick = f' *"{p.nickname}"*' if p.nickname else ""
        bar = hp_bar(p.current_hp, p.max_hp, length=8)
        iv_pct = int(p.iv_total / 186 * 100)
        lines.append(
            f"*{i}.* {re} *{p.name}*{nick}{shiny}{alpha}\n"
            f"   📊 Lv.{p.level} | 🧬 IV:{iv_pct}%\n"
            f"   {bar}\n"
            f"   🌿 {p.nature.capitalize()} | {p.types.replace(',', '/')}\n\n"
        )

    if total_pages > 1:
        lines.append(f"📄 Halaman *{page+1}/{total_pages}*\n")

    all_buttons = _sort_keyboard(user_id, sort, page)
    if total_pages > 1:
        all_buttons.append(_nav_row(user_id, sort, page, total_pages))
    return "".join(lines), InlineKeyboardMarkup(all_buttons), True


# ── Handlers ───────────────────────────────────────────────────────────────────

@cooldown(3)
async def mypokemon_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    page = 0
    if context.args:
        try:
            page = max(0, int(context.args[0]) - 1)
        except ValueError:
            pass
    text, keyboard, _ = _build_list(user.id, "rarity", page)
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def collection_sort_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "col_noop":
        return

    parts = query.data.split("_")
    if len(parts) < 4:
        return

    sort    = parts[1]
    page    = int(parts[2])
    owner_id = int(parts[3])

    if query.from_user.id != owner_id:
        await query.answer("❌ Ini bukan koleksimu!", show_alert=True)
        return

    text, keyboard, ok = _build_list(owner_id, sort, page)
    try:
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=keyboard)
    except Exception:
        pass


@cooldown(3)
async def pokemon_detail_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return
    if not context.args:
        await update.message.reply_text("❌ Gunakan: /pokemon <nomor>")
        return
    try:
        idx = int(context.args[0]) - 1
    except ValueError:
        await update.message.reply_text("❌ Nomor tidak valid.")
        return

    with get_session() as session:
        get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        pokemon_list = (
            session.query(Pokemon)
            .filter_by(owner_id=user.id)
            .order_by(Pokemon.is_shiny.desc(), Pokemon.level.desc())
            .all()
        )
        if idx < 0 or idx >= len(pokemon_list):
            await update.message.reply_text("❌ Nomor Pokemon tidak ditemukan.")
            return
        p = pokemon_list[idx]
        snap = _snap(p)
        pkmn_db_id = p.id

    re = RARITY_EMOJI.get(snap.rarity, "⬜")
    shiny = " ✨ SHINY" if snap.is_shiny else ""
    alpha = " 👑 ALPHA" if snap.is_alpha else ""
    moves_list = json.loads(snap.moves)
    moves_str = ", ".join(m.replace("-", " ").title() for m in moves_list[:4]) or "—"
    exp_bar_str = pokemon_exp_bar(snap.exp, snap.level)

    text = (
        f"{re} *{snap.name}*{shiny}{alpha}\n"
        f"{'─' * 28}\n"
        f"📊 Level: *{snap.level}* | EXP: {exp_bar_str}\n"
        f"🧬 Nature: *{snap.nature.capitalize()}*\n"
        f"⚧️ Gender: *{snap.gender.capitalize()}*\n"
        f"🎯 Ability: *{snap.ability.replace('-', ' ').title() or '—'}*\n"
        f"🔖 Tipe: *{snap.types.replace(',', '/')}*\n\n"
        f"📈 *Stats:*\n"
        f"  ❤️ HP: {snap.current_hp}/{snap.max_hp}\n"
        f"  ⚔️ ATK: {snap.iv_atk} (IV:{snap.iv_atk})\n"
        f"  🛡️ DEF: {snap.iv_def} (IV:{snap.iv_def})\n"
        f"  💫 SP.ATK: {snap.iv_spatk} (IV:{snap.iv_spatk})\n"
        f"  🔮 SP.DEF: {snap.iv_spdef} (IV:{snap.iv_spdef})\n"
        f"  ⚡ SPD: {snap.iv_spd} (IV:{snap.iv_spd})\n"
        f"  🧬 IV Total: *{snap.iv_total}/186* ({int(snap.iv_total/186*100)}%)\n\n"
        f"🌀 *Moves:*\n  {moves_str}"
    )

    from systems.evolution_system import can_evolve
    evo_ok, evo_info = can_evolve(snap.pokemon_id, snap.name, snap.level)

    buttons: list[list[InlineKeyboardButton]] = []
    if evo_ok and evo_info:
        buttons.append([
            InlineKeyboardButton(
                f"🔄 Evolusi → {evo_info['name']}!",
                callback_data=f"evolve_{pkmn_db_id}"
            )
        ])
    elif evo_info and not evo_ok:
        text += f"\n\n🔄 Bisa evolusi ke *{evo_info['name']}* saat Level *{evo_info['min_level']}*"

    keyboard = InlineKeyboardMarkup(buttons) if buttons else None
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def evolve_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user

    pkmn_db_id = int(query.data.split("_")[1])

    with get_session() as session:
        p = session.get(Pokemon, pkmn_db_id)
        if not p or p.owner_id != user.id:
            await query.edit_message_text("❌ Pokemon tidak ditemukan atau bukan milikmu.")
            return

        from systems.evolution_system import can_evolve
        evo_ok, evo_info = can_evolve(p.pokemon_id, p.name, p.level)

        if not evo_ok or not evo_info:
            await query.answer("❌ Pokemon ini belum bisa evolusi!", show_alert=True)
            return

        if "pokemon_id" not in evo_info:
            await query.answer("⚠️ Gagal ambil data evolusi. Coba lagi.", show_alert=True)
            return

        old_name = p.name
        new_name = evo_info["name"]
        new_stats = evo_info.get("stats", {})

        p.name = new_name
        p.pokemon_id = evo_info["pokemon_id"]
        p.sprite_url = evo_info.get("sprite") or p.sprite_url
        p.types = ",".join(evo_info.get("types", p.types.split(",")))
        p.ability = evo_info.get("ability", p.ability)
        if evo_info.get("moves"):
            p.moves = json.dumps(evo_info["moves"])

        if new_stats:
            from services.pokemon_service import calculate_stat
            p.base_hp = new_stats.get("hp", p.base_hp)
            p.base_atk = new_stats.get("attack", p.base_atk)
            p.base_def = new_stats.get("defense", p.base_def)
            p.base_spatk = new_stats.get("special-attack", p.base_spatk)
            p.base_spdef = new_stats.get("special-defense", p.base_spdef)
            p.base_spd = new_stats.get("speed", p.base_spd)
            new_max_hp = calculate_stat(p.base_hp, p.iv_hp, p.level, is_hp=True)
            hp_gain = new_max_hp - p.max_hp
            p.max_hp = new_max_hp
            p.current_hp = min(p.max_hp, p.current_hp + max(0, hp_gain))

        re = RARITY_EMOJI.get(p.rarity, "⬜")

    await query.edit_message_text(
        f"✨ *EVOLUSI BERHASIL!*\n\n"
        f"{re} *{old_name}* → *{new_name}*\n\n"
        f"🎊 Pokemon kamu telah berevolusi!\n"
        f"Gunakan /pokemon untuk lihat stats terbaru.",
        parse_mode="Markdown"
    )
    logger.info(f"User {user.id} evolved {old_name} → {new_name}")

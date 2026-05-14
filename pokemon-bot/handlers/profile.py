from __future__ import annotations
import json
from telegram import Update
from telegram.ext import ContextTypes
from database.engine import get_session, get_or_create_user
from database.models import Pokemon
from systems.level_system import get_rank_title, exp_bar
from systems.economy_system import get_inventory
from middlewares.cooldown import cooldown


@cooldown(5)
async def profile_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        pokemon_count = session.query(Pokemon).filter_by(owner_id=user.id).count()
        shiny_count = session.query(Pokemon).filter_by(owner_id=user.id, is_shiny=True).count()
        alpha_count = session.query(Pokemon).filter_by(owner_id=user.id, is_alpha=True).count()
        legendary_count = session.query(Pokemon).filter_by(owner_id=user.id, rarity="legendary").count()

        # Ambil semua nilai di dalam session agar tidak kena DetachedInstanceError
        display_name = db_user.first_name or db_user.username or "Trainer"
        level      = db_user.level
        prestige   = db_user.prestige
        exp        = db_user.exp
        coins      = db_user.coins
        gems       = db_user.gems
        streak     = db_user.daily_streak
        t_catches  = db_user.total_catches
        t_battles  = db_user.total_battles
        t_wins     = db_user.total_wins

        rank        = get_rank_title(level)
        bar         = exp_bar(exp, level)
        inv         = get_inventory(db_user)
        inv_summary = ", ".join(f"{v}x {k}" for k, v in list(inv.items())[:3]) or "Kosong"
        win_rate    = int(t_wins / t_battles * 100) if t_battles > 0 else 0

    safe_name = display_name.replace("_", "\\_").replace("*", "\\*").replace("[", "\\[").replace("`", "\\`")
    prestige_text = f" (Prestige {prestige})" if prestige > 0 else ""
    text = (
        f"👤 *PROFIL TRAINER*\n"
        f"{'─' * 28}\n"
        f"🏷️ {safe_name}\n"
        f"🎖️ {rank}\n\n"
        f"📊 *Stats:*\n"
        f"  ⭐ Level *{level}*{prestige_text}\n"
        f"  {bar}\n"
        f"  💰 Koin: *{coins:,}*\n"
        f"  💎 Gems: *{gems}*\n"
        f"  🔥 Streak: *{streak} hari*\n\n"
        f"🎮 *Koleksi:*\n"
        f"  🎯 Total Catch: *{t_catches}*\n"
        f"  🎒 Pokemon: *{pokemon_count}*\n"
        f"  ✨ Shiny: *{shiny_count}* | 👑 Alpha: *{alpha_count}*\n"
        f"  🌟 Legendary: *{legendary_count}*\n\n"
        f"⚔️ *Battle:*\n"
        f"  Total: *{t_battles}* | Menang: *{t_wins}*\n"
        f"  Win Rate: *{win_rate}%*\n\n"
        f"🎒 Inventori: {inv_summary}\n"
        f"{'─' * 28}\n"
        f"_/mypokemon untuk lihat koleksi_"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


@cooldown(5)
async def stats_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    from config import RARITY_EMOJI

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")

        # Kumpulkan semua data di dalam session
        rarities = {}
        for rarity in ("common", "uncommon", "rare", "epic", "legendary", "mythical", "ultra_beast"):
            count = session.query(Pokemon).filter_by(owner_id=user.id, rarity=rarity).count()
            if count > 0:
                rarities[rarity] = count

        shiny_count = session.query(Pokemon).filter_by(owner_id=user.id, is_shiny=True).count()
        alpha_count = session.query(Pokemon).filter_by(owner_id=user.id, is_alpha=True).count()
        total_pokemon = session.query(Pokemon).filter_by(owner_id=user.id).count()

        # Ambil nilai primitif di dalam session
        t_catches = db_user.total_catches
        t_battles = db_user.total_battles
        t_wins    = db_user.total_wins
        level     = db_user.level
        t_losses  = max(0, t_battles - t_wins)
        win_rate  = int(t_wins / t_battles * 100) if t_battles > 0 else 0

        # Bangun teks di dalam session
        lines = [
            f"📊 *STATISTIK LENGKAP*\n",
            f"{'─' * 28}\n\n",
            f"🎒 *Pokemon per Rarity:*\n",
        ]
        for r, c in rarities.items():
            lines.append(f"  {RARITY_EMOJI.get(r, '⬜')} {r.replace('_', ' ').capitalize()}: *{c}*\n")
        if not rarities:
            lines.append("  _Belum ada Pokemon_\n")

        lines += [
            f"\n✨ Shiny: *{shiny_count}* | 👑 Alpha: *{alpha_count}*\n",
            f"🎒 Total Pokemon: *{total_pokemon}*\n\n",
            f"⚔️ *Battle Stats:*\n",
            f"  🏆 Menang: *{t_wins}*\n",
            f"  💀 Kalah:  *{t_losses}*\n",
            f"  📊 Total:  *{t_battles}*\n",
            f"  📈 Win Rate: *{win_rate}%*\n\n",
            f"🎯 *Catch Stats:*\n",
            f"  Total Tangkapan: *{t_catches}*\n",
        ]
        text = "".join(lines)

    await update.message.reply_text(text, parse_mode="Markdown")

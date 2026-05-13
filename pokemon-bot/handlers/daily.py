from __future__ import annotations
import time
from telegram import Update
from telegram.ext import ContextTypes
from database.engine import get_session, get_or_create_user
from systems.quest_system import assign_daily_quest, update_quest_progress, format_quest_status, claim_quest_reward
from middlewares.cooldown import cooldown

DAILY_COOLDOWN = 24 * 3600
STREAK_BONUS_MULTIPLIER = 0.1


@cooldown(3)
async def daily_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        now = int(time.time())
        last = db_user.last_daily
        remaining = DAILY_COOLDOWN - (now - last)

        if remaining > 0:
            hours = remaining // 3600
            mins = (remaining % 3600) // 60
            await update.message.reply_text(
                f"⏰ *HADIAH HARIAN*\n\n"
                f"❌ Sudah claim hari ini!\n"
                f"⏳ Cooldown: *{hours}j {mins}m* lagi\n\n"
                f"_Tip: Jaga streak untuk bonus lebih besar!_ 🔥",
                parse_mode="Markdown"
            )
            return

        yesterday_cutoff = now - DAILY_COOLDOWN * 2
        if last >= yesterday_cutoff:
            db_user.daily_streak += 1
        else:
            db_user.daily_streak = 1

        streak = db_user.daily_streak
        streak_bonus = min(5.0, 1.0 + streak * STREAK_BONUS_MULTIPLIER)
        base_coins, base_gems, base_exp = 300, 5, 100
        coins = int(base_coins * streak_bonus)
        gems = base_gems + (streak // 5)
        exp = int(base_exp * streak_bonus)

        from systems.level_system import add_exp_and_coins
        leveled_up, new_level = add_exp_and_coins(session, db_user, exp, coins)
        db_user.gems += gems
        db_user.last_daily = now

        update_quest_progress(db_user, "login")

        level_text = f"\n🎊 *LEVEL UP → Lv.{new_level}!*" if leveled_up else ""
        streak_text = f"\n🔥 Streak *{streak} hari!* (Bonus x{streak_bonus:.1f})" if streak > 1 else ""

    await update.message.reply_text(
        f"🎁 *HADIAH HARIAN!*\n\n"
        f"✅ Berhasil claim!\n"
        f"{streak_text}\n\n"
        f"🎊 *Reward:*\n"
        f"  💰 +{coins:,} Koin\n"
        f"  💎 +{gems} Gems\n"
        f"  ⭐ +{exp:,} EXP"
        f"{level_text}\n\n"
        f"_Kembali besok untuk hadiah berikutnya!_ 🌟",
        parse_mode="Markdown"
    )


@cooldown(3)
async def quest_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        import json
        quest = json.loads(db_user.active_quest or "{}")
        if not quest:
            assign_daily_quest(db_user)
        text = format_quest_status(db_user)

    await update.message.reply_text(text, parse_mode="Markdown")


@cooldown(3)
async def claim_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    with get_session() as session:
        db_user = get_or_create_user(session, user.id, user.username or "", user.first_name or "")
        success, quest = claim_quest_reward(session, db_user)
        if not success:
            text = "❌ Tidak ada quest yang selesai atau sudah diklaim.\n_Gunakan /quest untuk cek status._"
        else:
            text = (
                f"🎉 *Quest Selesai!*\n\n"
                f"{quest.get('emoji','📌')} _{quest.get('desc','')}_\n\n"
                f"🎁 *Reward:*\n"
                f"  💰 +{quest.get('reward_coins', 0):,} Koin\n"
                f"  ⭐ +{quest.get('reward_exp', 0):,} EXP"
                + (f"\n  💎 +{quest.get('reward_gems', 0)} Gems" if quest.get("reward_gems") else "")
                + "\n\n_Quest baru akan auto-assign besok!_"
            )

    await update.message.reply_text(text, parse_mode="Markdown")

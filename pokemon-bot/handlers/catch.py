import random
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CallbackQueryHandler
from database import get_user, register_user, add_pokemon_to_collection, update_user_stats
from pokemon_api import spawn_random_pokemon, get_rarity_emoji, get_type_emoji


CATCH_RATE = 0.70
pending_catches = {}


async def catch_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    register_user(user.id, user.username or user.first_name)
    db_user = get_user(user.id)
    if not db_user:
        await update.message.reply_text("❌ Gunakan /start terlebih dahulu.")
        return

    msg = await update.message.reply_text("🔍 Mencari Pokemon liar...", parse_mode="Markdown")

    pokemon = spawn_random_pokemon()
    if not pokemon:
        await msg.edit_text("⚠️ Tidak ada Pokemon yang muncul. Coba lagi!")
        return

    pending_catches[user.id] = pokemon

    rarity_emoji = get_rarity_emoji(pokemon["rarity"])
    type_str = " ".join(
        f"{get_type_emoji(t)} {t.capitalize()}" for t in pokemon.get("types", [])
    )
    rarity_upper = pokemon["rarity"].upper()

    caption = (
        f"🌿 *Pokemon Liar Muncul!*\n\n"
        f"{rarity_emoji} *{pokemon['pokemon_name']}*\n"
        f"🏷️ Rarity: *{rarity_upper}*\n"
        f"🔖 Tipe: {type_str}\n\n"
        f"📊 *Stats:*\n"
        f"  ❤️ HP: {pokemon['hp']}\n"
        f"  ⚔️ ATK: {pokemon['attack']}\n"
        f"  🛡️ DEF: {pokemon['defense']}\n\n"
        f"Apakah kamu ingin menangkapnya?"
    )

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🎯 Tangkap!", callback_data=f"catch_try_{user.id}"),
            InlineKeyboardButton("🏃 Kabur", callback_data=f"catch_run_{user.id}"),
        ]
    ])

    if pokemon.get("sprite"):
        try:
            await msg.delete()
            await update.message.reply_photo(
                photo=pokemon["sprite"],
                caption=caption,
                parse_mode="Markdown",
                reply_markup=keyboard,
            )
            return
        except Exception:
            pass

    await msg.edit_text(caption, parse_mode="Markdown", reply_markup=keyboard)


async def catch_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data
    parts = data.split("_")
    action = parts[1]
    target_user_id = int(parts[2])

    if query.from_user.id != target_user_id:
        await query.answer("❌ Ini bukan Pokemon spawnan kamu!", show_alert=True)
        return

    pokemon = pending_catches.get(target_user_id)
    if not pokemon:
        await query.edit_message_caption("⏰ Pokemon ini sudah kabur!", parse_mode="Markdown")
        return

    if action == "run":
        del pending_catches[target_user_id]
        await query.edit_message_caption(
            f"🏃 Kamu kabur dari *{pokemon['pokemon_name']}*!\n_Pokemon kabur ke hutan..._",
            parse_mode="Markdown",
        )
        return

    if action == "try":
        success = random.random() < CATCH_RATE
        del pending_catches[target_user_id]

        rarity_emoji = get_rarity_emoji(pokemon["rarity"])

        if success:
            add_pokemon_to_collection(target_user_id, pokemon)
            rarity_cfg = {
                "legendary": (300, 500),
                "epic": (150, 200),
                "rare": (80, 100),
                "common": (30, 50),
            }
            exp_gain, coin_gain = rarity_cfg.get(pokemon["rarity"], (30, 50))
            leveled_up, new_level = update_user_stats(target_user_id, exp_gain, coin_gain)

            level_text = f"\n🎊 *LEVEL UP! → Level {new_level}!*" if leveled_up else ""
            text = (
                f"✅ *Berhasil ditangkap!*\n\n"
                f"{rarity_emoji} *{pokemon['pokemon_name']}* berhasil kamu tangkap!\n\n"
                f"🎁 *Reward:*\n"
                f"  ⭐ +{exp_gain} EXP\n"
                f"  💰 +{coin_gain} Koin"
                f"{level_text}"
            )
        else:
            text = (
                f"💨 *Pokemon kabur!*\n\n"
                f"{rarity_emoji} *{pokemon['pokemon_name']}* berhasil melarikan diri...\n"
                f"_Coba lagi dengan /catch!_"
            )

        try:
            await query.edit_message_caption(text, parse_mode="Markdown")
        except Exception:
            await query.edit_message_text(text, parse_mode="Markdown")

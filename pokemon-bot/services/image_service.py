from __future__ import annotations
import io
import logging
import requests
from PIL import Image, ImageFilter, ImageEnhance, ImageDraw, ImageFont

logger = logging.getLogger(__name__)


def _download_image(url: str) -> Image.Image | None:
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            return Image.open(io.BytesIO(resp.content)).convert("RGBA")
    except Exception as e:
        logger.warning(f"Failed to download image {url}: {e}")
    return None


def make_silhouette(sprite_url: str) -> io.BytesIO | None:
    img = _download_image(sprite_url)
    if not img:
        return None
    try:
        r, g, b, a = img.split()
        black = Image.new("RGBA", img.size, (0, 0, 0, 255))
        black.putalpha(a)
        result = Image.new("RGBA", img.size, (30, 30, 30, 255))
        result.paste(black, mask=a)
        result = result.convert("RGB")
        result = result.resize((300, 300), Image.LANCZOS)
        buf = io.BytesIO()
        result.save(buf, format="PNG")
        buf.seek(0)
        return buf
    except Exception as e:
        logger.warning(f"Silhouette creation failed: {e}")
        return None


def make_reveal_image(sprite_url: str, pokemon_name: str, is_shiny: bool = False) -> io.BytesIO | None:
    img = _download_image(sprite_url)
    if not img:
        return None
    try:
        img = img.resize((300, 300), Image.LANCZOS)
        bg = Image.new("RGBA", (360, 360), (245, 245, 250, 255))
        offset = ((360 - 300) // 2, (360 - 300) // 2)
        bg.paste(img, offset, img)
        if is_shiny:
            enhancer = ImageEnhance.Color(bg.convert("RGB"))
            bg = enhancer.enhance(1.8)
        result = bg.convert("RGB")
        buf = io.BytesIO()
        result.save(buf, format="PNG")
        buf.seek(0)
        return buf
    except Exception as e:
        logger.warning(f"Reveal image creation failed: {e}")
        return None


def make_profile_card(
    username: str, level: int, coins: int, gems: int,
    total_catches: int, total_wins: int, title: str
) -> io.BytesIO:
    width, height = 500, 250
    img = Image.new("RGB", (width, height), (30, 30, 46))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, width, 50], fill=(45, 45, 70))
    draw.text((15, 10), f"🎮 {username}", fill=(255, 215, 0))
    draw.text((15, 60), f"⭐ Level: {level}", fill=(255, 255, 255))
    draw.text((15, 90), f"🏅 Title: {title}", fill=(180, 180, 255))
    draw.text((15, 120), f"💰 Coins: {coins:,}", fill=(255, 215, 0))
    draw.text((15, 150), f"💎 Gems: {gems}", fill=(100, 200, 255))
    draw.text((15, 180), f"🎯 Catches: {total_catches}", fill=(100, 255, 100))
    draw.text((15, 210), f"⚔️ Wins: {total_wins}", fill=(255, 120, 120))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf

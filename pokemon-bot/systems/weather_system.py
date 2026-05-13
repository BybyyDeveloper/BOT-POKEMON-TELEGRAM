from __future__ import annotations
import random
import time
from config import WEATHERS, WEATHER_EMOJI

_current_weather: str = "clear"
_weather_changed_at: int = 0
WEATHER_DURATION: int = 3600 * 2


def get_current_weather() -> str:
    global _current_weather, _weather_changed_at
    now = int(time.time())
    if now - _weather_changed_at >= WEATHER_DURATION:
        _current_weather = random.choice(WEATHERS)
        _weather_changed_at = now
    return _current_weather


def rotate_weather() -> str:
    global _current_weather, _weather_changed_at
    _current_weather = random.choice(WEATHERS)
    _weather_changed_at = int(time.time())
    return _current_weather


def get_weather_emoji() -> str:
    return WEATHER_EMOJI.get(get_current_weather(), "🌤️")


def is_daytime() -> bool:
    hour = time.localtime().tm_hour
    return 6 <= hour < 18


def get_time_emoji() -> str:
    return "☀️" if is_daytime() else "🌙"


def weather_spawn_boost(rarity: str) -> str | None:
    weather = get_current_weather()
    boosts = {
        "rainy":  ["water", "electric"],
        "snowy":  ["ice"],
        "sunny":  ["fire", "grass"],
        "stormy": ["electric", "flying"],
        "foggy":  ["ghost", "psychic"],
    }
    boosted_types = boosts.get(weather, [])
    if boosted_types and random.random() < 0.3:
        return random.choice(boosted_types)
    return None


def format_weather_status() -> str:
    weather = get_current_weather()
    emoji = get_weather_emoji()
    time_emoji = get_time_emoji()
    time_label = "Siang" if is_daytime() else "Malam"
    return f"{emoji} *{weather.capitalize()}* | {time_emoji} {time_label}"

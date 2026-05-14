import os
from dotenv import load_dotenv

load_dotenv()

TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
DATABASE_URL: str = os.getenv("POKEMON_DB_URL", "sqlite:///pokemon_rpg.db")
ADMIN_IDS: list[int] = [
    int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()
]
OWNER_IDS: list[int] = [
    int(x) for x in os.getenv("OWNER_IDS", "").split(",") if x.strip()
]
MAINTENANCE_MODE: bool = False

# ── Spawn ─────────────────────────────────────────────────────────────────────
SPAWN_INTERVAL_MINUTES: int = 15
SPAWN_TIMEOUT_MINUTES: int = 5
SHINY_RATE: float = 0.002
ALPHA_RATE: float = 0.005

# ── Economy ───────────────────────────────────────────────────────────────────
STARTING_COINS: int = 500
STARTING_GEMS: int = 10
DAILY_COINS: int = 300
DAILY_GEMS: int = 5
DAILY_EXP: int = 100

# ── Level ─────────────────────────────────────────────────────────────────────
BASE_EXP: int = 100
EXP_MULTIPLIER: float = 1.15

# ── Rarity rates (must sum to 1.0) ────────────────────────────────────────────
RARITY_RATES: dict[str, float] = {
    "common":      0.525,
    "uncommon":    0.265,
    "rare":        0.14,
    "epic":        0.06,
    "legendary":   0.007,
    "mythical":    0.002,
    "ultra_beast": 0.001,
}

RARITY_EMOJI: dict[str, str] = {
    "common":      "⬜",
    "uncommon":    "🟩",
    "rare":        "💙",
    "epic":        "💜",
    "legendary":   "🌟",
    "mythical":    "✨",
    "ultra_beast": "🔮",
}

RARITY_EXP: dict[str, int] = {
    "common":      30,
    "uncommon":    60,
    "rare":        100,
    "epic":        200,
    "legendary":   500,
    "mythical":    800,
    "ultra_beast": 1000,
}

RARITY_COIN: dict[str, int] = {
    "common":      20,
    "uncommon":    50,
    "rare":        100,
    "epic":        250,
    "legendary":   750,
    "mythical":    1500,
    "ultra_beast": 2500,
}

# ── Pokemon ID lists ───────────────────────────────────────────────────────────
LEGENDARY_IDS: set[int] = {
    144, 145, 146, 150, 243, 244, 245, 249, 250,
    377, 378, 379, 380, 381, 382, 383, 384,
    480, 481, 482, 483, 484, 485, 486, 487,
    638, 639, 640, 641, 642, 643, 644, 645, 646,
    716, 717, 718, 785, 786, 787, 788, 789, 790, 791, 792, 800,
}

MYTHICAL_IDS: set[int] = {
    151, 251, 385, 386, 489, 490, 491, 492, 493,
    494, 647, 648, 649, 719, 720, 721, 801, 802, 807, 808, 809,
}

ULTRA_BEAST_IDS: set[int] = {793, 794, 795, 796, 797, 798, 799, 803, 804, 805, 806}

EPIC_IDS: set[int] = {
    6, 9, 3, 65, 94, 130, 131, 142, 143, 149,
    248, 257, 260, 254, 373, 376, 445, 448, 472, 475, 477, 478,
    503, 508, 530, 553, 561, 609, 612, 625, 635, 637,
}

TOTAL_POKEMON: int = 898

# ── Weather ───────────────────────────────────────────────────────────────────
WEATHERS: list[str] = ["sunny", "rainy", "cloudy", "windy", "snowy", "stormy", "foggy", "clear"]

WEATHER_EMOJI: dict[str, str] = {
    "sunny":  "☀️", "rainy":  "🌧️", "cloudy": "☁️",
    "windy":  "💨", "snowy":  "❄️", "stormy": "⛈️",
    "foggy":  "🌫️", "clear":  "🌤️",
}

# ── Shop items ────────────────────────────────────────────────────────────────
SHOP_ITEMS: dict[str, dict] = {
    # Pokeballs — digunakan untuk Personal Spawn (bukan auto-catch)
    "pokeball":    {"price": 100,  "emoji": "🔴", "desc": "Spawn Pokemon Common/Uncommon pribadimu"},
    "greatball":   {"price": 300,  "emoji": "🔵", "desc": "Spawn Pokemon Rare pribadimu"},
    "ultraball":   {"price": 600,  "emoji": "🟡", "desc": "Spawn Pokemon Epic/Legendary pribadimu"},
    "masterball":  {"price": 5000, "emoji": "🟣", "desc": "Spawn Pokemon Mythical/Ultra Beast pribadimu"},
    # Potions
    "potion":      {"price": 150,  "emoji": "💊", "desc": "Pulihkan 50 HP Pokemon"},
    "superpotion": {"price": 400,  "emoji": "💉", "desc": "Pulihkan 150 HP Pokemon"},
    "maxpotion":   {"price": 1200, "emoji": "🧪", "desc": "Pulihkan HP penuh"},
    "revive":      {"price": 800,  "emoji": "💫", "desc": "Hidupkan Pokemon yang pingsan"},
    # Boosters
    "luckycharm":  {"price": 2000, "emoji": "🍀", "desc": "+5% Shiny rate (1 hari)"},
    "expbooster":  {"price": 1500, "emoji": "⚡", "desc": "2x EXP (1 hari)"},
    # TM (Technical Machine) — beli juga via /tmshop
    "tm_common":   {"price": 500,   "emoji": "📀", "desc": "TM Common — gacha move dasar"},
    "tm_rare":     {"price": 1500,  "emoji": "💿", "desc": "TM Rare — gacha move menengah"},
    "tm_epic":     {"price": 4000,  "emoji": "💾", "desc": "TM Epic — gacha move epik"},
    "tm_legendary":{"price": 10000, "emoji": "📼", "desc": "TM Legendary — gacha move ultimate"},
}

# ── Type chart (attacker → {defender: multiplier}) ───────────────────────────
TYPE_CHART: dict[str, dict[str, float]] = {
    "fire":     {"grass": 2.0, "ice": 2.0, "bug": 2.0, "steel": 2.0,
                 "water": 0.5, "rock": 0.5, "fire": 0.5, "dragon": 0.5},
    "water":    {"fire": 2.0, "ground": 2.0, "rock": 2.0,
                 "water": 0.5, "grass": 0.5, "dragon": 0.5},
    "grass":    {"water": 2.0, "ground": 2.0, "rock": 2.0,
                 "fire": 0.5, "grass": 0.5, "poison": 0.5,
                 "flying": 0.5, "bug": 0.5, "dragon": 0.5, "steel": 0.5},
    "electric": {"water": 2.0, "flying": 2.0,
                 "grass": 0.5, "electric": 0.5, "dragon": 0.5, "ground": 0.0},
    "ice":      {"grass": 2.0, "ground": 2.0, "flying": 2.0, "dragon": 2.0,
                 "fire": 0.5, "water": 0.5, "ice": 0.5, "steel": 0.5},
    "fighting": {"normal": 2.0, "ice": 2.0, "rock": 2.0, "dark": 2.0, "steel": 2.0,
                 "poison": 0.5, "flying": 0.5, "psychic": 0.5,
                 "bug": 0.5, "fairy": 0.5, "ghost": 0.0},
    "poison":   {"grass": 2.0, "fairy": 2.0,
                 "poison": 0.5, "ground": 0.5, "rock": 0.5, "ghost": 0.5, "steel": 0.0},
    "ground":   {"fire": 2.0, "electric": 2.0, "poison": 2.0, "rock": 2.0, "steel": 2.0,
                 "grass": 0.5, "bug": 0.5, "flying": 0.0},
    "flying":   {"grass": 2.0, "fighting": 2.0, "bug": 2.0,
                 "electric": 0.5, "rock": 0.5, "steel": 0.5},
    "psychic":  {"fighting": 2.0, "poison": 2.0,
                 "psychic": 0.5, "steel": 0.5, "dark": 0.0},
    "bug":      {"grass": 2.0, "psychic": 2.0, "dark": 2.0,
                 "fire": 0.5, "fighting": 0.5, "flying": 0.5,
                 "ghost": 0.5, "steel": 0.5, "fairy": 0.5},
    "rock":     {"fire": 2.0, "ice": 2.0, "flying": 2.0, "bug": 2.0,
                 "fighting": 0.5, "ground": 0.5, "steel": 0.5},
    "ghost":    {"psychic": 2.0, "ghost": 2.0,
                 "dark": 0.5, "normal": 0.0},
    "dragon":   {"dragon": 2.0, "steel": 0.5, "fairy": 0.0},
    "dark":     {"psychic": 2.0, "ghost": 2.0,
                 "fighting": 0.5, "dark": 0.5, "fairy": 0.5},
    "steel":    {"ice": 2.0, "rock": 2.0, "fairy": 2.0,
                 "fire": 0.5, "water": 0.5, "electric": 0.5, "steel": 0.5},
    "fairy":    {"fighting": 2.0, "dragon": 2.0, "dark": 2.0,
                 "fire": 0.5, "poison": 0.5, "steel": 0.5},
    "normal":   {"rock": 0.5, "steel": 0.5, "ghost": 0.0},
}

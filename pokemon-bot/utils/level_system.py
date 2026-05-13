def exp_needed(level: int) -> int:
    return level * 100


def get_level_progress_bar(exp: int, level: int, length: int = 10) -> str:
    needed = exp_needed(level)
    filled = int((exp / needed) * length) if needed > 0 else 0
    bar = "█" * filled + "░" * (length - filled)
    return f"[{bar}] {exp}/{needed} EXP"


def get_rank_title(level: int) -> str:
    if level >= 50:
        return "🏆 Pokemon Master"
    elif level >= 40:
        return "💎 Elite Trainer"
    elif level >= 30:
        return "🥇 Expert Trainer"
    elif level >= 20:
        return "🥈 Veteran Trainer"
    elif level >= 10:
        return "🥉 Trainer"
    else:
        return "🌱 Rookie Trainer"

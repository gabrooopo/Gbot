"""Store levels: what a level gives. All the numbers are in _config.py."""
from ._config import (
    LOTTERY_MAX_WEIGHT,
    LUCK_MAX_CHANCE,
    LUCK_PRICE,
    MAX_LEVEL,
    WORK_COOLDOWN_MIN,
    WORK_MAX_PAY,
    WORK_MIN_PERCENT,
    WORK_PRICE,
)
from ._storage import win_chance


def work_stats(level: int):
    """-> (least pay, most pay, cooldown in seconds) for a work level."""
    top = WORK_MAX_PAY[level]
    return max(1, top * WORK_MIN_PERCENT // 100), top, WORK_COOLDOWN_MIN[level] * 60


def chance_at(level: int, base: float = None) -> float:
    """Coinflip win chance (0 to 1) at a luck level."""
    base = win_chance() if base is None else base
    if base >= LUCK_MAX_CHANCE:
        return base  # setluck already gave more than the store can
    return base + (LUCK_MAX_CHANCE - base) * level / MAX_LEVEL


def lottery_weight_at(level: int) -> float:
    return 1 + (LOTTERY_MAX_WEIGHT - 1) * level / MAX_LEVEL


def user_win_chance(u: dict) -> float:
    return chance_at(u["luck_level"])


def user_lottery_weight(u: dict) -> float:
    return lottery_weight_at(u["luck_level"])


def price_of(kind: str, next_level: int) -> int:
    return (WORK_PRICE if kind == "work" else LUCK_PRICE)[next_level]

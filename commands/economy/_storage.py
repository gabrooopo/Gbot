"""The economy data (money, levels, lotteries). It is kept in memory and saved in data.db.

`db` is the economy data kept in memory (saved in data.db). Every command file does
`from ._storage import get_user, save_db` and edits that same dict, then calls save_db().
"""
from core import database

from ._config import COINFLIP_WIN_CHANCE, START_BALANCE

db: dict = database.economy


def save_db() -> None:
    database.save()


def lotteries() -> dict:
    """Running lotteries (saved in the same place as the balances, so money and lottery
    always change together). Key "__lotteries__" is not a user."""
    return db.setdefault("__lotteries__", {})


def settings() -> dict:
    """Settings changed with commands (saved in data.db). Key "__settings__" is not a user."""
    return db.setdefault("__settings__", {})


def win_chance() -> float:
    """Coinflip win chance (0 to 1): the value set with setluck, else the default in _config."""
    return settings().get("coinflip_win_chance", COINFLIP_WIN_CHANCE)


def get_user(user_id: int) -> dict:
    u = db.setdefault(str(user_id), {})
    database.touched.add(str(user_id))  # so save_db() writes this user
    # old versions had a wallet + a bank: merge them into one balance
    if "wallet" in u or "bank" in u:
        u["balance"] = u.pop("wallet", 0) + u.pop("bank", 0)
    u.setdefault("balance", START_BALANCE)
    u.setdefault("last_daily", 0)
    u.setdefault("last_work", 0)
    u.setdefault("cf_times", [])  # when the last coinflips happened
    u.setdefault("cf_bonus", 0)   # extra coinflips given by admins (addflips)
    u.setdefault("work_level", 0)  # bought in the store (0 to 10)
    u.setdefault("luck_level", 0)  # bought in the store (0 to 10)
    u.setdefault("daily_count", 0)  # how many times the daily salary was claimed (for the streak bonus)
    return u

"""The owners / admins list and the restart state (saved in data.db, see core/database.py).

`data` and `admins` are created ONCE here and always modified in place, so every
file that does `from core.storage import data, admins` sees the same live objects.
After changing `data`, call `save_data()` (it saves the file AND rebuilds `admins`).
"""
from . import database

data: dict = database.data
for _key in ("owners", "low_admins", "mid_admins", "high_admins"):
    data.setdefault(_key, [])
data.setdefault("restarting", False)
data.setdefault("re-channel", None)
data.setdefault("re-id", None)

# everyone who counts as an admin (all tiers + owners)
admins: list = []


def rebuild_admins() -> None:
    combined = data["low_admins"] + data["mid_admins"] + data["high_admins"] + data["owners"]
    admins[:] = list(dict.fromkeys(combined))  # same list object, no duplicates


def save_data() -> None:
    database.save()
    rebuild_admins()


def is_restarting() -> bool:
    # older versions saved the string "True"
    return data.get("restarting") in (True, "True")


rebuild_admins()

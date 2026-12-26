"""data.db: everything the bot saves, in one SQLite file, written with aiosqlite.

Tables
    meta      key/value: the bot token ("token"), economy settings ("settings"), restart state ("state")
    admins    (user_id, tier)  tier = owner / high / mid / low
    users     one row per economy user: balance, cooldowns, store levels, coinflip times
    lotteries one row per running lottery

How the rest of the bot uses it (nothing else changed):
    * the data is loaded into memory at start, so reading is instant
          keys     {"dis1": token}
          data     owners / high_admins / mid_admins / low_admins + restart state   (core.storage)
          economy  {"<user id>": {...}, "__lotteries__": {...}, "__settings__": {...}}   (commands/economy)
    * code edits those dicts in place and calls save() (save_data() / save_db() do that)
    * save() finds what changed and a writer task writes ONLY that to data.db, in one transaction
      (a crash can never leave half of a change: money moves between users all-or-nothing)
    * the writer is started with start() in the bot's setup_hook and stopped with stop() in
      bot.close(), which writes everything that is still waiting before the bot ends

First start: if data.db does not exist, it is built from bot.json (the version before this one) or
from apikeys.json / data.json / economy.json when they exist. The old files are not touched.
Nothing here needs a running event loop to be imported, so the panel can import it too.

data.db has the bot token: it is in .gitignore, never upload it.
"""
import asyncio
import json
import os
import threading
from pathlib import Path

try:
    import aiosqlite
except ImportError:  # clear message instead of a long traceback
    raise SystemExit("aiosqlite is missing. Install it:  pip install aiosqlite")

from .config import BASE_DIR

DB_FILE = BASE_DIR / "data.db"
TOKEN_PLACEHOLDER = "PUT_YOUR_BOT_TOKEN_HERE"

TIERS = {"owners": "owner", "high_admins": "high", "mid_admins": "mid", "low_admins": "low"}
ADMIN_KEYS = tuple(TIERS)
USER_COLUMNS = ("balance", "last_daily", "last_work", "cf_bonus", "work_level", "luck_level")

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS admins (
    user_id INTEGER NOT NULL,
    tier    TEXT    NOT NULL,
    PRIMARY KEY (user_id, tier)
);
CREATE TABLE IF NOT EXISTS users (
    user_id    INTEGER PRIMARY KEY,
    balance    INTEGER NOT NULL DEFAULT 0,
    last_daily REAL    NOT NULL DEFAULT 0,
    last_work  REAL    NOT NULL DEFAULT 0,
    cf_bonus   INTEGER NOT NULL DEFAULT 0,
    work_level INTEGER NOT NULL DEFAULT 0,
    luck_level INTEGER NOT NULL DEFAULT 0,
    cf_times   TEXT    NOT NULL DEFAULT '[]',
    extra      TEXT    NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS lotteries (
    id   TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
"""

# ------------------------------------------------------------------ the data in memory
keys: dict = {}
data: dict = {}
economy: dict = {}
touched: set = set()          # economy user keys that were handed out (get_user) since the last save

_lock = threading.RLock()
_saved = {"users": {}, "lotteries": {}, "admins": None, "meta": {}}   # what data.db has now

# writer (runs in the bot's event loop)
_loop = None
_queue = None
_task = None
_conn = None
_pending = []                 # changes made before the writer started


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


# ------------------------------------------------------------------ memory <-> rows
def _user_row(uid: str, user: dict) -> tuple:
    extra = {k: v for k, v in user.items() if k not in USER_COLUMNS and k != "cf_times"}
    return (int(uid), *(user.get(c, 0) for c in USER_COLUMNS), _dumps(user.get("cf_times", [])), _dumps(extra))


def _user_from_row(row) -> dict:
    user = dict(zip(USER_COLUMNS, row[1:1 + len(USER_COLUMNS)]))
    user["cf_times"] = json.loads(row[1 + len(USER_COLUMNS)] or "[]")
    user.update(json.loads(row[2 + len(USER_COLUMNS)] or "{}"))
    return user


def _state_of(d: dict) -> dict:
    """Everything in `data` that is not an admin list (restart state and so on)."""
    return {k: v for k, v in d.items() if k not in ADMIN_KEYS}


def _admin_rows(d: dict) -> list:
    return [(int(uid), tier) for key, tier in TIERS.items() for uid in d.get(key, [])]


def _diff() -> list:
    """What changed in memory since the last save -> list of write operations."""
    ops = []
    with _lock:
        # money / levels
        known = _saved["users"]
        candidates = set(touched) | {k for k in economy if k.isdigit() and k not in known}
        touched.clear()
        for key in candidates:
            user = economy.get(key)
            if user is None or not key.isdigit():
                continue
            row = _user_row(key, user)
            text = _dumps(row)
            if known.get(key) != text:
                known[key] = text
                ops.append(("user", row))
        for key in [k for k in known if k not in economy]:    # a user whose data was deleted
            del known[key]
            ops.append(("user_del", int(key)))
        # lotteries
        lots = economy.get("__lotteries__", {})
        for lid, lot in lots.items():
            text = _dumps(lot)
            if _saved["lotteries"].get(lid) != text:
                _saved["lotteries"][lid] = text
                ops.append(("lottery", lid, text))
        for lid in [i for i in _saved["lotteries"] if i not in lots]:
            del _saved["lotteries"][lid]
            ops.append(("lottery_del", lid))
        # admins (the whole list is rewritten when it changes: it is tiny)
        admins = _admin_rows(data)
        if admins != _saved["admins"]:
            _saved["admins"] = admins
            ops.append(("admins", admins))
        # meta: token, settings, state
        meta = {"state": _dumps(_state_of(data)), "settings": _dumps(economy.get("__settings__", {}))}
        token = keys.get("dis1")
        if token:
            meta["token"] = token
        for key, value in meta.items():
            if _saved["meta"].get(key) != value:
                _saved["meta"][key] = value
                ops.append(("meta", key, value))
    return ops


# ------------------------------------------------------------------ writing
async def _apply(conn, ops: list) -> None:
    """Writes the operations in ONE transaction (all or nothing)."""
    try:
        for op in ops:
            kind = op[0]
            if kind == "user":
                await conn.execute(
                    "INSERT INTO users (user_id, balance, last_daily, last_work, cf_bonus, work_level, luck_level,"
                    " cf_times, extra) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET"
                    " balance=excluded.balance, last_daily=excluded.last_daily, last_work=excluded.last_work,"
                    " cf_bonus=excluded.cf_bonus, work_level=excluded.work_level, luck_level=excluded.luck_level,"
                    " cf_times=excluded.cf_times, extra=excluded.extra", op[1])
            elif kind == "user_del":
                await conn.execute("DELETE FROM users WHERE user_id = ?", (op[1],))
            elif kind == "lottery":
                await conn.execute("INSERT INTO lotteries (id, data) VALUES (?,?) ON CONFLICT(id) DO UPDATE SET"
                                   " data=excluded.data", (op[1], op[2]))
            elif kind == "lottery_del":
                await conn.execute("DELETE FROM lotteries WHERE id = ?", (op[1],))
            elif kind == "admins":
                await conn.execute("DELETE FROM admins")
                await conn.executemany("INSERT OR IGNORE INTO admins (user_id, tier) VALUES (?,?)", op[1])
            elif kind == "meta":
                await conn.execute("INSERT INTO meta (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET"
                                   " value=excluded.value", (op[1], op[2]))
        await conn.commit()
    except Exception:
        await conn.rollback()
        raise


async def _open():
    conn = await aiosqlite.connect(DB_FILE)
    await conn.execute("PRAGMA busy_timeout = 5000")   # wait if another process (the panel) writes
    await conn.execute("PRAGMA synchronous = FULL")
    return conn


def _run_in_thread(coro_function, *args):
    """Runs an async function to the end in its own thread and loop. Works anywhere, even when
    called from inside a running event loop. Returns its result (or raises its error)."""
    box = {}

    def target():
        try:
            box["value"] = asyncio.run(coro_function(*args))
        except BaseException as error:  # noqa: BLE001 - passed on to the caller
            box["error"] = error

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box.get("value")


async def _apply_standalone(ops: list) -> None:
    conn = await _open()
    try:
        await _apply(conn, ops)
    finally:
        await conn.close()


def save() -> None:
    """Call after changing keys / data / economy. Writes only what changed.
    With the writer running (the bot) it is queued; otherwise it is written right away."""
    ops = _diff()
    if not ops:
        return
    if _loop is not None and _loop.is_running():
        try:
            in_loop = asyncio.get_running_loop() is _loop
        except RuntimeError:
            in_loop = False
        if in_loop:
            _queue.put_nowait(ops)          # at once, so flush() sees it
        else:
            _loop.call_soon_threadsafe(_queue.put_nowait, ops)   # from another thread (the panel API)
    else:
        _pending.extend(ops)
        flush_blocking()


def flush_blocking() -> None:
    """Writes everything that is waiting, right now, without needing the bot's loop."""
    global _pending
    with _lock:
        ops, _pending = _pending, []
    if ops:
        try:
            _run_in_thread(_apply_standalone, ops)
        except Exception:
            with _lock:
                _pending = ops + _pending
            raise


async def _writer() -> None:
    while True:
        batch = list(await _queue.get())
        count = 1
        while not _queue.empty():          # several changes in a row -> one transaction
            batch.extend(_queue.get_nowait())
            count += 1
        try:
            await _apply(_conn, batch)
        except Exception as error:  # noqa: BLE001 - a failed write must not kill the writer
            _report(f"could not write data.db: {type(error).__name__}: {error}")
            _forget_saved_state()          # next save() writes everything again
        finally:
            for _ in range(count):
                _queue.task_done()


def _report(text: str) -> None:
    try:
        from .log import log
        log("ERROR", text)
    except Exception:  # noqa: BLE001
        print("ERROR", text)


def _forget_saved_state() -> None:
    """After a failed write: pretend nothing was saved, so the next save() rewrites it all."""
    with _lock:
        _saved["users"].clear()
        _saved["lotteries"].clear()
        _saved["admins"] = None
        _saved["meta"].clear()
        touched.update(k for k in economy if k.isdigit())


async def start() -> None:
    """Starts the writer in the running loop (called from the bot's setup_hook)."""
    global _loop, _queue, _task, _conn
    if _task is not None:
        return
    _conn = await _open()
    _queue = asyncio.Queue()
    _loop = asyncio.get_running_loop()
    _task = asyncio.create_task(_writer())
    with _lock:
        ops, _pending[:] = list(_pending), []
    if ops:
        _queue.put_nowait(ops)


async def flush() -> None:
    """Waits until everything is written."""
    save()
    if _queue is not None:
        await _queue.join()


async def stop() -> None:
    """Writes everything that is waiting and closes the file (called from bot.close())."""
    global _loop, _queue, _task, _conn
    if _task is None:
        return
    await flush()
    _task.cancel()
    try:
        await _task
    except asyncio.CancelledError:
        pass
    await _conn.close()
    _loop = _queue = _task = _conn = None


# ------------------------------------------------------------------ loading (once, at import)
async def _read_all() -> dict:
    conn = await _open()
    try:
        await conn.executescript(SCHEMA)
        await conn.commit()
        out = {}
        cur = await conn.execute("SELECT key, value FROM meta")
        out["meta"] = {k: v for k, v in await cur.fetchall()}
        await cur.close()
        cur = await conn.execute("SELECT user_id, tier FROM admins ORDER BY rowid")
        out["admins"] = await cur.fetchall()
        await cur.close()
        cur = await conn.execute("SELECT user_id, balance, last_daily, last_work, cf_bonus, work_level,"
                                 " luck_level, cf_times, extra FROM users")
        out["users"] = await cur.fetchall()
        await cur.close()
        cur = await conn.execute("SELECT id, data FROM lotteries")
        out["lotteries"] = await cur.fetchall()
        await cur.close()
        return out
    finally:
        await conn.close()


def _read_json(path: Path) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            value = json.load(f)
        return value if isinstance(value, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _old_files() -> tuple:
    """(keys, data, economy, names) from bot.json or from the oldest files, if they exist."""
    combined = _read_json(BASE_DIR / "bot.json")
    if combined:
        return combined.get("keys", {}), combined.get("data", {}), combined.get("economy", {}), ["bot.json"]
    names, parts = [], []
    for name in ("apikeys.json", "data.json", "economy.json"):
        part = _read_json(BASE_DIR / name)
        parts.append(part)
        if part:
            names.append(name)
    return parts[0], parts[1], parts[2], names


def _load() -> None:
    existed = DB_FILE.exists()
    stored = _run_in_thread(_read_all)
    keys.clear(); data.clear(); economy.clear()

    meta = stored["meta"]
    if meta.get("token"):
        keys["dis1"] = meta["token"]
    for key in ADMIN_KEYS:
        data[key] = []
    tier_key = {tier: key for key, tier in TIERS.items()}
    for uid, tier in stored["admins"]:
        if tier in tier_key and uid not in data[tier_key[tier]]:
            data[tier_key[tier]].append(uid)
    data.update(json.loads(meta.get("state", "{}")))
    economy["__settings__"] = json.loads(meta.get("settings", "{}"))
    economy["__lotteries__"] = {lid: json.loads(text) for lid, text in stored["lotteries"]}
    for row in stored["users"]:
        economy[str(row[0])] = _user_from_row(row)

    # what data.db has now: the first save() then writes only real changes
    with _lock:
        _saved["users"] = {k: _dumps(_user_row(k, u)) for k, u in economy.items() if k.isdigit()}
        _saved["lotteries"] = {lid: _dumps(lot) for lid, lot in economy["__lotteries__"].items()}
        _saved["admins"] = _admin_rows(data)
        _saved["meta"] = dict(meta)

    if not existed:
        old_keys, old_data, old_economy, names = _old_files()
        if names:
            if old_keys.get("dis1") and old_keys["dis1"] != TOKEN_PLACEHOLDER:
                keys["dis1"] = old_keys["dis1"]
            for key in ADMIN_KEYS:
                data[key] = list(old_data.get(key, []))
            data.update({k: v for k, v in old_data.items() if k not in ADMIN_KEYS})
            economy.update({k: v for k, v in old_economy.items() if k != "__lotteries__"})
            economy["__lotteries__"] = dict(old_economy.get("__lotteries__", {}))
            economy.setdefault("__settings__", {})
            touched.update(k for k in economy if k.isdigit())
            print("data.db created from: " + ", ".join(names) + " (the old files were not touched)")
        save()   # creates the first rows


_load()

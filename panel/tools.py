"""Tools behind the panel pages: the file editor, banned words, log, backups, settings.

stdlib only (the panel never needs discord.py or aiosqlite). Everything works on files inside the
project folder. Secrets are walled off: the panel cannot read, write or download data.db,
panel_config.json, bot.json, apikeys.json, data.json, economy.json or log files through the editor.
"""
import io
import sys
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile
from pathlib import Path

from .config import BASE_DIR

if str(BASE_DIR) not in sys.path:      # core/sounds.py (stdlib only) is shared with the bot
    sys.path.insert(0, str(BASE_DIR))
from core import sounds  # noqa: E402

BACKUP_DIR = BASE_DIR / "panel_backups"
DB_FILE = BASE_DIR / "data.db"
LOG_FILE = BASE_DIR / "log.log"

MAX_FILE = 1_000_000            # the editor opens text files up to 1 MB
KEEP_BACKUPS = 30               # old versions kept for every file
MAX_LIST = 3000

# never walked into
SKIP_DIRS = {"__pycache__", ".git", "panel_backups", ".venv", "venv", "env", "node_modules", ".idea", ".vscode"}
# files that hold secrets or live data: not listed, not readable, not writable
SECRET_NAMES = {"data.db", "panel_config.json", "bot.json", "apikeys.json", "data.json", "economy.json"}
SECRET_PREFIXES = ("data.db", "log.log", "bot.json.", "panel_config.json", "site_accounts.db", ".env")
TEXT_EXT = {".py", ".md", ".txt", ".json", ".html", ".css", ".js", ".yml", ".yaml", ".toml", ".ini",
            ".cfg", ".csv", ".service", ".sh", ".example"}
TEXT_NAMES = {".gitignore", "LICENSE", "Procfile"}

WORD_FILES = {"en": "en.txt", "ar": "ar.txt"}
BACKUP_NAME = re.compile(r"^\d{8}-\d{6}-\d{3}\.bak$")

_write_lock = threading.Lock()


class ToolError(Exception):
    def __init__(self, status: int, message: str, **extra):
        super().__init__(message)
        self.status, self.message, self.extra = status, message, extra


# ====================================================================== paths
def _is_secret(name: str) -> bool:
    return name in SECRET_NAMES or name.startswith(SECRET_PREFIXES)


def _is_text_name(name: str) -> bool:
    return name in TEXT_NAMES or Path(name).suffix.lower() in TEXT_EXT


def clean_path(rel, must_edit: bool = True) -> tuple:
    """Checks a path that came from the browser. -> (absolute Path, "a/b/c.py").
    Rejects anything outside the project, hidden folders, secrets and non-text files."""
    if not isinstance(rel, str) or not rel.strip():
        raise ToolError(400, "اسم الملف فاضي")
    rel = rel.strip()
    if len(rel) > 240 or "\x00" in rel or "\\" in rel or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        raise ToolError(400, "مسار غير مسموح")
    parts = rel.split("/")
    for i, part in enumerate(parts):
        if part in ("", ".", "..") or part.endswith((" ", ".")) and part not in (".gitignore",):
            raise ToolError(400, "مسار غير مسموح")
        if part in SKIP_DIRS or (part.startswith(".") and not (i == len(parts) - 1 and part in TEXT_NAMES)):
            raise ToolError(403, "هذا المجلد مخفي ومحمي")
    name = parts[-1]
    if _is_secret(name):
        raise ToolError(403, "هذا الملف فيه بيانات سرية، اللوحة ما تفتحه أبداً")
    if must_edit and not _is_text_name(name):
        raise ToolError(415, "اللوحة تفتح الملفات النصية فقط (py, md, txt, json, html, css, js ...)")
    base = BASE_DIR.resolve()
    target = (BASE_DIR.joinpath(*parts)).resolve()
    if target != base and base not in target.parents:
        raise ToolError(403, "مسار خارج المشروع")
    return BASE_DIR.joinpath(*parts), "/".join(parts)


# ====================================================================== backups
def _backup_folder(rel: str) -> Path:
    return BACKUP_DIR.joinpath(*rel.split("/"))


def _backup(abs_path: Path, rel: str) -> str:
    """Keeps a copy of the file as it is now. -> backup name"""
    folder = _backup_folder(rel)
    folder.mkdir(parents=True, exist_ok=True)
    now = time.time()
    name = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + f"-{int(now * 1000) % 1000:03d}.bak"
    shutil.copyfile(abs_path, folder / name)
    old = sorted(p for p in folder.iterdir() if BACKUP_NAME.match(p.name))
    for stale in old[:-KEEP_BACKUPS]:
        try:
            stale.unlink()
        except OSError:
            pass
    return name


def list_backups(rel) -> dict:
    _, rel = clean_path(rel)
    folder = _backup_folder(rel)
    items = []
    if folder.is_dir():
        for p in sorted((p for p in folder.iterdir() if BACKUP_NAME.match(p.name)), reverse=True):
            st = p.stat()
            items.append({"name": p.name, "size": st.st_size, "time": st.st_mtime})
    return {"path": rel, "backups": items}


# ====================================================================== files
def list_files() -> dict:
    files, deleted = [], []
    base = str(BASE_DIR)
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            if _is_secret(name) or not _is_text_name(name):
                continue
            full = os.path.join(dirpath, name)
            try:
                st = os.stat(full)
            except OSError:
                continue
            rel = os.path.relpath(full, base).replace(os.sep, "/")
            files.append({"path": rel, "size": st.st_size, "time": st.st_mtime, "big": st.st_size > MAX_FILE})
            if len(files) >= MAX_LIST:
                break
    if BACKUP_DIR.is_dir():
        for dirpath, _dirs, names in os.walk(BACKUP_DIR):
            if any(BACKUP_NAME.match(n) for n in names):
                rel = os.path.relpath(dirpath, BACKUP_DIR).replace(os.sep, "/")
                if not (BASE_DIR / rel).is_file():
                    deleted.append(rel)
    return {"files": files, "deleted": sorted(deleted)}


def _decode(raw: bytes) -> str:
    if len(raw) > MAX_FILE:
        raise ToolError(413, "الملف أكبر من 1 ميغا، افتحه بالتيرمنال")
    if b"\x00" in raw:
        raise ToolError(415, "هذا ملف ثنائي مو نصي")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ToolError(415, "الملف مو بترميز UTF-8")


def read_file(rel, backup=None) -> dict:
    abs_path, rel = clean_path(rel)
    if backup is not None:
        if not BACKUP_NAME.match(str(backup)):
            raise ToolError(400, "اسم النسخة غلط")
        abs_path = _backup_folder(rel) / backup
    if not abs_path.is_file():
        raise ToolError(404, "الملف مو موجود")
    raw = abs_path.read_bytes()
    text = _decode(raw)
    crlf = "\r\n" in text
    if crlf:
        text = text.replace("\r\n", "\n")
    st = abs_path.stat()
    return {"path": rel, "content": text, "size": st.st_size, "time": st.st_mtime,
            "eol": "crlf" if crlf else "lf", "backup": backup}


def _check_syntax(rel: str, text: str) -> None:
    """Python and JSON are checked before saving, so a typo can't take the bot down."""
    suffix = Path(rel).suffix.lower()
    if suffix == ".py":
        try:
            compile(text, rel, "exec", dont_inherit=True)
        except SyntaxError as e:
            raise ToolError(422, f"خطأ بايثون بالسطر {e.lineno}: {e.msg}", check_failed=True, line=e.lineno or 1)
        except ValueError as e:
            raise ToolError(422, f"خطأ بالملف: {e}", check_failed=True)
    elif suffix == ".json":
        import json
        try:
            json.loads(text)
        except json.JSONDecodeError as e:
            raise ToolError(422, f"خطأ JSON بالسطر {e.lineno}: {e.msg}", check_failed=True, line=e.lineno)


def _atomic_write(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".panel-", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if target.exists():
            try:
                shutil.copymode(target, tmp)
            except OSError:
                pass
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_file(rel, content, check: bool = True, create: bool = False, eol: str = "lf") -> dict:
    abs_path, rel = clean_path(rel)
    if not isinstance(content, str):
        raise ToolError(400, "المحتوى لازم يكون نص")
    if eol == "crlf":
        content = content.replace("\r\n", "\n").replace("\n", "\r\n")
    data = content.encode("utf-8")
    if len(data) > MAX_FILE:
        raise ToolError(413, "المحتوى أكبر من 1 ميغا")
    with _write_lock:
        exists = abs_path.is_file()
        if abs_path.is_dir():
            raise ToolError(409, "هذا الاسم مجلد")
        if not exists and not create:
            raise ToolError(404, "الملف مو موجود")
        if exists and create:
            raise ToolError(409, "فيه ملف بنفس الاسم")
        if check:
            _check_syntax(rel, content.replace("\r\n", "\n"))
        backup = None
        if exists:
            if abs_path.read_bytes() == data:
                return {"saved": True, "unchanged": True, "size": len(data)}
            backup = _backup(abs_path, rel)
        _atomic_write(abs_path, data)
    return {"saved": True, "size": len(data), "backup": backup, "time": time.time()}


def delete_file(rel) -> dict:
    abs_path, rel = clean_path(rel)
    with _write_lock:
        if not abs_path.is_file():
            raise ToolError(404, "الملف مو موجود")
        _backup(abs_path, rel)           # a deleted file can be brought back from "deleted files"
        abs_path.unlink()
    return {"deleted": rel}


def rename_file(rel, to) -> dict:
    src, rel = clean_path(rel)
    dst, to = clean_path(to)
    with _write_lock:
        if not src.is_file():
            raise ToolError(404, "الملف مو موجود")
        if dst.exists():
            raise ToolError(409, "فيه ملف بالاسم الجديد")
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.rename(src, dst)
    return {"path": to}


def restore_file(rel, name) -> dict:
    abs_path, rel = clean_path(rel)
    if not BACKUP_NAME.match(str(name)):
        raise ToolError(400, "اسم النسخة غلط")
    source = _backup_folder(rel) / name
    if not source.is_file():
        raise ToolError(404, "النسخة مو موجودة")
    data = source.read_bytes()
    with _write_lock:
        if abs_path.is_file():
            _backup(abs_path, rel)       # what is there now is kept too
        _atomic_write(abs_path, data)
    return {"restored": rel, "size": len(data)}


# ====================================================================== banned words
def read_words(lang) -> dict:
    if lang not in WORD_FILES:
        raise ToolError(400, "لغة غلط")
    path = BASE_DIR / WORD_FILES[lang]
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        text = ""
    return {"lang": lang, "content": text, "count": _count_words(text)}


def _count_words(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#"))


def write_words(lang, content) -> dict:
    if lang not in WORD_FILES:
        raise ToolError(400, "لغة غلط")
    if not isinstance(content, str):
        raise ToolError(400, "المحتوى لازم يكون نص")
    lines = [line.rstrip() for line in content.replace("\r\n", "\n").split("\n")]
    text = "\n".join(lines).strip("\n") + "\n" if any(lines) else ""
    if len(text.encode("utf-8")) > MAX_FILE:
        raise ToolError(413, "القائمة كبيرة")
    path = BASE_DIR / WORD_FILES[lang]
    with _write_lock:
        if path.is_file():
            if path.read_text(encoding="utf-8") == text:
                return {"saved": True, "count": _count_words(text), "unchanged": True}
            _backup(path, WORD_FILES[lang])
        _atomic_write(path, text.encode("utf-8"))
    return {"saved": True, "count": _count_words(text)}


# ====================================================================== log
def tail_log(lines: int = 300, query: str = "") -> dict:
    lines = max(10, min(int(lines), 2000))
    if not LOG_FILE.is_file():
        return {"exists": False, "lines": [], "size": 0}
    size = LOG_FILE.stat().st_size
    with open(LOG_FILE, "rb") as f:
        f.seek(max(0, size - 600_000))
        raw = f.read()
    rows = raw.decode("utf-8", errors="replace").splitlines()
    if size > 600_000 and rows:
        rows = rows[1:]                                  # the first line is cut in half
    query = (query or "").strip().lower()[:100]
    if query:
        rows = [r for r in rows if query in r.lower()]
    return {"exists": True, "lines": rows[-lines:], "size": size}


# ====================================================================== downloads
def _strip_token(path: str) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.execute("DELETE FROM meta WHERE key = 'token'")
        conn.commit()
        conn.execute("VACUUM")
    except sqlite3.Error:
        pass
    finally:
        conn.close()


def database_copy() -> tuple:
    """A consistent copy of data.db (made with sqlite's own backup, safe while the bot writes).
    The bot token is removed from the copy. -> (path of a temp file, download name)"""
    if not DB_FILE.is_file():
        raise ToolError(404, "ما فيه data.db بعد")
    folder = tempfile.mkdtemp(prefix="panel-db-")
    out = os.path.join(folder, "data-backup.db")
    src = sqlite3.connect(f"file:{DB_FILE}?mode=ro", uri=True, timeout=5)
    dst = sqlite3.connect(out)
    try:
        src.backup(dst)
    except sqlite3.Error as e:
        raise ToolError(500, f"ما قدرت أنسخ data.db: {e}")
    finally:
        dst.close()
        src.close()
    _strip_token(out)
    return out, time.strftime("data-%Y%m%d-%H%M.db")


def project_zip() -> tuple:
    """The project's text files as a zip (no secrets, no data). -> (bytes, download name)"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for item in list_files()["files"]:
            if not item["big"]:
                z.write(BASE_DIR / item["path"], item["path"])
    return buf.getvalue(), time.strftime("project-%Y%m%d-%H%M.zip")


# ====================================================================== soundboard
def _sound_error(e: Exception) -> ToolError:
    if isinstance(e, FileNotFoundError):
        return ToolError(404, str(e))
    if isinstance(e, FileExistsError):
        return ToolError(409, str(e))
    return ToolError(400, str(e))


def sounds_list() -> dict:
    return {"sounds": sounds.list_sounds(), "ffmpeg": shutil.which("ffmpeg") is not None,
            "max_mb": sounds.MAX_SIZE // 1048576}


def sound_save(name, data: bytes, overwrite: bool) -> dict:
    try:
        return sounds.save(name, data, overwrite)
    except (ValueError, FileExistsError) as e:
        raise _sound_error(e)


def sound_rename(name, to) -> dict:
    try:
        return sounds.rename(name, to)
    except (ValueError, FileExistsError, FileNotFoundError) as e:
        raise _sound_error(e)


def sound_delete(name) -> dict:
    try:
        sounds.delete(name)
    except (ValueError, FileNotFoundError) as e:
        raise _sound_error(e)
    return {"deleted": str(name)}


def sound_file(name) -> Path:
    try:
        return sounds.path_of(name)
    except (ValueError, FileNotFoundError) as e:
        raise _sound_error(e)


# ====================================================================== settings
def _meta_conn(write: bool = False):
    if not DB_FILE.is_file():
        return None
    mode = "rw" if write else "ro"
    return sqlite3.connect(f"file:{DB_FILE}?mode={mode}", uri=True, timeout=5)


def info() -> dict:
    out = {"python": sys.version.split()[0], "token_set": False, "owners": None, "db_size": 0,
           "log_size": LOG_FILE.stat().st_size if LOG_FILE.is_file() else 0}
    conn = _meta_conn()
    if conn is not None:
        try:
            out["db_size"] = DB_FILE.stat().st_size
            row = conn.execute("SELECT 1 FROM meta WHERE key = 'token' AND value != ''").fetchone()
            out["token_set"] = bool(row)
            out["owners"] = conn.execute("SELECT COUNT(*) FROM admins WHERE tier = 'owner'").fetchone()[0]
            out["users"] = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        except sqlite3.Error:
            pass
        finally:
            conn.close()
    return out


def set_token(token) -> dict:
    """Saves a new bot token in data.db. Only while the bot is stopped (the caller checks)."""
    token = str(token or "").strip().strip('"').strip("'")
    if token.lower().startswith("bot "):
        token = token[4:].strip()
    if len(token) < 30 or len(token) > 200 or re.search(r"\s", token):
        raise ToolError(400, "هذا مو شكل توكن ديسكورد")
    conn = _meta_conn(write=True)
    if conn is None:
        raise ToolError(409, "ما فيه data.db بعد. شغّل البوت مرة وحدة وأدخل التوكين بالكونسول")
    try:
        conn.execute("INSERT INTO meta (key, value) VALUES ('token', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                     (token,))
        conn.commit()
    except sqlite3.Error as e:
        raise ToolError(500, f"ما قدرت أحفظ التوكين: {e}")
    finally:
        conn.close()
    return {"ok": True}

"""The soundboard: mp3 files in the sounds/ folder. The file name IS the sound's name
(sounds/boom.mp3 -> "boom"), so you can also drop mp3 files in the folder by hand.

stdlib only (the panel uses it too, without discord.py).  Messages are Arabic because the
panel is the main place that shows them.
"""
import re
import unicodedata
from pathlib import Path

SOUNDS_DIR = Path(__file__).resolve().parent.parent / "sounds"
MAX_SIZE = 25 * 1024 * 1024     # 25 MB per file
MAX_COUNT = 500
NAME_MAX = 60
_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')


def clean_name(raw) -> str:
    """The name the person typed -> a safe sound name (it becomes a file name)."""
    name = unicodedata.normalize("NFC", str(raw or ""))
    name = _BAD.sub(" ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if name.lower().endswith(".mp3"):
        name = name[:-4].strip(" .")
    if not name:
        raise ValueError("اكتب اسم للصوت")
    if len(name) > NAME_MAX:
        raise ValueError(f"الاسم أطول من {NAME_MAX} حرف")
    return name


def looks_like_mp3(data: bytes) -> bool:
    """ID3 tag at the start, or an MPEG audio frame header (11 sync bits) near the start."""
    if data[:3] == b"ID3":
        return True
    head = data[:8192]
    return any(head[i] == 0xFF and (head[i + 1] & 0xE0) == 0xE0 for i in range(len(head) - 1))


def _files() -> list:
    if not SOUNDS_DIR.is_dir():
        return []
    return sorted((p for p in SOUNDS_DIR.iterdir() if p.is_file() and p.suffix.lower() == ".mp3"),
                  key=lambda p: p.stem.casefold())


def find(name):
    """The file of a sound (case-insensitive, Android storage ignores case), or None."""
    try:
        key = clean_name(name).casefold()
    except ValueError:
        return None
    for p in _files():
        if p.stem.casefold() == key:
            return p
    return None


def path_of(name) -> Path:
    path = find(name)
    if path is None:
        raise FileNotFoundError(f"الصوت «{name}» مو موجود")
    return path


def list_sounds() -> list:
    out = []
    for p in _files():
        st = p.stat()
        out.append({"name": p.stem, "size": st.st_size, "time": st.st_mtime})
    return out


def save(name, data: bytes, overwrite: bool = False) -> dict:
    name = clean_name(name)
    if not data:
        raise ValueError("الملف فاضي")
    if len(data) > MAX_SIZE:
        raise ValueError(f"الملف أكبر من {MAX_SIZE // 1048576} ميغا")
    if not looks_like_mp3(data):
        raise ValueError("هذا مو ملف mp3")
    existing = find(name)
    if existing is not None and not overwrite:
        raise FileExistsError(f"فيه صوت بنفس الاسم «{existing.stem}»")
    if existing is None and len(_files()) >= MAX_COUNT:
        raise ValueError(f"وصلت الحد ({MAX_COUNT} صوت)")
    SOUNDS_DIR.mkdir(exist_ok=True)
    target = existing or (SOUNDS_DIR / f"{name}.mp3")
    tmp = target.with_name(f".{target.stem}.part")
    tmp.write_bytes(data)
    tmp.replace(target)             # the old file is never half written
    return {"name": target.stem, "size": len(data)}


def rename(old, new) -> dict:
    src = path_of(old)
    new = clean_name(new)
    other = find(new)
    if other is not None and other != src:
        raise FileExistsError(f"فيه صوت بنفس الاسم «{other.stem}»")
    dst = SOUNDS_DIR / f"{new}.mp3"
    src.replace(dst)
    return {"name": dst.stem}


def delete(name) -> None:
    path_of(name).unlink()

"""Banned words: en.txt (English) and ar.txt (Arabic), one word or phrase per line.

    from core.wordfilter import find_banned
    lang = find_banned("some text")      # -> "en", "ar" or None

Whole words only, so a banned word never hits the middle of a normal word ("class" is fine).
Arabic is normalised first (tashkeel, tatweel, alef/ya/hamza variants, stretched letters),
so a trick with stretched letters or spaces between them is still caught.
"""
import re

from .config import BASE_DIR

_TASHKEEL = re.compile("[\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")  # marks + tatweel
_ARABIC = re.compile("[\u0600-\u06ff]")
_AR_MAP = str.maketrans({"\u0623": "\u0627", "\u0625": "\u0627", "\u0622": "\u0627", "\u0671": "\u0627", "\u0649": "\u064a", "\u0626": "\u064a", "\u0624": "\u0648", "\u0629": "\u0647", "\u06a9": "\u0643", "\u06cc": "\u064a", "\u06af": "\u0643", "\u0686": "\u062c", "\u067e": "\u0628", "\u06a4": "\u0641"})   # alef/ya/hamza variants and Persian letters -> Arabic
_REPEAT = re.compile(r"(.)\1{2,}")                       # aaa -> a


def norm_ar(text: str) -> str:
    text = _TASHKEEL.sub("", text).translate(_AR_MAP)
    return _REPEAT.sub(r"\1", text)


def norm_en(text: str) -> str:
    return _REPEAT.sub(r"\1\1", text.lower())             # keep double letters, cut longer runs


def _read(name: str) -> list:
    try:
        with open(BASE_DIR / name, "r", encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip() and not line.startswith("#")]
    except FileNotFoundError:
        return []


def _build(items: list, normalise, boundary: str):
    cleaned = sorted({" ".join(normalise(i).split()) for i in items if i.strip()}, key=len, reverse=True)
    cleaned = [c for c in cleaned if c]
    if not cleaned:
        return None
    body = "|".join(re.escape(c).replace(r"\ ", r"\s+") for c in cleaned)
    return re.compile(rf"(?<!{boundary})(?:{body})(?!{boundary})")


EN_WORDS = _read("en.txt")
AR_WORDS = _read("ar.txt")
_EN = _build(EN_WORDS, norm_en, r"[a-z0-9]")
_AR = _build(AR_WORDS, norm_ar, "[\\u0600-\\u06ff]")


def reload() -> None:
    global EN_WORDS, AR_WORDS, _EN, _AR
    EN_WORDS, AR_WORDS = _read("en.txt"), _read("ar.txt")
    _EN, _AR = _build(EN_WORDS, norm_en, r"[a-z0-9]"), _build(AR_WORDS, norm_ar, "[\\u0600-\\u06ff]")


def find_banned(text: str):
    """"en" / "ar" if the text has a banned word, else None."""
    if not text:
        return None
    if _AR is not None and _ARABIC.search(text) and _AR.search(norm_ar(text)):
        return "ar"
    if _EN is not None and _EN.search(norm_en(text)):
        return "en"
    return None

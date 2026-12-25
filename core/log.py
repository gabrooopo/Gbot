"""One place for console messages, so everything the bot does is printed the same way:

    12:30:05 MSG    My Server/#general | GBR (123456): hello
    12:30:09 CMD    My Server/#general | GBR (123456) used !daily
    12:30:09 ECO    GBR (123456) daily +500 (balance 600)

    from core.log import log, who, where
    log("ECO", f"{who(user)} did something")

Kinds: BOT MSG EDIT DEL BLOCK CMD SLASH ECO LOTTERY ADMIN MOD JOIN LEAVE PANEL ERROR
Text from users is cleaned (one line, cut at 300 characters). Messages that contain a banned
word are NEVER printed, use hide_banned() for any user text you log.
"""
import logging
import re
import time
from logging.handlers import RotatingFileHandler

from rich.console import Console
from rich.markup import escape

from .config import BASE_DIR
from .wordfilter import find_banned

# everything is also saved in log.log (plain text, with the date; at 5 MB it moves to log.log.1, .2, .3)
LOG_FILE = BASE_DIR / "log.log"
_file = logging.getLogger("botlog")
_file.setLevel(logging.INFO)
_file.propagate = False
if not _file.handlers:
    try:
        _handler = RotatingFileHandler(LOG_FILE, maxBytes=5_000_000, backupCount=3, encoding="utf-8")
        _handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
        _file.addHandler(_handler)
    except OSError:
        pass  # can't write the file (read-only folder?): the console still works

console = Console(emoji=False, highlight=False)  # no :smile: -> emoji, no auto colouring of numbers

COLORS = {
    "BOT": "bold green", "MSG": "white", "EDIT": "yellow", "DEL": "dim", "BLOCK": "bold red",
    "CMD": "cyan", "SLASH": "cyan", "ECO": "bold yellow", "LOTTERY": "magenta", "ADMIN": "bold magenta",
    "MOD": "red", "JOIN": "green", "LEAVE": "green", "PANEL": "blue", "ERROR": "bold red",
}
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
# ids of messages the word filter deleted (so on_message_delete does not log them a second time)
filter_deleted = set()


def clean(text, limit: int = 300) -> str:
    text = _CONTROL.sub(" ", str(text)).strip()
    return text if len(text) <= limit else text[:limit] + "..."


def hide_banned(text) -> str:
    """The text itself, or a placeholder if it has a banned word (those are never shown)."""
    return "[hidden: banned word]" if find_banned(str(text)) else str(text)


def who(user) -> str:
    """'Name (id)' for a member/user object, or 'user <id>' for a bare id."""
    if isinstance(user, int):
        return f"user {user}"
    return f"{getattr(user, 'display_name', None) or user.name} ({user.id})"


def where(channel) -> str:
    """'Server/#channel' or 'DM'."""
    if channel is None:
        return "?"
    guild = getattr(channel, "guild", None)
    if guild is None:
        return "DM"
    return f"{guild.name}/#{channel.name}"


def log(kind: str, text) -> None:
    color = COLORS.get(kind, "white")
    stamp = time.strftime("%H:%M:%S")
    _file.info(f"{kind:<7} {clean(text)}")
    console.print(f"[dim]{stamp}[/dim] [{color}]{kind:<7}[/{color}] {escape(clean(text))}", soft_wrap=True)

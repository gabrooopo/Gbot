"""First start: if there is no bot token or no owner yet, asks for them in the terminal
(no crash), saves them in data.db and the bot starts.

    from core.setup import ensure_setup
    ensure_setup()        # main.py calls this before the bot starts

It works in the panel too: the question shows in the panel console and you answer in the
box under the console.
"""
import sys

from .database import TOKEN_PLACEHOLDER, keys
from .storage import data, save_data


def _ask(question: str) -> str:
    print(question, flush=True)
    if sys.stdin.isatty():
        print("> ", end="", flush=True)
    else:
        # started by the panel: this line tells the panel to show the answer box
        print("[waiting for your answer: type it in the box under the console]", flush=True)
    try:
        return input().strip()
    except EOFError:
        raise SystemExit(
            "\nSetup needs an answer, but nothing can type here.\n"
            "Run  python main.py  in a terminal once (or answer in the panel console)."
        )


def _clean_token(text: str) -> str:
    text = text.strip().strip('"').strip("'").strip()
    return text[4:].strip() if text.lower().startswith("bot ") else text


def _looks_like_token(text: str) -> bool:
    return len(text) >= 50 and text.count(".") == 2 and " " not in text


def ask_owner() -> int:
    while True:
        text = _ask("Your Discord user ID (the owner). Discord: Settings > Advanced > Developer Mode, "
                    "then right click your name > Copy User ID:")
        if text.isdigit() and 15 <= len(text) <= 20:
            return int(text)
        print("That is not a user ID (it is a number with 17 to 19 digits). Try again.")


def ask_token() -> str:
    while True:
        text = _clean_token(_ask("Your bot token (Discord Developer Portal > your app > Bot > Reset Token):"))
        if _looks_like_token(text):
            return text
        if text and _ask("That does not look like a bot token. Use it anyway? (y/n)").lower() in ("y", "yes"):
            return text
        print("Try again.")


def ensure_setup() -> None:
    need_token = not keys.get("dis1") or keys["dis1"] == TOKEN_PLACEHOLDER
    need_owner = not data["owners"]
    if not (need_token or need_owner):
        return
    print("=" * 50)
    print("  First start: a few things are missing")
    print("=" * 50, flush=True)
    if need_owner:
        owner = ask_owner()
        data["owners"].append(owner)
        print(f"Owner saved: {owner}")
    if need_token:
        keys["dis1"] = ask_token()
        print("Token saved.")
    save_data()   # writes data.db and refreshes the admins list
    print("Setup done, starting the bot...\n", flush=True)

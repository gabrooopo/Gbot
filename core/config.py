"""Constants and settings."""
from pathlib import Path

# the folder that contains main.py (works no matter where you run python from)
BASE_DIR = Path(__file__).resolve().parent.parent

MAIN_CHANNEL = 1568218803970514975   # welcome messages + "DONE!" after restart (fallback)
GREET_CHANNEL = 1568218739294478366  # not used yet


def load_token(key: str = "dis1") -> str:
    """The bot token, saved in data.db (main.py asks for it the first time, see core/setup.py)."""
    from .database import TOKEN_PLACEHOLDER, keys  # here, because database imports this file

    token = keys.get(key)
    if not token or token == TOKEN_PLACEHOLDER:
        raise SystemExit("No bot token yet. Start the bot from a terminal (python main.py) and type it when asked.")
    return token

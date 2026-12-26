"""panel_config.json: password, ports and the secret shared between the panel and the bot."""
import json
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = BASE_DIR / "panel_config.json"

DEFAULTS = {"panel_port": 8787, "api_port": 8788, "site_port": 8889}
# no 0/o/1/l/i, so the password is easy to type on a phone
PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def _new_password(length: int = 8) -> str:
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))


def _write(cfg: dict) -> None:
    tmp = f"{CONFIG_FILE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=4)
    try:
        os.chmod(tmp, 0o600)  # only you can read it (ignored where unsupported)
    except OSError:
        pass
    os.replace(tmp, CONFIG_FILE)


def load_config(create: bool = False, reset_password: bool = False):
    """Returns the config dict, or None if the file does not exist and create is False."""
    cfg = None
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        if not create:
            return None
        cfg = {}

    changed = False
    for key, value in DEFAULTS.items():
        if key not in cfg:
            cfg[key], changed = value, True
    if create:
        if not cfg.get("api_token"):
            cfg["api_token"], changed = secrets.token_hex(16), True
        if reset_password or not cfg.get("password"):
            cfg["password"], changed = _new_password(), True
        if changed:
            _write(cfg)
    return cfg

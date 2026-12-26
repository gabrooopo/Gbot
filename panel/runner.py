"""Runs the bot exactly like main.py does, plus the control API for the panel.

The panel starts this for you. By hand:   python -m panel.runner
Your own files (main.py, core/, commands/, events/) are not touched or edited.
"""
import os
import runpy
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent

# When the bot restarts itself (!rrestart, /restart) this file runs as a plain script,
# so make sure the project folder is importable and this folder does not shadow anything.
sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != HERE]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from core.bot import bot  # noqa: E402  (the same bot object main.py uses)
from panel.api import attach  # noqa: E402

_original_setup_hook = bot.setup_hook


async def _setup_hook():
    await _original_setup_hook()  # loads commands/ and events/ and syncs, as usual
    try:
        await attach(bot)
    except Exception:
        traceback.print_exc()  # a panel problem must never stop the bot


bot.setup_hook = _setup_hook

runpy.run_path(str(ROOT / "main.py"), run_name="__main__")

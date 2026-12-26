"""Economy: one file per command, all inside this folder.

Files:
    balance.py daily.py work.py pay.py coinflip.py leaderboard.py addmoney.py removemoney.py
    _config.py   <- numbers / settings (rewards, cooldowns, win chance ...)
    _texts.py    <- every message in English + Arabic
    _storage.py  <- the economy data (data.db)
    _levels.py   <- what store levels give
    store.py     <- !store / /store
    _helpers.py  <- formatting helpers
    _template.py <- copy it to add a new economy command

Every .py file here that does NOT start with "_" is loaded automatically: all the
@commands.command (!) and @app_commands.command (/) objects in it get registered.
So adding a command = adding a file. Nothing else to edit.
"""
import importlib
import pkgutil
import traceback

from discord import app_commands
from discord.ext import commands


async def setup(bot):
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        full_name = f"{__name__}.{info.name}"
        try:
            module = importlib.import_module(full_name)
            for obj in list(vars(module).values()):
                # only commands defined in this very file (not ones it imported)
                if getattr(getattr(obj, "callback", None), "__module__", None) != module.__name__:
                    continue
                if isinstance(obj, commands.Command):
                    bot.add_command(obj)
                elif isinstance(obj, app_commands.Command):
                    bot.tree.add_command(obj)
            # optional hook: a file can define `async def on_load(bot)` (used by lottery.py)
            if hasattr(module, "on_load"):
                await module.on_load(bot)
            print(f"  economy: loaded {info.name}")
        except Exception:
            # a broken file must not stop the other economy commands
            print(f"  economy: FAILED to load {info.name}")
            traceback.print_exc()

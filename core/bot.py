"""Creates the bot and auto-loads everything in commands/ and events/.

Loaded automatically:
  - every  commands/name.py            (a single file)
  - every  commands/name/__init__.py   (a folder, like commands/economy/)
Names starting with "_" are ignored (templates, helper files).
"""
import traceback

import discord
from discord.ext import commands
from rich import print as rprint
from rich.markup import escape

from . import database
from .config import BASE_DIR

EXTENSION_FOLDERS = ("commands", "events")


def find_extensions(folder: str) -> list:
    """Names of the files and packages (folders with __init__.py) inside a folder."""
    base = BASE_DIR / folder
    names = {file.stem for file in base.glob("*.py")}
    names |= {
        sub.name for sub in base.iterdir()
        if sub.is_dir() and (sub / "__init__.py").exists()
    }
    return sorted(n for n in names if not n.startswith("_"))


class DiscordBot(commands.Bot):
    synced_count = 0

    async def load_all_extensions(self) -> None:
        for folder in EXTENSION_FOLDERS:
            for stem in find_extensions(folder):
                name = f"{folder}.{stem}"
                try:
                    await self.load_extension(name)
                    rprint(f"[green]loaded[/green] {name}")
                except Exception:
                    # one broken file must not stop the whole bot
                    rprint(f"[bold red]FAILED to load {escape(name)}[/bold red]")
                    traceback.print_exc()

    async def setup_hook(self) -> None:
        await database.start()  # the data.db writer (aiosqlite)
        await self.load_all_extensions()
        synced = await self.tree.sync()
        self.synced_count = len(synced)


    async def close(self) -> None:
        await database.flush()      # everything is written to data.db before the bot ends
        await super().close()
        await database.stop()


intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = DiscordBot(command_prefix="!", intents=intents)

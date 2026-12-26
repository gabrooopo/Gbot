"""TEMPLATE for a new EVENT

1. Copy this file and rename it after the event, e.g.  on_member_remove.py
   (name must NOT start with "_")
2. Change the function name + the name in add_listener to the event you want
   (list: https://discordpy.readthedocs.io/en/stable/api.html#event-reference)
3. Restart the bot

Some events need an intent (core/bot.py): members, message_content, ...
and the same switch enabled in the Discord Developer Portal.
"""
from rich import print as rprint
from rich.markup import escape

from core.config import MAIN_CHANNEL


async def setup(bot):
    async def on_member_remove(member):
        channel = bot.get_channel(MAIN_CHANNEL)
        if channel is not None:
            await channel.send(f"{member.name} left the server")
        rprint(f"[bold yellow]{escape(member.name)} left the server")

    bot.add_listener(on_member_remove, "on_member_remove")

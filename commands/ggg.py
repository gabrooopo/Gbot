import asyncio

import discord
from discord.ext import commands

from core.log import log, who
from core.permissions import prefix_admin


@commands.command()
@commands.guild_only()
@prefix_admin("منو كلك عندك صلاحية لهذا الامر")
async def ggg(ctx, person: discord.Member, channel: discord.TextChannel = None):
    """!ggg @member [#channel]"""
    target = channel or ctx.channel
    log("MOD", f"{who(ctx.author)} started the ggg command on {who(person)} (99 messages)")
    for _ in range(99):
        await target.send(f"تف عليك يا {person.mention}")
        await asyncio.sleep(0.1)  # NOT time.sleep, that freezes the whole bot


async def setup(bot):
    bot.add_command(ggg)

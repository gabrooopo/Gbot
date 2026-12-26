from discord.ext import commands

from core.log import log, who
from core.permissions import prefix_owner
from core.restart import restart_bot


@commands.command()
@prefix_owner()
async def rrestart(ctx):
    """!rrestart"""
    log("BOT", f"restart requested by {who(ctx.author)}")
    await ctx.send("Restarting...")
    await restart_bot(ctx.bot, ctx.channel.id)


async def setup(bot):
    bot.add_command(rrestart)

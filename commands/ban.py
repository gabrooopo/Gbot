import discord
from discord.ext import commands

from core.log import log, who
from core.permissions import prefix_owner


@commands.command()
@commands.guild_only()
@prefix_owner()
async def ban(ctx, member: discord.Member, *, reason: str = None):
    """!ban @member [reason]"""
    await member.ban(reason=reason)
    log("MOD", f"{who(ctx.author)} banned {who(member)}" + (f", reason: {reason}" if reason else ""))
    await ctx.send(f"{member} has been banned.")


async def setup(bot):
    bot.add_command(ban)

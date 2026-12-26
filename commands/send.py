import discord
from discord.ext import commands

from core.log import hide_banned, log, where, who
from core.permissions import prefix_admin


@commands.command()
@prefix_admin()
async def send(ctx, channel: discord.TextChannel, *, message: str):
    """!send #channel your message"""
    await channel.send(message)
    log("MOD", f"{who(ctx.author)} sent a message to {where(channel)}: {hide_banned(message)}")
    await ctx.send(f"message sent {ctx.author.mention}")


async def setup(bot):
    bot.add_command(send)

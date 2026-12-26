"""!leave  and  /leave  -> the bot leaves its voice channel (and stops the sound)."""
import discord
from discord import app_commands
from discord.ext import commands

from core import voice
from core.log import log, who


async def leave_voice(guild: discord.Guild, member) -> str:
    vc = guild.voice_client
    if vc is None:
        return "I'm not in a voice channel."
    name = vc.channel.name
    await voice.disconnect(guild)
    log("BOT", f"left voice channel {name} for {who(member)}")
    return f"Left **{name}** 👋"


@commands.command(name="leave")
@commands.guild_only()
async def leave_prefix(ctx: commands.Context):
    """!leave"""
    await ctx.send(await leave_voice(ctx.guild, ctx.author))


@app_commands.command(name="leave", description="The bot leaves its voice channel")
@app_commands.guild_only()
async def leave(interaction: discord.Interaction):
    await interaction.response.send_message(await leave_voice(interaction.guild, interaction.user))


async def setup(bot):
    bot.add_command(leave_prefix)
    bot.tree.add_command(leave)

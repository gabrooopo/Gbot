"""!join  and  /join  -> the bot joins the voice channel you are in.

If the bot is already in another voice channel of this server it moves to yours.
Needs the bot permissions: Connect (and View Channel) on that voice channel.
"""
import discord
from discord import app_commands
from discord.ext import commands

from core import voice
from core.log import log, who


async def join_voice(guild: discord.Guild, member: discord.Member) -> str:
    """Joins (or moves to) the voice channel of `member`. -> the message to send back."""
    state = member.voice
    if state is None or state.channel is None:
        return "Enter a voice channel first, then use the command again."
    channel = state.channel
    vc = guild.voice_client
    if vc is not None and vc.is_connected() and vc.channel.id == channel.id:
        return f"I'm already in **{channel.name}** ✅"
    try:
        await voice.connect(guild, channel)
    except voice.VoiceError as e:
        return str(e)
    log("BOT", f"joined voice channel {channel.name} for {who(member)}")
    return f"Joined **{channel.name}** ✅"


# ---------------------------------------------------------------- !join
@commands.command(name="join")
@commands.guild_only()
async def join_prefix(ctx: commands.Context):
    """!join"""
    async with ctx.typing():
        message = await join_voice(ctx.guild, ctx.author)
    await ctx.send(message)


# ---------------------------------------------------------------- /join
@app_commands.command(name="join", description="The bot joins your voice channel")
@app_commands.guild_only()
async def join(interaction: discord.Interaction):
    await interaction.response.defer()  # connecting can take more than 3 seconds
    await interaction.followup.send(await join_voice(interaction.guild, interaction.user))


async def setup(bot):
    bot.add_command(join_prefix)
    bot.tree.add_command(join)

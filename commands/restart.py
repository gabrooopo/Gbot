import discord
from discord import app_commands

from core.log import log, who
from core.permissions import slash_owner
from core.restart import restart_bot


@app_commands.command(name="restart", description="Restart the Bot")
@slash_owner()
async def restart(interaction: discord.Interaction):
    log("BOT", f"restart requested by {who(interaction.user)}")
    await interaction.response.send_message("Restarting...")
    await restart_bot(interaction.client, interaction.channel_id)


async def setup(bot):
    bot.tree.add_command(restart)

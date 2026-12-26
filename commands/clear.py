import typing

import discord
from discord import app_commands

from core.log import log, where, who
from core.permissions import slash_admin


@app_commands.command(name="clear", description="clear a fixed amount of messages")
@app_commands.describe(
    amount="the amount of messages you wanna clear (1-100)",
    channel="the channel you wanna clear",
)
@app_commands.guild_only()
@slash_admin()
async def clear(
    interaction: discord.Interaction,
    amount: app_commands.Range[int, 1, 100] = 10,
    channel: typing.Optional[discord.TextChannel] = None,
):
    # ephemeral defer: no "clearing..." message gets created, so nothing extra is deleted
    await interaction.response.defer(ephemeral=True)
    target = channel or interaction.channel
    deleted = await target.purge(limit=amount)
    log("MOD", f"{who(interaction.user)} cleared {len(deleted)} messages in {where(target)}")
    await interaction.followup.send(
        f"deleted {len(deleted)} messages in {target.mention}", ephemeral=True
    )


async def setup(bot):
    bot.tree.add_command(clear)

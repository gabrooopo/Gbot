import typing

import discord
from discord import app_commands

from core.log import hide_banned, log, where, who
from core.permissions import slash_admin


@app_commands.command(name="embed", description="send a embed message to a channel")
@app_commands.describe(
    title="the title of the embed message",
    description="the description of the embed",
    channel="the channel you wanna send the embed in",
    link="the link for the embed",
    color="the color of the embed (like #ff0000)",
    text="text before the embed",
)
@slash_admin()
async def embed(
    interaction: discord.Interaction,
    title: str,
    description: str,
    channel: typing.Optional[discord.TextChannel] = None,
    link: typing.Optional[str] = None,
    color: typing.Optional[str] = None,
    text: typing.Optional[str] = None,
):
    try:
        embed_color = discord.Color.from_str(color) if color else discord.Color.default()
    except ValueError:
        await interaction.response.send_message(
            "invalid color, use a hex code like #ff0000", ephemeral=True
        )
        return

    message = discord.Embed(
        title=title,
        description=description,
        url=link,
        color=embed_color,
    )

    await interaction.response.send_message("done!", ephemeral=True)

    target = channel or interaction.channel
    await target.send(content=text, embed=message)  # text=None sends only the embed
    log("MOD", f"{who(interaction.user)} sent an embed to {where(target)}: {hide_banned(title)}")


async def setup(bot):
    bot.tree.add_command(embed)

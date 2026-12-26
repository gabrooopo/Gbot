"""/set password  ->  makes (or changes) your password for the users website (port 8889).

Your username on the website is your Discord username. Only YOU see the answer of this command
(it is ephemeral), and the password is never written in the console or in log.log.
"""
import asyncio

import discord
from discord import app_commands

from core import webaccounts
from core.log import log, who

group = app_commands.Group(name="set", description="your settings for the users website")


@group.command(name="password", description="set your password for the website (only you see the answer)")
@app_commands.describe(password="6 to 100 characters. Don't use a password you use somewhere else")
async def set_password(interaction: discord.Interaction, password: app_commands.Range[str, 6, 100]):
    # the first answer is ephemeral, so the command and the password are never visible to others
    await interaction.response.defer(ephemeral=True)
    user = interaction.user
    if not any(g.get_member(user.id) for g in interaction.client.guilds):
        await interaction.followup.send("❌ لازم تكون عضو بسيرفر فيه البوت", ephemeral=True)
        return
    try:
        await asyncio.to_thread(webaccounts.set_password, user.id, user.name, password)
    except ValueError as e:
        await interaction.followup.send(f"❌ {e}", ephemeral=True)
        return
    log("ADMIN", f"{who(user)} set a password for the website")      # never the password itself
    await interaction.followup.send(
        f"✅ تم حفظ الباسوورد.\n"
        f"اليوزر نيم للموقع: `{user.name}`\n"
        f"افتح الموقع (بورت 8889) وسجّل دخول بهذا اليوزر والباسوورد اللي كتبته.\n"
        f"إذا غيّرت الباسوورد من جديد يطلع الموقع من كل الأجهزة الثانية.",
        ephemeral=True,
    )


async def setup(bot):
    bot.tree.add_command(group)

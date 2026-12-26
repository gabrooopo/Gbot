"""TEMPLATE for a new SLASH command  (/hello)

1. Copy this file and rename it, e.g.  hello.py   (name must NOT start with "_")
2. Change the name, description, parameters and what it does
3. Restart the bot  (!rrestart or /restart)  -> commands are synced automatically
"""
import discord
from discord import app_commands

# from core.permissions import slash_admin, slash_owner


@app_commands.command(name="hello", description="say hello")
@app_commands.describe(user="who to greet")
# @slash_admin()   # <- uncomment: only admins     (slash_owner(): only owners)
async def hello(interaction: discord.Interaction, user: discord.Member):
    await interaction.response.send_message(f"hello {user.mention}")


async def setup(bot):
    bot.tree.add_command(hello)

"""Handles errors of slash commands (/command) in one place."""
import traceback

import discord
from discord import app_commands

from core.log import log, where, who


async def setup(bot):
    @bot.tree.error
    async def on_app_command_error(interaction: discord.Interaction, error):
        # includes the permission decorators from core/permissions.py
        name = interaction.command.qualified_name if interaction.command else "?"
        prefix = f"{where(interaction.channel)} | {who(interaction.user)} /{name}"
        if isinstance(error, app_commands.CheckFailure):
            msg = str(error)
            log("ERROR", f"{prefix} was not allowed: {msg}")
        else:
            original = getattr(error, "original", error)
            if isinstance(original, discord.Forbidden):
                log("ERROR", f"{prefix}: the bot lacks a permission")
                msg = "I don't have permission to do that (check my role/permissions)."
            else:
                log("ERROR", f"{prefix} crashed: {type(original).__name__}: {original}")
                traceback.print_exception(type(error), error, error.__traceback__)
                msg = "something went wrong, check the bot console."

        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)

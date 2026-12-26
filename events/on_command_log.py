"""Prints every command that is used: !prefix commands and /slash commands.
(The words people type after a command are hidden if they contain a banned word.)"""
import discord

from core.log import hide_banned, log, where, who


async def setup(bot):
    async def on_command(ctx):
        args = ctx.message.content[len(ctx.prefix or ""):][len(ctx.invoked_with or ""):].strip()
        extra = f" {hide_banned(args)}" if args else ""
        log("CMD", f"{where(ctx.channel)} | {who(ctx.author)} used {ctx.prefix}{ctx.invoked_with}{extra}")

    async def on_app_command_completion(interaction: discord.Interaction, command):
        # an option that holds a secret (/set password) is never printed or saved in log.log
        secret = {"password", "pass", "token"}
        options = " ".join(f"{k}={'***' if k.lower() in secret else hide_banned(v)}" for k, v in interaction.namespace)
        log("SLASH", f"{where(interaction.channel)} | {who(interaction.user)} used "
                     f"/{command.qualified_name}" + (f" {options}" if options else ""))

    bot.add_listener(on_command, "on_command")
    bot.add_listener(on_app_command_completion, "on_app_command_completion")

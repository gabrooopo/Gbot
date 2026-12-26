"""Handles errors of prefix commands (!command) in one place."""
import traceback

import discord
from discord.ext import commands

from core.log import hide_banned, log, where, who


async def setup(bot):
    async def on_command_error(ctx, error):
        if isinstance(error, commands.CommandNotFound):
            return

        # includes the permission decorators from core/permissions.py
        who_where = f"{where(ctx.channel)} | {who(ctx.author)}"
        if isinstance(error, commands.CheckFailure):
            log("ERROR", f"{who_where} was not allowed to use {ctx.prefix}{ctx.invoked_with}: {error}")
            await ctx.send(f"{error} {ctx.author.mention}")
            return

        if isinstance(error, commands.MissingRequiredArgument):
            log("ERROR", f"{who_where} used {ctx.prefix}{ctx.invoked_with} without `{error.param.name}`")
            usage = f"{ctx.prefix}{ctx.command.qualified_name} {ctx.command.signature}"
            await ctx.send(f"missing `{error.param.name}`. usage: `{usage}`")
            return

        if isinstance(error, (commands.BadArgument, commands.BadUnionArgument)):
            log("ERROR", f"{who_where} used {ctx.prefix}{ctx.invoked_with} with an invalid argument")
            await ctx.send("invalid argument, check the command usage.")
            return

        original = getattr(error, "original", error)
        if isinstance(original, discord.Forbidden):
            log("ERROR", f"{who_where} {ctx.prefix}{ctx.invoked_with}: the bot lacks a permission")
            await ctx.send("I don't have permission to do that (check my role/permissions).")
            return

        log("ERROR", f"{who_where} {ctx.prefix}{ctx.invoked_with} crashed: {type(original).__name__}: {original}")
        traceback.print_exception(type(error), error, error.__traceback__)
        await ctx.send("something went wrong, check the bot console.")

    bot.add_listener(on_command_error, "on_command_error")

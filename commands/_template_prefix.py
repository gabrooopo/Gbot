"""TEMPLATE for a new PREFIX command  (!hello)

1. Copy this file and rename it, e.g.  hello.py   (name must NOT start with "_")
2. Change the function name and what it does
3. Restart the bot  (!rrestart or /restart)
"""
from discord.ext import commands

# from core.permissions import prefix_admin, prefix_owner


@commands.command()
# @prefix_admin()   # <- uncomment: only admins     (prefix_owner(): only owners)
async def hello(ctx):
    """!hello"""
    await ctx.send(f"hello {ctx.author.mention}")


async def setup(bot):
    bot.add_command(hello)

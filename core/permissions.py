"""Permission decorators.

Prefix commands:  @prefix_owner()  /  @prefix_admin()
Slash commands:   @slash_owner()   /  @slash_admin()

Put them UNDER the @commands.command() / @app_commands.command() line.
You can pass your own message:  @prefix_admin("custom message")
"""
from discord import app_commands
from discord.ext import commands

from .storage import admins, data

NO_PERMISSION = "you don't have permission for this command!"


def is_owner(user_id: int) -> bool:
    return user_id in data["owners"]


def is_admin(user_id: int) -> bool:
    # `admins` already includes the owners
    return user_id in admins


# ---------- prefix commands (!command) ----------
def prefix_owner(message: str = NO_PERMISSION):
    async def predicate(ctx):
        if is_owner(ctx.author.id):
            return True
        raise commands.CheckFailure(message)

    return commands.check(predicate)


def prefix_admin(message: str = NO_PERMISSION):
    async def predicate(ctx):
        if is_admin(ctx.author.id):
            return True
        raise commands.CheckFailure(message)

    return commands.check(predicate)


# ---------- slash commands (/command) ----------
def slash_owner(message: str = NO_PERMISSION):
    async def predicate(interaction):
        if is_owner(interaction.user.id):
            return True
        raise app_commands.CheckFailure(message)

    return app_commands.check(predicate)


def slash_admin(message: str = NO_PERMISSION):
    async def predicate(interaction):
        if is_admin(interaction.user.id):
            return True
        raise app_commands.CheckFailure(message)

    return app_commands.check(predicate)

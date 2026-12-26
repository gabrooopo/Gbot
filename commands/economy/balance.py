import typing

import discord
from discord import app_commands
from discord.ext import commands

from ._helpers import fmt, name_of
from ._storage import get_user
from ._texts import lang_ctx, lang_slash, tr


def do_balance(member, lang: str = "en") -> str:
    u = get_user(member.id)
    return tr(lang, "balance", name=name_of(member), amount=fmt(u["balance"]))


@commands.command(name="balance", aliases=["bal", "رصيد", "فلوسي", "فلوس"])
async def balance_prefix(ctx, member: discord.Member = None):
    """!balance [@member]"""
    await ctx.send(do_balance(member or ctx.author, lang_ctx(ctx)))


@app_commands.command(name="balance", description="check your balance (or someone else's)")
@app_commands.describe(member="whose balance to check")
async def balance_slash(
    interaction: discord.Interaction, member: typing.Optional[discord.Member] = None
):
    await interaction.response.send_message(
        do_balance(member or interaction.user, lang_slash(interaction))
    )

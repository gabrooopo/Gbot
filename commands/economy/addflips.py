import discord
from discord import app_commands
from discord.ext import commands

from core.log import log, who
from core.permissions import prefix_owner, slash_owner

from ._config import MAX_AMOUNT
from ._helpers import name_of
from ._storage import get_user, save_db
from ._texts import lang_ctx, lang_slash, tr


def do_addflips(member, amount: int, lang: str = "en") -> str:
    """Give extra coinflip tries. They are used after the normal 3 per 12 hours."""
    if amount <= 0:
        return "❌ " + tr(lang, "err_zero")
    u = get_user(member.id)
    u["cf_bonus"] += amount
    save_db()
    log("ECO", f"owner gave {amount} extra coinflips to {who(member)} (bonus now {u['cf_bonus']})")
    return tr(lang, "flips_ok", amount=amount, name=name_of(member), bonus=u["cf_bonus"])


@commands.command(name="addflips", aliases=["محاولات", "انكي"])
@prefix_owner()
async def addflips_prefix(ctx, member: discord.Member, amount: int):
    """!addflips @member <amount>   (owners only)"""
    await ctx.send(do_addflips(member, amount, lang_ctx(ctx)))


@app_commands.command(name="addflips", description="give extra coinflip tries to a member (owners)")
@app_commands.describe(member="who gets the tries", amount="how many extra tries")
@app_commands.guild_only()
@slash_owner()
async def addflips_slash(
    interaction: discord.Interaction,
    member: discord.Member,
    amount: app_commands.Range[int, 1, MAX_AMOUNT],
):
    await interaction.response.send_message(
        do_addflips(member, amount, lang_slash(interaction))
    )

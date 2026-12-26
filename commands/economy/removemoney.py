import discord
from discord import app_commands
from discord.ext import commands

from core.log import log, who
from core.permissions import prefix_admin, slash_admin

from ._config import MAX_AMOUNT
from ._helpers import fmt, name_of
from ._storage import get_user, save_db
from ._texts import lang_ctx, lang_slash, tr


def do_removemoney(member, amount: int, lang: str = "en") -> str:
    if amount <= 0:
        return "❌ " + tr(lang, "err_zero")
    u = get_user(member.id)
    taken = min(amount, u["balance"])  # balance never goes below 0
    u["balance"] -= taken
    save_db()
    log("ECO", f"admin removed {taken} from {who(member)} (balance {u['balance']})")
    return tr(lang, "remove_ok", amount=fmt(taken), name=name_of(member), balance=fmt(u["balance"]))


@commands.command(name="removemoney", aliases=["انقص"])
@prefix_admin()
async def removemoney_prefix(ctx, member: discord.Member, amount: int):
    """!removemoney @member <amount>   (admins)"""
    await ctx.send(do_removemoney(member, amount, lang_ctx(ctx)))


@app_commands.command(name="removemoney", description="take money from a member (admins)")
@app_commands.describe(member="who loses the money", amount="how much")
@app_commands.guild_only()
@slash_admin()
async def removemoney_slash(
    interaction: discord.Interaction,
    member: discord.Member,
    amount: app_commands.Range[int, 1, MAX_AMOUNT],
):
    await interaction.response.send_message(
        do_removemoney(member, amount, lang_slash(interaction))
    )

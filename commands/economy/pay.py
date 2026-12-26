import discord
from discord import app_commands
from discord.ext import commands

from core.log import log, who

from ._config import MAX_AMOUNT
from ._helpers import fmt, name_of
from ._storage import get_user, save_db
from ._texts import lang_ctx, lang_slash, tr


def do_pay(sender, receiver, amount: int, lang: str = "en") -> str:
    if receiver.bot or receiver.id == sender.id or amount <= 0:
        log("ECO", f"{who(sender)} pay to {who(receiver)} refused (invalid)")
    if receiver.bot:
        return "❌ " + tr(lang, "err_bot")
    if receiver.id == sender.id:
        return "❌ " + tr(lang, "err_self")
    if amount <= 0:
        return "❌ " + tr(lang, "err_zero")
    s = get_user(sender.id)
    if amount > s["balance"]:
        log("ECO", f"{who(sender)} pay {amount} to {who(receiver)} refused (not enough money, has {s['balance']})")
        return "❌ " + tr(lang, "err_not_enough", amount=fmt(s["balance"]))
    r = get_user(receiver.id)
    s["balance"] -= amount
    r["balance"] += amount
    save_db()
    log("ECO", f"{who(sender)} paid {amount} to {who(receiver)} (sender balance {s['balance']})")
    return tr(
        lang, "pay_ok",
        sender=name_of(sender), receiver=name_of(receiver),
        amount=fmt(amount), balance=fmt(s["balance"]),
    )


@commands.command(name="pay", aliases=["حول", "تحويل"])
@commands.guild_only()
async def pay_prefix(ctx, member: discord.Member, amount: int):
    """!pay @member <amount>"""
    await ctx.send(do_pay(ctx.author, member, amount, lang_ctx(ctx)))


@app_commands.command(name="pay", description="give some of your money to someone")
@app_commands.describe(member="who gets the money", amount="how much")
@app_commands.guild_only()
async def pay_slash(
    interaction: discord.Interaction,
    member: discord.Member,
    amount: app_commands.Range[int, 1, MAX_AMOUNT],
):
    await interaction.response.send_message(
        do_pay(interaction.user, member, amount, lang_slash(interaction))
    )

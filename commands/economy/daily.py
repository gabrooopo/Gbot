import time

import discord
from discord import app_commands
from discord.ext import commands

from core.log import log, who

from ._config import DAILY_COOLDOWN, DAILY_LOW_PERCENT, DAILY_MIN, DAILY_PERCENT
from ._helpers import fmt, fmt_time
from ._storage import get_user, save_db
from ._texts import lang_ctx, lang_slash, tr


def daily_amount(balance: int) -> int:
    """2% of the balance below 500 -> 500. Otherwise 4% of the balance."""
    if balance * DAILY_LOW_PERCENT // 100 < DAILY_MIN:
        return DAILY_MIN
    return balance * DAILY_PERCENT // 100


def do_daily(user_id: int, lang: str = "en") -> str:
    u = get_user(user_id)
    now = time.time()
    left = u["last_daily"] + DAILY_COOLDOWN - now
    if left > 0:
        log("ECO", f"{who(user_id)} daily: still on cooldown ({fmt_time(left)} left)")
        return tr(lang, "daily_wait", time=fmt_time(left, lang))
    reward = daily_amount(u["balance"])
    u["balance"] += reward
    u["last_daily"] = now
    save_db()
    log("ECO", f"{who(user_id)} daily +{reward} (balance {u['balance']})")
    return tr(lang, "daily_ok", amount=fmt(reward), balance=fmt(u["balance"]))


@commands.command(name="daily", aliases=["يومي", "راتب"])
async def daily_prefix(ctx):
    """!daily"""
    await ctx.send(do_daily(ctx.author.id, lang_ctx(ctx)))


@app_commands.command(name="daily", description="claim your daily reward")
async def daily_slash(interaction: discord.Interaction):
    await interaction.response.send_message(
        do_daily(interaction.user.id, lang_slash(interaction))
    )

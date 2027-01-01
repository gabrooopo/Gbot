import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.log import log, who

from ._config import DAILY_BONUS_5, DAILY_BONUS_10, DAILY_COOLDOWN, DAILY_MIN, DAILY_PERCENT
from ._helpers import fmt, fmt_time
from ._storage import get_user, save_db
from ._texts import lang_ctx, lang_slash, tr


def daily_amount(balance: int) -> int:
    """DAILY_PERCENT % of the balance, but never less than DAILY_MIN."""
    return max(DAILY_MIN, balance * DAILY_PERCENT // 100)


def streak_multiplier(count: int) -> int:
    """`count` is the number of this claim (1, 2, 3 ...).
    Every 10th claim: x random DAILY_BONUS_10. Else every 5th: x random DAILY_BONUS_5. Else x1."""
    if count % 10 == 0:
        return random.randint(*DAILY_BONUS_10)
    if count % 5 == 0:
        return random.randint(*DAILY_BONUS_5)
    return 1


def do_daily(user_id: int, lang: str = "en") -> str:
    u = get_user(user_id)
    now = time.time()
    left = u["last_daily"] + DAILY_COOLDOWN - now
    if left > 0:
        log("ECO", f"{who(user_id)} daily: still on cooldown ({fmt_time(left)} left)")
        return tr(lang, "daily_wait", time=fmt_time(left, lang))
    count = u["daily_count"] + 1
    base = daily_amount(u["balance"])
    mult = streak_multiplier(count)
    reward = base * mult
    u["balance"] += reward
    u["last_daily"] = now
    u["daily_count"] = count
    save_db()
    log("ECO", f"{who(user_id)} daily +{reward} (claim #{count}" + (f", streak bonus x{mult}" if mult > 1 else "") +
        f") (balance {u['balance']})")
    text = tr(lang, "daily_ok", amount=fmt(reward), balance=fmt(u["balance"]))
    if mult > 1:
        text += "\n" + tr(lang, "daily_bonus", mult=mult, n=count, base=fmt(base))
    return text + "\n" + tr(lang, "daily_next", k=5 - count % 5)


@commands.command(name="daily", aliases=["يومي", "راتب"])
async def daily_prefix(ctx):
    """!daily"""
    await ctx.send(do_daily(ctx.author.id, lang_ctx(ctx)))


@app_commands.command(name="daily", description="claim your daily reward")
async def daily_slash(interaction: discord.Interaction):
    await interaction.response.send_message(
        do_daily(interaction.user.id, lang_slash(interaction))
    )

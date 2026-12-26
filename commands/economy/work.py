import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.log import log, who

from ._config import JOBS
from ._helpers import fmt, fmt_time
from ._levels import work_stats
from ._storage import get_user, save_db
from ._texts import lang_ctx, lang_slash, tr


def do_work(user_id: int, lang: str = "en") -> str:
    u = get_user(user_id)
    now = time.time()
    low, high, cooldown = work_stats(u["work_level"])  # bought in the store
    left = u["last_work"] + cooldown - now
    if left > 0:
        log("ECO", f"{who(user_id)} work: still on cooldown ({fmt_time(left)} left)")
        return tr(lang, "work_wait", time=fmt_time(left, lang))
    earned = random.randint(low, high)
    job_en, job_ar = random.choice(JOBS)
    u["balance"] += earned
    u["last_work"] = now
    save_db()
    log("ECO", f"{who(user_id)} work +{earned} as {job_en} (level {u['work_level']}) (balance {u['balance']})")
    return tr(
        lang, "work_ok",
        job=job_en if lang == "en" else job_ar,
        amount=fmt(earned),
        balance=fmt(u["balance"]),
    )


@commands.command(name="work", aliases=["عمل", "شغل"])
async def work_prefix(ctx):
    """!work"""
    await ctx.send(do_work(ctx.author.id, lang_ctx(ctx)))


@app_commands.command(name="work", description="work to earn some money")
async def work_slash(interaction: discord.Interaction):
    await interaction.response.send_message(
        do_work(interaction.user.id, lang_slash(interaction))
    )

import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.log import log, who

from ._config import (
    COINFLIP_MAX_USES,
    COINFLIP_WINDOW,
    SIDE_LABEL,
    SIDE_NAMES,
)
from ._helpers import fmt, fmt_time, parse_amount
from ._levels import user_win_chance
from ._storage import get_user, save_db
from ._texts import lang_ctx, lang_slash, tr


def recent_flips(u: dict, now: float) -> list:
    """Coinflip times from the last 12 hours (oldest first)."""
    u["cf_times"] = [t for t in u["cf_times"] if now - t < COINFLIP_WINDOW]
    return u["cf_times"]


def do_coinflip(user_id: int, amount_text, side: str, lang: str = "en") -> str:
    u = get_user(user_id)
    now = time.time()

    # limit: COINFLIP_MAX_USES flips per COINFLIP_WINDOW
    # (bonus flips given by an admin with addflips are used after the normal ones)
    flips = recent_flips(u, now)
    use_bonus = False
    if len(flips) >= COINFLIP_MAX_USES:
        if u["cf_bonus"] > 0:
            use_bonus = True
        else:
            log("ECO", f"{who(user_id)} coinflip refused: {COINFLIP_MAX_USES} flips used in 12 hours")
            wait = flips[0] + COINFLIP_WINDOW - now  # until the oldest flip expires
            return tr(lang, "cf_limit", max=COINFLIP_MAX_USES, time=fmt_time(wait, lang))

    side = SIDE_NAMES.get(str(side).strip().lower())
    if side is None:
        log("ECO", f"{who(user_id)} coinflip refused: invalid side")
        return "❌ " + tr(lang, "cf_bad_side")
    try:
        amount = parse_amount(amount_text, u["balance"], lang)
    except ValueError as e:
        log("ECO", f"{who(user_id)} coinflip refused: {e}")
        return f"❌ {e}"

    chance = user_win_chance(u)  # the normal chance (setluck) + the luck bought in the store
    won = random.random() < chance
    result = side if won else ("tails" if side == "heads" else "heads")
    label = SIDE_LABEL[lang][result]
    # only a real flip uses a flip (a normal one, or a bonus one)
    if use_bonus:
        u["cf_bonus"] -= 1
    else:
        flips.append(now)

    if won:
        u["balance"] += amount
        text = tr(lang, "cf_win", result=label, amount=fmt(amount))
    else:
        u["balance"] -= amount
        text = tr(lang, "cf_lose", result=label, amount=fmt(amount))
    save_db()
    log("ECO", f"{who(user_id)} coinflip {amount} on {side}: " + ("WON" if won else "LOST") +
        f" (chance {chance * 100:g}%, luck level {u['luck_level']}{', bonus flip' if use_bonus else ''}), balance {u['balance']}")
    tail = tr(
        lang, "cf_tail",
        balance=fmt(u["balance"]),
        left=max(0, COINFLIP_MAX_USES - len(flips)),
        max=COINFLIP_MAX_USES,
    )
    if u["cf_bonus"] > 0:
        tail += "\n" + tr(lang, "cf_bonus_line", bonus=u["cf_bonus"])
    return f"{text}\n{tail}"


@commands.command(name="coinflip", aliases=["cf", "عملة", "قلب"])
async def coinflip_prefix(ctx, amount: str, side: str):
    """!coinflip <amount|all> <heads|tails>"""
    await ctx.send(do_coinflip(ctx.author.id, amount, side, lang_ctx(ctx)))


@app_commands.command(name="coinflip", description="bet on a coin flip (3 times every 12 hours)")
@app_commands.describe(amount="a number or 'all'", side="heads or tails")
@app_commands.choices(
    side=[
        app_commands.Choice(name="heads", value="heads"),
        app_commands.Choice(name="tails", value="tails"),
    ]
)
async def coinflip_slash(
    interaction: discord.Interaction, amount: str, side: app_commands.Choice[str]
):
    await interaction.response.send_message(
        do_coinflip(interaction.user.id, amount, side.value, lang_slash(interaction))
    )

"""Set the coinflip win chance (owners only).

!setluck 70      -> everyone wins 70% of the time
!setluck         -> shows the current chance
Saved in data.db, so it stays after a restart.
"""
import math
import typing

import discord
from discord import app_commands
from discord.ext import commands

from core.log import log
from core.permissions import prefix_owner, slash_owner

from ._storage import save_db, settings, win_chance
from ._texts import lang_ctx, lang_slash, tr


def fmt_percent(chance: float) -> str:
    return f"{chance * 100:g}"


def do_setluck(value, lang: str = "en") -> str:
    """value: '70', '70%', 70.0 ... or None to just show the current chance."""
    if value is None or str(value).strip() == "":
        return tr(lang, "luck_show", percent=fmt_percent(win_chance()))
    text = str(value).strip().replace("%", "").replace("٪", "")
    try:
        percent = float(text)
    except ValueError:
        return "❌ " + tr(lang, "luck_bad")
    if not math.isfinite(percent) or not 0 <= percent <= 100:
        return "❌ " + tr(lang, "luck_bad")
    settings()["coinflip_win_chance"] = percent / 100
    save_db()
    log("ECO", f"coinflip win chance set to {fmt_percent(win_chance())}%")
    return tr(lang, "luck_set", percent=fmt_percent(win_chance()))


@commands.command(name="setluck", aliases=["luck", "الحظ", "حظ"])
@prefix_owner()
async def setluck_prefix(ctx, percent: str = None):
    """!setluck [percent]   (owners only)"""
    await ctx.send(do_setluck(percent, lang_ctx(ctx)))


@app_commands.command(name="setluck", description="set the coinflip win chance in percent (owners)")
@app_commands.describe(percent="from 0 to 100 (leave empty to see the current one)")
@slash_owner()
async def setluck_slash(
    interaction: discord.Interaction,
    percent: typing.Optional[app_commands.Range[float, 0, 100]] = None,
):
    await interaction.response.send_message(do_setluck(percent, lang_slash(interaction)))

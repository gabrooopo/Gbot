"""TEMPLATE for a new economy command  (!rob and /rob as an example)

1. Copy this file and rename it, e.g.  rob.py   (name must NOT start with "_")
2. Change the names / what it does
3. Restart the bot. Nothing else to edit, the folder loads it by itself.

Handy imports (all inside this folder):
    from ._storage import get_user, save_db      # get_user(id)["balance"], then save_db()
    from ._helpers import fmt, fmt_time, name_of, parse_amount
    from ._texts import lang_ctx, lang_slash, tr  # replies in Arabic/English
    from ._config import CURRENCY, MAX_AMOUNT
For messages in both languages add them to MESSAGES in _texts.py and use tr(lang, "key").
"""
import discord
from discord import app_commands
from discord.ext import commands

from ._helpers import fmt
from ._storage import get_user
from ._texts import lang_ctx, lang_slash


def do_example(user_id: int, lang: str = "en") -> str:
    u = get_user(user_id)
    return f"you have {fmt(u['balance'])}" if lang == "en" else f"عندك {fmt(u['balance'])}"


@commands.command(name="example", aliases=["مثال"])
async def example_prefix(ctx):
    """!example"""
    await ctx.send(do_example(ctx.author.id, lang_ctx(ctx)))


@app_commands.command(name="example", description="an example command")
async def example_slash(interaction: discord.Interaction):
    await interaction.response.send_message(
        do_example(interaction.user.id, lang_slash(interaction))
    )

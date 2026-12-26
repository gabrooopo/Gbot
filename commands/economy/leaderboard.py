import discord
from discord import app_commands
from discord.ext import commands

from ._helpers import fmt, name_of
from ._storage import db, get_user
from ._texts import lang_ctx, lang_slash, tr


def build_leaderboard(guild, lang: str = "en") -> discord.Embed:
    rows = []
    for uid in list(db.keys()):
        if not uid.isdigit():  # skip special keys like "__lotteries__"
            continue
        member = guild.get_member(int(uid))
        if member is None or member.bot:
            continue
        rows.append((member, get_user(int(uid))["balance"]))
    rows.sort(key=lambda r: r[1], reverse=True)
    lines = [
        f"**{i}.** {name_of(m)} — {fmt(total)}"
        for i, (m, total) in enumerate(rows[:10], start=1)
    ]
    return discord.Embed(
        title=tr(lang, "lb_title"),
        description="\n".join(lines) or tr(lang, "lb_empty"),
        color=discord.Color.gold(),
    )


@commands.command(name="leaderboard", aliases=["lb", "top", "توب", "المتصدرين"])
@commands.guild_only()
async def leaderboard_prefix(ctx):
    """!leaderboard"""
    await ctx.send(embed=build_leaderboard(ctx.guild, lang_ctx(ctx)))


@app_commands.command(name="leaderboard", description="top 10 richest members")
@app_commands.guild_only()
async def leaderboard_slash(interaction: discord.Interaction):
    await interaction.response.send_message(
        embed=build_leaderboard(interaction.guild, lang_slash(interaction))
    )

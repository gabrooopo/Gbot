"""!store / !متجر / !shop / /store: buy levels with your money.

  💼 Work level   (0-10): more pay per work and a shorter cooldown
  🍀 Luck level   (0-10): better coinflip chance (up to 95%) and a better chance in lotteries

All the prices and numbers are in _config.py (WORK_* and LUCK_* lists).
"""
import discord
from discord import app_commands
from discord.ext import commands

from core.log import log, who

from ._config import LUCK_PRICE, MAX_LEVEL, WORK_PRICE
from ._helpers import fmt, fmt_time
from ._levels import chance_at, lottery_weight_at, work_stats
from ._storage import get_user, save_db
from ._texts import lang_ctx, lang_slash, tr

KINDS = ("work", "luck")


def do_buy(user_id: int, kind: str, lang: str):
    """Buys the next level. -> (ok, text)"""
    u = get_user(user_id)
    key = f"{kind}_level"
    level = u[key]
    if level >= MAX_LEVEL:
        return False, tr(lang, "st_is_max")
    price = (WORK_PRICE if kind == "work" else LUCK_PRICE)[level + 1]
    if u["balance"] < price:
        log("ECO", f"{who(user_id)} store: can't afford {kind} level {level + 1} (price {price}, has {u['balance']})")
        return False, tr(lang, "st_need_more", price=fmt(price), balance=fmt(u["balance"]))
    u["balance"] -= price
    u[key] = level + 1
    save_db()
    log("ECO", f"{who(user_id)} bought {kind} level {level + 1} for {price} (balance {u['balance']})")
    return True, tr(lang, f"st_bought_{kind}", level=level + 1, balance=fmt(u["balance"]))


def _work_text(u: dict, lang: str) -> str:
    level = u["work_level"]
    low, high, cooldown = work_stats(level)
    text = tr(lang, "st_work_now", level=level, max=MAX_LEVEL, low=fmt(low), high=fmt(high),
              cooldown=fmt_time(cooldown, lang))
    if level >= MAX_LEVEL:
        return text + tr(lang, "st_max")
    low, high, cooldown = work_stats(level + 1)
    return text + tr(lang, "st_work_next", level=level + 1, low=fmt(low), high=fmt(high),
                     cooldown=fmt_time(cooldown, lang), price=fmt(WORK_PRICE[level + 1]))


def _luck_text(u: dict, lang: str) -> str:
    level = u["luck_level"]
    text = tr(lang, "st_luck_now", level=level, max=MAX_LEVEL, chance=f"{chance_at(level) * 100:g}",
              weight=f"{lottery_weight_at(level):g}")
    if level >= MAX_LEVEL:
        return text + tr(lang, "st_max")
    return text + tr(lang, "st_luck_next", level=level + 1, chance=f"{chance_at(level + 1) * 100:g}",
                     weight=f"{lottery_weight_at(level + 1):g}", price=fmt(LUCK_PRICE[level + 1]))


def store_embed(user_id: int, lang: str) -> discord.Embed:
    u = get_user(user_id)
    embed = discord.Embed(title=tr(lang, "st_title"), description=tr(lang, "st_balance", balance=fmt(u["balance"])),
                          color=discord.Color.gold())
    embed.add_field(name=tr(lang, "st_work_name"), value=_work_text(u, lang), inline=False)
    embed.add_field(name=tr(lang, "st_luck_name"), value=_luck_text(u, lang), inline=False)
    return embed


class StoreView(discord.ui.View):
    """Two buttons. Only the person who opened the store can press them."""

    def __init__(self, owner_id: int, lang: str):
        super().__init__(timeout=180)
        self.owner_id, self.lang = owner_id, lang
        self.buttons = {}
        for kind in KINDS:
            button = discord.ui.Button(style=discord.ButtonStyle.success if kind == "work" else discord.ButtonStyle.primary)
            button.callback = self._make_callback(kind)
            self.buttons[kind] = button
            self.add_item(button)
        self.refresh()

    def refresh(self) -> None:
        u = get_user(self.owner_id)
        for kind, button in self.buttons.items():
            maxed = u[f"{kind}_level"] >= MAX_LEVEL
            button.label = tr(self.lang, "st_btn_max" if maxed else f"st_btn_{kind}")
            button.disabled = maxed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(tr(self.lang, "st_not_yours"), ephemeral=True)
            return False
        return True

    def _make_callback(self, kind: str):
        async def callback(interaction: discord.Interaction):
            ok, text = do_buy(self.owner_id, kind, self.lang)
            self.refresh()
            await interaction.response.edit_message(embed=store_embed(self.owner_id, self.lang), view=self)
            await interaction.followup.send(text, ephemeral=True)
        return callback


@commands.command(name="store", aliases=["متجر", "المتجر", "shop"])
async def store_prefix(ctx):
    """!store"""
    lang = lang_ctx(ctx)
    await ctx.send(embed=store_embed(ctx.author.id, lang), view=StoreView(ctx.author.id, lang))


@app_commands.command(name="store", description="buy work and luck levels")
async def store_slash(interaction: discord.Interaction):
    lang = lang_slash(interaction)
    await interaction.response.send_message(embed=store_embed(interaction.user.id, lang),
                                            view=StoreView(interaction.user.id, lang))

"""Lottery: everyone pays the entry fee, ONE random player takes the whole pot.

!lottery <fee>  /  /lottery <fee>      (admins) creates the lottery message with 3 buttons:
    Join   - anyone: pays the fee (taken from the balance right away)
    Start  - OWNERS only: draws the winner, who gets all the money
    Cancel - OWNERS only: gives everyone their fee back

The lottery is saved in data.db, so it survives a bot restart (the buttons keep working).
"""
import random
import uuid

import discord
from discord import app_commands
from discord.ext import commands

from core.log import log, who
from core.permissions import is_owner, prefix_admin, slash_admin

from ._config import LOTTERY_BONUS_CHANCE, LOTTERY_BONUS_RANGE, MAX_AMOUNT
from ._helpers import fmt
from ._levels import user_lottery_weight
from ._storage import get_user, lotteries, save_db
from ._texts import lang_ctx, lang_slash, tr

MAX_SHOWN = 20  # how many players are listed on the message


def over_text() -> str:
    return tr("en", "lot_over") + " / " + tr("ar", "lot_over")


# ============================================================ logic (shared, no awaits)
def lottery_join(lid: str, user_id: int):
    """-> (ok, text)"""
    lot = lotteries().get(lid)
    if lot is None:
        return False, over_text()
    lang = lot["lang"]
    if user_id in lot["players"]:
        return False, tr(lang, "lot_already")
    u = get_user(user_id)
    if u["balance"] < lot["fee"]:
        return False, tr(lang, "lot_no_money", fee=fmt(lot["fee"]), balance=fmt(u["balance"]))
    u["balance"] -= lot["fee"]
    lot["players"].append(user_id)
    save_db()
    log("LOTTERY", f"{who(user_id)} joined lottery {lid} (fee {lot['fee']}, {len(lot['players'])} players)")
    return True, tr(lang, "lot_joined", fee=fmt(lot["fee"]), balance=fmt(u["balance"]))


def lottery_draw(lid: str):
    """-> (result dict, None) or (None, error text). The lottery is removed right away,
    so pressing Start twice can never pay the pot twice."""
    lot = lotteries().get(lid)
    if lot is None:
        return None, over_text()
    count = len(lot["players"])
    if count < 2:
        return None, tr(lot["lang"], "lot_need_players")
    # luck bought in the store makes you more likely to win
    weights = [user_lottery_weight(get_user(p)) for p in lot["players"]]
    winner = random.choices(lot["players"], weights=weights)[0]
    base = lot["fee"] * count
    # a lucky winner (LOTTERY_BONUS_CHANCE) gets the prize multiplied by a random number
    mult = random.randint(*LOTTERY_BONUS_RANGE) if random.random() < LOTTERY_BONUS_CHANCE else 1
    pot = base * mult                          # what the winner really gets
    get_user(winner)["balance"] += pot
    del lotteries()[lid]
    save_db()
    log("LOTTERY", f"lottery {lid} drawn: {who(winner)} won {pot} ({count} players)" + (f", LUCKY x{mult} (pot was {base})" if mult > 1 else ""))
    return {"winner": winner, "pot": pot, "base": base, "mult": mult, "count": count, "lang": lot["lang"]}, None


def bonus_line(result: dict) -> str:
    """The extra line shown when the winner was lucky (empty otherwise)."""
    if result.get("mult", 1) <= 1:
        return ""
    return "\n" + tr(result["lang"], "lot_bonus", mult=result["mult"], base=fmt(result["base"]))


def lottery_cancel(lid: str):
    """-> (result dict, None) or (None, error text). Everybody gets the fee back."""
    lot = lotteries().get(lid)
    if lot is None:
        return None, over_text()
    for uid in lot["players"]:
        get_user(uid)["balance"] += lot["fee"]
    del lotteries()[lid]
    save_db()
    log("LOTTERY", f"lottery {lid} cancelled, {len(lot['players'])} players refunded {lot['fee']}")
    return {"fee": lot["fee"], "count": len(lot["players"]), "lang": lot["lang"]}, None


def new_lottery(fee: int, lang: str, creator_id: int, channel_id: int) -> str:
    lid = uuid.uuid4().hex[:8]
    log("LOTTERY", f"{who(creator_id)} created lottery {lid} (fee {fee})")
    lotteries()[lid] = {
        "fee": fee,
        "lang": lang,
        "players": [],
        "creator_id": creator_id,
        "channel_id": channel_id,
        "message_id": None,  # filled in after the message is sent
    }
    return lid


def set_message_id(lid: str, message_id: int) -> None:
    lot = lotteries().get(lid)
    if lot is not None:
        lot["message_id"] = message_id
        save_db()


# ============================================================ message + buttons
def build_embed(lid: str) -> discord.Embed:
    lot = lotteries()[lid]
    lang, count = lot["lang"], len(lot["players"])
    desc = tr(lang, "lot_desc", fee=fmt(lot["fee"]), count=count, pot=fmt(lot["fee"] * count))
    if count:
        shown = [f"<@{uid}>" for uid in lot["players"][:MAX_SHOWN]]
        if count > MAX_SHOWN:
            shown.append(tr(lang, "lot_more", n=count - MAX_SHOWN))
        desc += f"\n\n**{tr(lang, 'lot_players')}:** " + " ".join(shown)
    return discord.Embed(
        title=tr(lang, "lot_title"), description=desc, color=discord.Color.gold()
    )


class LotteryView(discord.ui.View):
    """timeout=None + a custom_id on every button = a persistent view (survives restarts)."""

    def __init__(self, lid: str, lang: str):
        super().__init__(timeout=None)
        self.lid = lid
        buttons = (
            ("join", discord.ButtonStyle.success, self.on_join),
            ("start", discord.ButtonStyle.primary, self.on_start),
            ("cancel", discord.ButtonStyle.danger, self.on_cancel),
        )
        for key, style, callback in buttons:
            button = discord.ui.Button(
                label=tr(lang, f"lot_btn_{key}"),
                style=style,
                custom_id=f"lottery:{key}:{lid}",
            )
            button.callback = callback
            self.add_item(button)

    def _lang(self) -> str:
        lot = lotteries().get(self.lid)
        return lot["lang"] if lot else "en"

    async def on_join(self, interaction: discord.Interaction):
        ok, text = lottery_join(self.lid, interaction.user.id)
        if not ok:
            await interaction.response.send_message(text, ephemeral=True)
            return
        await interaction.response.edit_message(embed=build_embed(self.lid), view=self)
        await interaction.followup.send(text, ephemeral=True)

    async def on_start(self, interaction: discord.Interaction):
        if not is_owner(interaction.user.id):
            await interaction.response.send_message(
                tr(self._lang(), "lot_owner_only"), ephemeral=True
            )
            return
        result, error = lottery_draw(self.lid)
        if error:
            await interaction.response.send_message(error, ephemeral=True)
            return
        lang, winner = result["lang"], f"<@{result['winner']}>"
        final = discord.Embed(
            title=tr(lang, "lot_final_title"),
            description=tr(
                lang, "lot_final_desc",
                winner=winner, pot=fmt(result["pot"]), count=result["count"],
            ) + bonus_line(result),
            color=discord.Color.gold(),
        )
        await interaction.response.edit_message(embed=final, view=None)
        self.stop()
        # a normal message, so the winner really gets pinged
        await interaction.followup.send(
            tr(lang, "lot_winner", winner=winner, pot=fmt(result["pot"]), count=result["count"]) + bonus_line(result)
        )

    async def on_cancel(self, interaction: discord.Interaction):
        if not is_owner(interaction.user.id):
            await interaction.response.send_message(
                tr(self._lang(), "lot_owner_only"), ephemeral=True
            )
            return
        result, error = lottery_cancel(self.lid)
        if error:
            await interaction.response.send_message(error, ephemeral=True)
            return
        lang = result["lang"]
        text = tr(lang, "lot_cancelled", fee=fmt(result["fee"]), count=result["count"])
        final = discord.Embed(
            title=tr(lang, "lot_cancel_title"), description=text, color=discord.Color.red()
        )
        await interaction.response.edit_message(embed=final, view=None)
        self.stop()


# ============================================================ commands
@commands.command(name="lottery", aliases=["قرعة"])
@commands.guild_only()
@prefix_admin()
async def lottery_prefix(ctx, fee: int):
    """!lottery <entry fee>   (admins)"""
    lang = lang_ctx(ctx)
    if fee <= 0:
        await ctx.send("❌ " + tr(lang, "err_zero"))
        return
    lid = new_lottery(fee, lang, ctx.author.id, ctx.channel.id)
    try:
        message = await ctx.send(embed=build_embed(lid), view=LotteryView(lid, lang))
    except Exception:
        lotteries().pop(lid, None)
        raise
    set_message_id(lid, message.id)


@app_commands.command(name="lottery", description="start a lottery, one random player wins everyone's money (admins)")
@app_commands.describe(fee="entry fee that every player pays")
@app_commands.guild_only()
@slash_admin()
async def lottery_slash(
    interaction: discord.Interaction,
    fee: app_commands.Range[int, 1, MAX_AMOUNT],
):
    lang = lang_slash(interaction)
    lid = new_lottery(fee, lang, interaction.user.id, interaction.channel_id)
    try:
        await interaction.response.send_message(
            embed=build_embed(lid), view=LotteryView(lid, lang)
        )
        message = await interaction.original_response()
    except Exception:
        lotteries().pop(lid, None)
        raise
    set_message_id(lid, message.id)


# ============================================================ restart support
async def on_load(bot):
    """Runs when the bot starts: re-attach the buttons of lotteries that are still running."""
    changed = False
    for lid, lot in list(lotteries().items()):
        if lot.get("message_id"):
            bot.add_view(LotteryView(lid, lot.get("lang", "en")), message_id=int(lot["message_id"]))
        else:
            # the message was never sent: give the money back and forget it
            for uid in lot["players"]:
                get_user(uid)["balance"] += lot["fee"]
            del lotteries()[lid]
            changed = True
    if changed:
        save_db()

"""Every message is printed in the console (server/#channel, who, text).

Banned words (en.txt / ar.txt, see core/wordfilter.py): the message is deleted, the author loses
PENALTY coins, and the console only says that a banned word was blocked, NEVER what it was.
Needs the Manage Messages permission for the bot, and the message_content intent (already on).
"""
import discord

from core.log import filter_deleted, log, where, who
from core.wordfilter import find_banned

PENALTY = 100            # coins taken for each deleted message
WARN_SECONDS = 8         # how long the warning stays in the channel (0 = no warning)
EXEMPT_ADMINS = False    # True = owners and admins are never checked

TEXT = {
    "en": "🚫 {mention} your message had a banned word and was deleted. {cut}",
    "ar": "🚫 {mention} رسالتك فيها كلمة ممنوعة وانحذفت. {cut}",
}


def take_coins(user_id: int) -> int:
    """Takes up to PENALTY from the balance, returns how much was really taken (0 without economy)."""
    try:
        from commands.economy._storage import get_user, save_db
    except ImportError:
        return 0
    user = get_user(user_id)
    taken = min(PENALTY, user["balance"])
    user["balance"] -= taken
    save_db()
    return taken


def describe_attachments(message) -> str:
    n = len(message.attachments)
    return f" [+{n} attachment{'s' if n != 1 else ''}]" if n else ""


async def setup(bot):
    async def check(message: discord.Message, kind: str):
        if message.author.bot:
            return
        lang = find_banned(message.content)
        exempt = False
        if lang and EXEMPT_ADMINS and message.guild is not None:
            from core.permissions import is_admin
            exempt = is_admin(message.author.id)

        if lang is None or exempt or message.guild is None:
            log(kind, f"{where(message.channel)} | {who(message.author)}: "
                      f"{message.content}{describe_attachments(message)}")
            return

        filter_deleted.add(message.id)
        try:
            await message.delete()
        except discord.NotFound:
            return  # already deleted
        except discord.Forbidden:
            filter_deleted.discard(message.id)
            log("ERROR", f"banned word from {who(message.author)} in {where(message.channel)}, "
                         "but I can't delete it: the bot needs the Manage Messages permission")
            return
        taken = take_coins(message.author.id)
        log("BLOCK", f"{where(message.channel)} | {who(message.author)}: banned word ({lang}), "
                     f"message deleted, -{taken} coins")
        if WARN_SECONDS:
            try:
                from commands.economy._config import CURRENCY
            except ImportError:
                CURRENCY = ""
            cut = f"-{taken:,} {CURRENCY}".strip() if taken else ""
            await message.channel.send(TEXT[lang].format(mention=message.author.mention, cut=cut),
                                       delete_after=WARN_SECONDS,
                                       allowed_mentions=discord.AllowedMentions(users=[message.author]))

    async def on_message(message):
        await check(message, "MSG")

    async def on_message_edit(before, after):
        if before.content != after.content:
            await check(after, "EDIT")

    async def on_message_delete(message):
        if message.id in filter_deleted:
            filter_deleted.discard(message.id)
            return  # the word filter already logged this one
        if message.author.bot:
            return
        log("DEL", f"{where(message.channel)} | message of {who(message.author)} was deleted")

    bot.add_listener(on_message, "on_message")
    bot.add_listener(on_message_edit, "on_message_edit")
    bot.add_listener(on_message_delete, "on_message_delete")

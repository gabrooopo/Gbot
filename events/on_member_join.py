from core.config import MAIN_CHANNEL
from core.log import log, who


async def setup(bot):
    async def on_member_join(member):
        channel = bot.get_channel(MAIN_CHANNEL)
        if channel is not None:
            await channel.send(f"welcome {member.mention}")
        log("JOIN", f"{who(member)} joined {member.guild.name}")

    bot.add_listener(on_member_join, "on_member_join")

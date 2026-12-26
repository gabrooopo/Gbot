from core.log import log, who


async def setup(bot):
    async def on_member_remove(member):
        log("LEAVE", f"{who(member)} left {member.guild.name}")

    bot.add_listener(on_member_remove, "on_member_remove")

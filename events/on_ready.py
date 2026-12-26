from core.config import MAIN_CHANNEL
from core.log import log
from core.storage import data, is_restarting, save_data


async def setup(bot):
    async def on_ready():
        log("BOT", f"ready as {bot.user} (id {bot.user.id}), {bot.synced_count} synced commands, "
                   f"{len(bot.guilds)} server(s): " + ", ".join(g.name for g in bot.guilds))

        if is_restarting():
            # prefer the channel where /restart or !rrestart was used
            channel = bot.get_channel(data.get("re-channel") or MAIN_CHANNEL)
            if channel is not None:
                await channel.send("DONE!")
            log("BOT", "restart finished")

        data["restarting"] = False
        data["re-channel"] = None
        data["re-id"] = None
        save_data()

    bot.add_listener(on_ready, "on_ready")

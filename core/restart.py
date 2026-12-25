"""Shared restart logic (used by both !rrestart and /restart)."""
import os
import sys

from .storage import data, save_data


async def restart_bot(bot, channel_id: int) -> None:
    data["restarting"] = True
    data["re-channel"] = channel_id  # on_ready sends "DONE!" here
    save_data()
    await bot.close()  # also writes everything to data.db
    os.execv(sys.executable, [sys.executable] + sys.argv)

import discord
from discord import app_commands

from core.log import log, who
from core.permissions import is_admin, is_owner, slash_owner
from core.storage import data, save_data

TIER_KEYS = ("low_admins", "mid_admins", "high_admins")


@app_commands.command(name="remove_admin", description="remove an admin!")
@app_commands.describe(person="the admin you wanna remove!")
@slash_owner()
async def remove_admin(interaction: discord.Interaction, person: discord.Member):
    removed = False
    for key in TIER_KEYS:  # remove from every tier they are in
        if person.id in data[key]:
            data[key].remove(person.id)
            removed = True

    if not removed:
        if is_owner(person.id):
            msg = f"{person.mention} is an owner, owners cannot be removed with this command (use the panel or data.db)!"
        else:
            msg = f"{person.mention} is not an admin!"
        await interaction.response.send_message(msg, ephemeral=True)
        return

    save_data()
    log("ADMIN", f"{who(interaction.user)} removed {who(person)} from the admin tiers")
    if is_admin(person.id):  # still an owner
        msg = f"{person.mention} was removed from the admin tiers (still an owner)."
    else:
        msg = f"{person.mention} is no longer an admin!"
    await interaction.response.send_message(msg)


async def setup(bot):
    bot.tree.add_command(remove_admin)

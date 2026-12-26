import discord
from discord import app_commands
from core.log import log, who
from core.permissions import slash_owner
from core.storage import data, save_data


@app_commands.command(name="add_admin", description="Add a new admin")
@app_commands.describe(user="The user to promote", grade="Admin tier")
@app_commands.choices(
    grade=[
        app_commands.Choice(name="low", value="low"),
        app_commands.Choice(name="mid", value="mid"),
        app_commands.Choice(name="high", value="high"),
    ]
)
@slash_owner()
async def add_admin(
    interaction: discord.Interaction,
    user: discord.Member,
    grade: app_commands.Choice[str],
):
    key = f"{grade.value}_admins"
    if user.id in data[key]:
        await interaction.response.send_message(
            f"{user.mention} is already a {grade.value} tier admin!", ephemeral=True
        )
        return

    data[key].append(user.id)
    save_data()  # saves data.db and refreshes the admins list everywhere

    await interaction.response.send_message(
        f"{user.mention} have been added as a {grade.value} tier admin!"
    )
    log("ADMIN", f"{who(interaction.user)} added {who(user)} as a {grade.value} tier admin")


async def setup(bot):
    bot.tree.add_command(add_admin)

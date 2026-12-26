from discord.ext import commands


@commands.command()
async def test(ctx):
    """!test"""
    await ctx.send("ch")


async def setup(bot):
    bot.add_command(test)

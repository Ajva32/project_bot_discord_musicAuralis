import discord
from discord import app_commands
from discord.ext import commands


# Creamos una clase para los comandos de Julian
class Julian(commands.Cog):

    # Registramos el comando /julian
    @app_commands.command(
        name="julian",
        description="Un saludo especial para Julian"
    )
    async def julian(self, interaction: discord.Interaction):

        # Respondemos cuando alguien ejecuta /julian
        await interaction.response.send_message(
            "¡Hola Julian! Este es un saludo especial para ti desde Auralis. 🎉"
        )


# Permitimos que main.py cargue esta extensión
async def setup(bot):
    await bot.add_cog(Julian())
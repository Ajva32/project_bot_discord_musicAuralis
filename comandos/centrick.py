import discord
from discord import app_commands
from discord.ext import commands


# Creamos una clase que agrupará los comandos de Centrick
class centrick(commands.Cog):

    # Registramos el comando /centrick
    @app_commands.command(
        name="centrick",
        description="Un saludo especial para Centrick"
    )
    async def centrick(self, interaction: discord.Interaction):

        # Respondemos cuando alguien ejecuta /centrick
        await interaction.response.send_message(
            "¡Hola Cacas! Este es un saludo especial para ti desde Auralis. 🎉"
        )


# Esta función permite cargar el comando desde main.py
async def setup(bot):
    await bot.add_cog(centrick())

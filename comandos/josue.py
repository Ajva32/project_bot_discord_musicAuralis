import discord
from discord import app_commands
from discord.ext import commands


# Creamos una clase que agrupará los comandos de Josué
class Josue(commands.Cog):

    # Registramos el comando /josue
    @app_commands.command(
        name="josue",
        description="Un saludo especial para Josué"
    )
    async def josue(self, interaction: discord.Interaction):

        # Respondemos cuando alguien ejecuta /josue
        await interaction.response.send_message(
            "¡Hola Josué! Este es un saludo especial para ti desde Auralis. 🎉"
        )


# Esta función permite cargar el comando desde main.py
async def setup(bot):
    await bot.add_cog(Josue())

# Importamos random para generar resultados aleatorios
import random

import discord
from discord import app_commands
from discord.ext import commands


# Creamos la clase Moneda
class Moneda(commands.Cog):

    # Registramos el comando
    @app_commands.command(
        name="moneda",
        description="Lanza una moneda al aire"
    )
    async def moneda(self, interaction: discord.Interaction):

        # Creamos una lista con los posibles resultados
        opciones = ["Cara", "Cruz"]

        # Seleccionamos aleatoriamente una opción
        resultado = random.choice(opciones)

        # Enviamos el resultado al usuario
        await interaction.response.send_message(
            f"🪙 Lanzando moneda...\n\n¡Salió **{resultado}**!"
        )


# Función que permite cargar el comando
async def setup(bot):
    await bot.add_cog(Moneda())
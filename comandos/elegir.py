import random

import discord
from discord import app_commands
from discord.ext import commands


# Creamos la clase Elegir
class Elegir(commands.Cog):

    # Registramos nuestro comando
    @app_commands.command(
        name="elegir",
        description="Elige aleatoriamente entre varias opciones"
    )
    @app_commands.describe(
        opciones="Escribe las opciones separadas por comas"
    )
    async def elegir(
        self,
        interaction: discord.Interaction,
        opciones: str
    ):

        # Convertimos el texto recibido en una lista
        # Cada coma separa una opción diferente
        lista = opciones.split(",")

        # Eliminamos los espacios innecesarios
        lista = [opcion.strip() for opcion in lista]

        # Eliminamos las opciones vacías
        lista = [opcion for opcion in lista if opcion]

        # Comprobamos que existan al menos dos opciones
        if len(lista) < 2:

            await interaction.response.send_message(
                "❌ Escribe al menos dos opciones separadas por comas."
            )
            return

        # Seleccionamos una opción aleatoria
        resultado = random.choice(lista)

        # Enviamos la decisión
        await interaction.response.send_message(
            f"🎲 Auralis ha decidido:\n\n**{discord.utils.escape_mentions(resultado)}**",
            allowed_mentions=discord.AllowedMentions.none()
        )


# Cargamos el comando en nuestro bot
async def setup(bot):
    await bot.add_cog(Elegir())
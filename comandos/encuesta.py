import discord
from discord import app_commands
from discord.ext import commands


# Creamos la clase Encuesta
class Encuesta(commands.Cog):

    # Registramos el comando /encuesta
    @app_commands.command(
        name="encuesta",
        description="Crea una encuesta de Sí o No"
    )
    @app_commands.describe(
        pregunta="Escribe una pregunta que pueda responderse con Sí o No"
    )
    async def encuesta(
        self,
        interaction: discord.Interaction,
        pregunta: str
    ):

        # Creamos un Embed para mostrar la encuesta
        embed = discord.Embed(
            title="📊 Nueva encuesta",
            description=discord.utils.escape_mentions(pregunta),
            color=discord.Color.green()
        )

        # Agregamos las opciones disponibles
        embed.add_field(
            name="Opciones",
            value="👍 Sí\n👎 No",
            inline=False
        )

        # Mostramos quién creó la encuesta
        embed.set_footer(
            text=f"Encuesta creada por {interaction.user.display_name}"
        )

        # Enviamos el mensaje al canal
        await interaction.response.send_message(
            embed=embed,
            allowed_mentions=discord.AllowedMentions.none()
        )

        # Obtenemos el mensaje que acabamos de enviar
        mensaje = await interaction.original_response()

        # Agregamos las reacciones para votar
        await mensaje.add_reaction("👍")
        await mensaje.add_reaction("👎")


# Permitimos cargar la extensión
async def setup(bot):
    await bot.add_cog(Encuesta())

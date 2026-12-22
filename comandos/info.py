# Importamos las bibliotecas necesarias
import discord
from discord import app_commands
from discord.ext import commands


# Creamos la clase que contiene el comando
class Info(commands.Cog):

    # Registramos el comando /info
    @app_commands.command(
        name="info",
        description="Muestra información sobre Auralis"
    )
    async def info(self, interaction: discord.Interaction):

        # Creamos un mensaje con formato Embed
        embed = discord.Embed(
            title="🎵 Auralis",
            description="Tu música, tu ambiente, tu ritmo.",
            color=discord.Color.purple()
        )

        # Agregamos información al mensaje
        embed.add_field(
            name="🤖 Nombre",
            value="Auralis",
            inline=False
        )

        embed.add_field(
            name="🐍 Lenguaje",
            value="Python",
            inline=False
        )

        embed.add_field(
            name="🎧 Propósito",
            value="Bot musical para Discord",
            inline=False
        )

        embed.add_field(
            name="⚙️ Estado",
            value="En desarrollo",
            inline=False
        )
        
        embed.add_field(
                    name="🫱🏾‍🫲🏿 Colaboradores",
                    value="K4nur & Ajva",
                    inline=False
                )

        embed.add_field(
            name="🏆 Mencion honorifica",
            value="Centrick",
            inline=False
        )
        # Enviamos la información a Discord
        await interaction.response.send_message(embed=embed)


# Permitimos cargar el archivo desde main.py
async def setup(bot):
    await bot.add_cog(Info())
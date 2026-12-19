import discord
from discord import app_commands
from discord.ext import commands


# Clase que contiene los comandos de información del servidor
class ServerInfo(commands.Cog):

    @app_commands.command(
        name="serverinfo",
        description="Muestra información del servidor"
    )
    async def serverinfo(self, interaction: discord.Interaction):

        # Obtenemos el servidor donde se ejecutó el comando
        servidor = interaction.guild

        # Comprobamos que el comando se utilizó en un servidor
        if servidor is None:
            await interaction.response.send_message(
                "Este comando solo funciona en servidores."
            )
            return

        # Creamos un Embed con los datos del servidor
        embed = discord.Embed(
            title=f"📊 Información de {servidor.name}",
            color=discord.Color.blue()
        )

        # Mostramos el propietario del servidor
        embed.add_field(
            name="👑 Propietario",
            value=f"<@{servidor.owner_id}>",
            inline=False
        )

        # Mostramos la cantidad de miembros
        cantidad = servidor.member_count

        embed.add_field(
            name="👥 Miembros",
            value=str(cantidad) if cantidad is not None else "No disponible",
            inline=False
        )

        # Mostramos la cantidad de canales
        embed.add_field(
            name="💬 Canales",
            value=str(len(servidor.channels)),
            inline=False
        )

        # Mostramos la fecha de creación
        embed.add_field(
            name="📅 Fecha de creación",
            value=servidor.created_at.strftime("%d/%m/%Y"),
            inline=False
        )

        # Agregamos el icono del servidor si existe
        if servidor.icon:
            embed.set_thumbnail(url=servidor.icon.url)

        # Enviamos la información
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(ServerInfo())
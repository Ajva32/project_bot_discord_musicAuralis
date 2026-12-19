# Importamos las bibliotecas necesarias para Auralis
import os
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv("secret.env")

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")

if not TOKEN:
    raise RuntimeError("No se encontró DISCORD_TOKEN en secret.env")

if not GUILD_ID:
    raise RuntimeError("No se encontró GUILD_ID en secret.env")

intents = discord.Intents.default()


class Auralis(commands.Bot):

    def __init__(self):
        super().__init__(
            command_prefix="!",
            intents=intents
        )

    async def setup_hook(self):
        # Cargamos musica desde la carpeta comandos/
        await self.load_extension("comandos.musica")
        print("Archivo comandos/musica.py cargado correctamente")

        # Si josue.py y julian.py también están en comandos/, usa "comandos.josue" / "comandos.julian"
        for ext in ("josue", "julian"):
            try:
                await self.load_extension(f"comandos.{ext}")
                print(f"Archivo comandos/{ext}.py cargado correctamente")
            except commands.ExtensionNotFound:
                await self.load_extension(ext)
                print(f"Archivo {ext}.py cargado correctamente")

        servidor = discord.Object(id=int(GUILD_ID))
        self.tree.copy_global_to(guild=servidor)
        comandos = await self.tree.sync(guild=servidor)

        print(f"Comandos sincronizados: {len(comandos)}")
        for comando in comandos:
            print(f"Comando disponible: /{comando.name}")


bot = Auralis()


@bot.event
async def on_ready():
    print(f"Auralis conectado como {bot.user}")


@bot.tree.command(
    name="ping",
    description="Comprueba si Auralis está funcionando"
)
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message(
        "🏓 ¡Pong! Auralis está funcionando."
    )


bot.run(TOKEN)
# Importamos las bibliotecas necesarias para Auralis
import discord
import os
from discord.ext import commands
from dotenv import load_dotenv


# Cargamos las variables privadas desde secret.env
load_dotenv("secret.env")

# Obtenemos el token y el ID del servidor
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")


# Comprobamos que las variables existan
if not TOKEN:
    raise RuntimeError("No se encontró DISCORD_TOKEN en secret.env")

if not GUILD_ID:
    raise RuntimeError("No se encontró GUILD_ID en secret.env")


# Configuramos los eventos de Discord
intents = discord.Intents.default()


# Creamos la clase principal de Auralis
class Auralis(commands.Bot):

    # Constructor del bot
    def __init__(self):

        # Inicializamos Auralis
        super().__init__(
            command_prefix="!",
            intents=intents
        )

    # Este método prepara Auralis antes de conectarse
    async def setup_hook(self):

        # Cargamos los comandos del archivo josue.py
        await self.load_extension("josue")
        print("Archivo josue.py cargado correctamente")

        # Cargamos los comandos del archivo julian.py
        await self.load_extension("julian")
        print("Archivo julian.py cargado correctamente")

        # Identificamos nuestro servidor de Discord
        servidor = discord.Object(id=int(GUILD_ID))

        # Copiamos los comandos globales al servidor
        self.tree.copy_global_to(guild=servidor)

        # Sincronizamos los comandos con Discord
        comandos = await self.tree.sync(guild=servidor)

        # Mostramos cuántos comandos fueron registrados
        print(f"Comandos sincronizados: {len(comandos)}")

        # Mostramos los nombres de los comandos registrados
        for comando in comandos:
            print(f"Comando disponible: /{comando.name}")


# Creamos una instancia de Auralis
bot = Auralis()


# Evento que se ejecuta cuando el bot se conecta
@bot.event
async def on_ready():

    # Mostramos el nombre del bot
    print(f"Auralis conectado como {bot.user}")


# Registramos el comando /ping
@bot.tree.command(
    name="ping",
    description="Comprueba si Auralis está funcionando"
)
async def ping(interaction: discord.Interaction):

    # Respondemos al usuario que ejecutó /ping
    await interaction.response.send_message(
        "🏓 ¡Pong! Auralis está funcionando."
    )


# Iniciamos Auralis con nuestro token privado
bot.run(TOKEN)
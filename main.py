# ============================================================
# AURALIS - ARCHIVO PRINCIPAL
# ============================================================

import os
import logging
from pathlib import Path

import discord

from discord.ext import commands
from dotenv import load_dotenv


# ============================================================
# CONFIGURACIÓN
# ============================================================

# Identificamos la carpeta principal del proyecto
BASE_DIR = Path(__file__).resolve().parent

# Cargamos las variables privadas
load_dotenv(BASE_DIR / "secret.env")

# Obtenemos el token
TOKEN = os.getenv("DISCORD_TOKEN")

# Comprobamos que exista
if not TOKEN:
    raise RuntimeError(
        "No se encontró DISCORD_TOKEN en secret.env"
    )


# Configuramos los registros de errores
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)

logger = logging.getLogger("auralis")


# ============================================================
# CONFIGURACIÓN DE DISCORD
# ============================================================

# Utilizaremos principalmente comandos slash
intents = discord.Intents.default()


# ============================================================
# CLASE PRINCIPAL
# ============================================================

class Auralis(commands.Bot):

    # Constructor
    def __init__(self):

        super().__init__(
            command_prefix="!",
            intents=intents,
            help_command=None
        )

    # ========================================================
    # CARGAR COMANDOS
    # ========================================================

    async def setup_hook(self):

        print("\n========== INICIANDO AURALIS ==========")

        # Localizamos la carpeta de comandos
        carpeta = BASE_DIR / "comandos"

        if not carpeta.is_dir():
            raise RuntimeError(
                "No existe la carpeta comandos"
            )

        # Buscamos los archivos Python
        archivos = sorted(carpeta.glob("*.py"))

        # Cargamos automáticamente los archivos encontrados
        for archivo in archivos:

            # No intentamos cargar archivos especiales
            if archivo.name.startswith("_"):
                continue

            # Construimos el nombre de la extensión
            extension = f"comandos.{archivo.stem}"

            try:

                await self.load_extension(extension)

                print(
                    f"✅ Extensión cargada: {extension}"
                )

            except Exception:

                logger.exception(
                    "No se pudo cargar %s",
                    extension
                )

                # Detenemos el inicio si falla una extensión
                raise

        # ====================================================
        # MOSTRAR COMANDOS LOCALES
        # ====================================================

        comandos_locales = self.tree.get_commands()

        print(
            f"\nComandos locales: {len(comandos_locales)}"
        )

        for comando in comandos_locales:
            print(f"Local: /{comando.name}")

        # ====================================================
        # SINCRONIZACIÓN GLOBAL
        # ====================================================

        # Registramos los comandos para todos los servidores
        comandos = await self.tree.sync()

        print(
            f"\n✅ Comandos globales sincronizados: "
            f"{len(comandos)}"
        )

        for comando in comandos:
            print(f"Disponible: /{comando.name}")

        print("\n========== AURALIS PREPARADO ==========\n")


# ============================================================
# CREAR BOT
# ============================================================

bot = Auralis()


# ============================================================
# EVENTO DE CONEXIÓN
# ============================================================

@bot.event
async def on_ready():

    print("\n================================")
    print("       AURALIS MUSIC BOT")
    print("================================")

    print(f"Bot conectado: {bot.user}")

    print(f"ID: {bot.user.id}")

    print(f"Servidores: {len(bot.guilds)}")

    # Mostramos los servidores conectados
    for servidor in bot.guilds:

        print(
            f"Servidor: {servidor.name} "
            f"| ID: {servidor.id}"
        )

    print("Estado: ONLINE")

    print("================================\n")


# ============================================================
# COMANDO /PING
# ============================================================

@bot.tree.command(
    name="ping",
    description="Comprueba si Auralis está funcionando"
)
async def ping(interaction: discord.Interaction):

    await interaction.response.send_message(
        "🏓 ¡Pong! Auralis está funcionando."
    )


# ============================================================
# CONTROL DE ERRORES
# ============================================================

@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error
):

    # Registramos el error completo
    logger.error(
        "Error ejecutando un comando",
        exc_info=(
            type(error),
            error,
            error.__traceback__
        )
    )

    mensaje = (
        "❌ Auralis encontró un problema. "
        "Revisa Git Bash."
    )

    try:

        if interaction.response.is_done():

            await interaction.followup.send(
                mensaje,
                ephemeral=True
            )

        else:

            await interaction.response.send_message(
                mensaje,
                ephemeral=True
            )

    except discord.HTTPException:

        logger.exception(
            "No se pudo enviar el mensaje de error"
        )


# ============================================================
# INICIAR AURALIS
# ============================================================

if __name__ == "__main__":

    print("Preparando conexión con Discord...")

    bot.run(
        TOKEN,
        log_handler=None
    )
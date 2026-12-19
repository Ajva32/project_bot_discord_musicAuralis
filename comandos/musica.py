# ============================================================
# AURALIS - REPRODUCTOR MUSICAL
# ============================================================

# Importamos las bibliotecas necesarias
import asyncio
import logging
import sys
import discord
import yt_dlp

from pathlib import Path
from collections import deque
from urllib.parse import urlparse
from discord import app_commands
from discord.ext import commands


# ============================================================
# CONFIGURACIÓN DE YOUTUBE
# ============================================================

YDL_OPTIONS = {
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "skip_download": True
}


# ============================================================
# CONFIGURACIÓN DE FFMPEG
# ============================================================

FFMPEG_OPTIONS = {
    "before_options": (
        "-reconnect 1 "
        "-reconnect_streamed 1 "
        "-reconnect_delay_max 5"
    ),
    "options": "-vn"
}


# ============================================================
# FUNCIÓN PARA BUSCAR CANCIONES
# ============================================================

def buscar_cancion(busqueda):

    # Eliminamos espacios innecesarios
    busqueda = busqueda.strip()

    if not busqueda:
        raise ValueError("Debes escribir una canción.")

    # Comprobamos si el usuario proporcionó una URL
    parsed = urlparse(busqueda)

    if parsed.scheme in ("http", "https"):

        dominio = (parsed.hostname or "").lower()

        # Enlaces compatibles con esta primera versión
        dominios = {
            "youtube.com",
            "www.youtube.com",
            "m.youtube.com",
            "music.youtube.com",
            "youtu.be"
        }

        if dominio not in dominios:
            raise ValueError(
                "Por ahora solamente aceptamos enlaces de YouTube."
            )

        consulta = busqueda

    else:

        # Buscamos por nombre y seleccionamos el primer resultado
        consulta = f"ytsearch1:{busqueda}"

    # Consultamos la información sin descargar el archivo
    with yt_dlp.YoutubeDL(YDL_OPTIONS) as ydl:

        informacion = ydl.extract_info(
            consulta,
            download=False
        )

        if not informacion:
            raise ValueError("No se encontró la canción.")

        # Si recibimos resultados de búsqueda
        if "entries" in informacion:

            entradas = [
                entrada
                for entrada in informacion["entries"]
                if entrada is not None
            ]

            if not entradas:
                raise ValueError("No se encontraron resultados.")

            informacion = entradas[0]

        titulo = informacion.get(
            "title",
            "Canción desconocida"
        )

        enlace = informacion.get("webpage_url")

        audio = informacion.get("url")

        if not audio:
            raise ValueError(
                "No se pudo obtener la fuente de audio."
            )

        return {
            "titulo": titulo,
            "enlace": enlace or busqueda,
            "audio": audio,
            "acodec": informacion.get("acodec"),
            "vcodec": informacion.get("vcodec")
        }


# ============================================================
# CLASE PRINCIPAL DE MÚSICA
# ============================================================

class Musica(commands.Cog):

    # Constructor
    def __init__(self, bot):

        self.bot = bot

        # Guardamos una cola para cada servidor
        self.colas = {}

        # Guardamos la canción que está sonando
        self.actuales = {}

        # Controlamos las sesiones de reproducción
        self.sesiones = {}

        # Evitamos iniciar varias canciones simultáneamente
        self.bloqueos = {}

    # ========================================================
    # OBTENER COLA
    # ========================================================

    def obtener_cola(self, servidor_id):

        if servidor_id not in self.colas:
            self.colas[servidor_id] = deque()

        return self.colas[servidor_id]

    # ========================================================
    # OBTENER BLOQUEO
    # ========================================================

    def obtener_bloqueo(self, servidor_id):

        if servidor_id not in self.bloqueos:
            self.bloqueos[servidor_id] = asyncio.Lock()

        return self.bloqueos[servidor_id]

    # ========================================================
    # INVALIDAR SESIÓN
    # ========================================================

    def invalidar_sesion(self, servidor_id):

        # Impide que callbacks antiguos inicien otra canción
        self.sesiones[servidor_id] = (
            self.sesiones.get(servidor_id, 0) + 1
        )

    # ========================================================
    # VALIDAR CANAL DE VOZ
    # ========================================================

    async def validar_voz(self, interaction):

        # Comprobamos que estamos dentro de un servidor
        if interaction.guild is None:

            await interaction.response.send_message(
                "❌ Este comando solo funciona en servidores.",
                ephemeral=True
            )

            return None

        usuario = interaction.user

        # Comprobamos que el usuario esté conectado a voz
        if (
            not isinstance(usuario, discord.Member)
            or not usuario.voice
            or not usuario.voice.channel
        ):

            await interaction.response.send_message(
                "❌ Primero debes entrar a un canal de voz.",
                ephemeral=True
            )

            return None

        canal = usuario.voice.channel

        voz = interaction.guild.voice_client

        # Si Auralis ya está conectado, comprobamos el canal
        if voz and voz.channel != canal:

            await interaction.response.send_message(
                "❌ Debes estar en el mismo canal que Auralis.",
                ephemeral=True
            )

            return None

        return canal

    # ========================================================
    # CONECTAR AURALIS
    # ========================================================

    async def conectar_voz(self, interaction, canal):

        voz = interaction.guild.voice_client

        # Si no tenemos conexión, creamos una
        if voz is None:

            print("🔊 Conectando al canal de voz...")

            voz = await canal.connect()

            print("✅ Conexión de voz establecida.")

        elif not voz.is_connected():

            # Recuperamos una conexión que haya quedado inactiva
            await voz.disconnect(force=True)

            voz = await canal.connect()

        return voz

    # ========================================================
    # REPRODUCIR SIGUIENTE CANCIÓN
    # ========================================================

    async def reproducir_siguiente(self, servidor_id, sesion):

        bloqueo = self.obtener_bloqueo(servidor_id)

        async with bloqueo:

            # Verificamos que la sesión siga activa
            if self.sesiones.get(servidor_id, 0) != sesion:
                return

            servidor = self.bot.get_guild(servidor_id)

            if servidor is None:
                return

            voz = servidor.voice_client

            if voz is None or not voz.is_connected():
                return

            # Evitamos reproducir dos canciones a la vez
            if voz.is_playing() or voz.is_paused():
                return

            cola = self.obtener_cola(servidor_id)

            # Recorremos las canciones pendientes
            while cola:

                cancion = cola.popleft()

                try:

                    print(f"🎵 Preparando: {cancion['titulo']}")

                    # Reutilizamos el stream si ya viene; solo refrescamos si falta
                    informacion = cancion
                    if not informacion.get("audio"):
                        informacion = await asyncio.to_thread(
                            buscar_cancion,
                            cancion["enlace"]
                        )

                    print(
                        "🔎 Stream:",
                        f"acodec={informacion.get('acodec')}",
                        f"vcodec={informacion.get('vcodec')}",
                        f"url={str(informacion.get('audio'))[:80]}..."
                    )

                    # Verificamos que no se haya detenido Auralis
                    if self.sesiones.get(servidor_id, 0) != sesion:
                        return

                    if not voz.is_connected():
                        return

                    # FFmpeg decodifica a PCM para que discord.py codifique Opus
                    audio = discord.FFmpegPCMAudio(
                        informacion["audio"],
                        before_options=FFMPEG_OPTIONS["before_options"],
                        options=FFMPEG_OPTIONS["options"],
                        stderr=sys.stderr
                    )

                    print("✅ FFmpeg iniciado.")

                    # Esta función se ejecuta cuando termina el audio
                    def al_terminar(error):

                        if error:
                            logging.error(
                                "Error durante la reproducción: %s",
                                error
                            )

                        # Programamos la siguiente canción
                        # desde el bucle principal de asyncio
                        futuro = asyncio.run_coroutine_threadsafe(
                            self.reproducir_siguiente(
                                servidor_id,
                                sesion
                            ),
                            self.bot.loop
                        )

                        def comprobar_error(resultado):

                            try:
                                resultado.result()

                            except Exception:
                                logging.exception(
                                    "Error al avanzar la cola"
                                )

                        futuro.add_done_callback(comprobar_error)

                    # Iniciamos la reproducción
                    voz.play(
                        audio,
                        after=al_terminar
                    )

                    # Guardamos la canción actual
                    self.actuales[servidor_id] = informacion

                    print(f"▶️ Reproduciendo: {informacion['titulo']}")
                    print(f"Conectado: {voz.is_connected()}")
                    print(f"Reproductor activo: {voz.is_playing()}")

                    return

                except Exception:

                    logging.exception(
                        "Error al preparar la canción"
                    )

            # No quedan canciones
            self.actuales.pop(servidor_id, None)

            print("📭 La cola de Auralis terminó.")

    # ========================================================
    # COMANDO /PLAY
    # ========================================================

    @app_commands.command(
        name="play",
        description="Busca y reproduce una canción"
    )
    @app_commands.describe(
        cancion="Nombre de la canción o enlace de YouTube"
    )
    async def play(
        self,
        interaction: discord.Interaction,
        cancion: str
    ):

        canal = await self.validar_voz(interaction)

        if canal is None:
            return

        await interaction.response.defer()

        try:

            # Buscamos la canción
            informacion = await asyncio.to_thread(
                buscar_cancion,
                cancion
            )

            servidor_id = interaction.guild.id

            # Conectamos Auralis
            voz = await self.conectar_voz(
                interaction,
                canal
            )

            # Agregamos la canción a la cola
            cola = self.obtener_cola(servidor_id)

            cola.append(informacion)

            print(f"📥 Agregada a la cola: {informacion['titulo']}")

            sesion = self.sesiones.setdefault(
                servidor_id,
                0
            )

            reproduciendo = (
                voz.is_playing() or voz.is_paused()
            )

            # Si no hay música, iniciamos la cola
            if not reproduciendo:

                await self.reproducir_siguiente(
                    servidor_id,
                    sesion
                )

            titulo = discord.utils.escape_markdown(
                informacion["titulo"]
            )

            if reproduciendo:

                mensaje = "📥 Canción agregada a la cola."

            elif voz.is_playing():

                mensaje = "🎵 Reproducción iniciada."

            else:

                mensaje = (
                    "❌ No pude iniciar el audio. "
                    "Revisa la consola."
                )

            await interaction.followup.send(
                f"{mensaje}\n**{titulo}**",
                allowed_mentions=discord.AllowedMentions.none()
            )

        except Exception:

            logging.exception("Error en /play")

            await interaction.followup.send(
                "❌ Ocurrió un error al preparar la canción."
            )

    # ========================================================
    # COMANDO /PAUSE
    # ========================================================

    @app_commands.command(
        name="pause",
        description="Pausa la reproducción"
    )
    async def pause(self, interaction: discord.Interaction):

        if await self.validar_voz(interaction) is None:
            return

        voz = interaction.guild.voice_client

        if voz and voz.is_playing():

            voz.pause()

            await interaction.response.send_message(
                "⏸️ Música pausada."
            )

        else:

            await interaction.response.send_message(
                "❌ No hay música reproduciéndose.",
                ephemeral=True
            )

    # ========================================================
    # COMANDO /RESUME
    # ========================================================

    @app_commands.command(
        name="resume",
        description="Continúa la reproducción"
    )
    async def resume(self, interaction: discord.Interaction):

        if await self.validar_voz(interaction) is None:
            return

        voz = interaction.guild.voice_client

        if voz and voz.is_paused():

            voz.resume()

            await interaction.response.send_message(
                "▶️ Música reanudada."
            )

        else:

            await interaction.response.send_message(
                "❌ No hay ninguna canción pausada.",
                ephemeral=True
            )

    # ========================================================
    # COMANDO /SKIP
    # ========================================================

    @app_commands.command(
        name="skip",
        description="Salta a la siguiente canción"
    )
    async def skip(self, interaction: discord.Interaction):

        if await self.validar_voz(interaction) is None:
            return

        voz = interaction.guild.voice_client

        if voz and (voz.is_playing() or voz.is_paused()):

            # Al detenerse, el callback activa la siguiente
            voz.stop()

            await interaction.response.send_message(
                "⏭️ Saltando a la siguiente canción."
            )

        else:

            await interaction.response.send_message(
                "❌ No hay ninguna canción reproduciéndose.",
                ephemeral=True
            )

    # ========================================================
    # COMANDO /QUEUE
    # ========================================================

    @app_commands.command(
        name="queue",
        description="Muestra la cola musical"
    )
    async def queue(self, interaction: discord.Interaction):

        if interaction.guild is None:

            await interaction.response.send_message(
                "❌ Este comando solo funciona en servidores.",
                ephemeral=True
            )

            return

        cola = self.obtener_cola(interaction.guild.id)

        if not cola:

            await interaction.response.send_message(
                "📭 No hay canciones pendientes."
            )

            return

        canciones = list(cola)[:10]

        mensaje = "\n".join(
            f"{numero}. "
            f"{discord.utils.escape_markdown(cancion['titulo'])}"
            for numero, cancion in enumerate(canciones, 1)
        )

        await interaction.response.send_message(
            f"🎵 **Cola de Auralis:**\n{mensaje[:1700]}",
            allowed_mentions=discord.AllowedMentions.none()
        )

    # ========================================================
    # COMANDO /CLEAR
    # ========================================================

    @app_commands.command(
        name="clear",
        description="Vacía la cola de reproducción"
    )
    async def clear(self, interaction: discord.Interaction):

        if await self.validar_voz(interaction) is None:
            return

        cola = self.obtener_cola(interaction.guild.id)

        cola.clear()

        await interaction.response.send_message(
            "🗑️ Cola de reproducción vaciada."
        )

    # ========================================================
    # COMANDO /STOP
    # ========================================================

    @app_commands.command(
        name="stop",
        description="Detiene la música y limpia la cola"
    )
    async def stop(self, interaction: discord.Interaction):

        if await self.validar_voz(interaction) is None:
            return

        servidor_id = interaction.guild.id

        # Invalidamos la sesión anterior
        self.invalidar_sesion(servidor_id)

        # Limpiamos la cola
        self.obtener_cola(servidor_id).clear()

        self.actuales.pop(servidor_id, None)

        voz = interaction.guild.voice_client

        if voz:
            voz.stop()

        await interaction.response.send_message(
            "⏹️ Música detenida y cola vaciada."
        )

    # ========================================================
    # COMANDO /LEAVE
    # ========================================================

    @app_commands.command(
        name="leave",
        description="Desconecta Auralis del canal de voz"
    )
    async def leave(self, interaction: discord.Interaction):

        if await self.validar_voz(interaction) is None:
            return

        servidor_id = interaction.guild.id

        # Invalidamos la sesión activa
        self.invalidar_sesion(servidor_id)

        self.obtener_cola(servidor_id).clear()

        self.actuales.pop(servidor_id, None)

        voz = interaction.guild.voice_client

        if voz:

            voz.stop()

            await voz.disconnect()

        await interaction.response.send_message(
            "👋 Auralis salió del canal de voz."
        )

    # ========================================================
    # COMANDO /NOWPLAYING
    # ========================================================

    @app_commands.command(
        name="nowplaying",
        description="Muestra la canción actual"
    )
    async def nowplaying(
        self,
        interaction: discord.Interaction
    ):

        if interaction.guild is None:

            await interaction.response.send_message(
                "❌ Este comando solo funciona en servidores.",
                ephemeral=True
            )

            return

        servidor_id = interaction.guild.id

        voz = interaction.guild.voice_client

        cancion = self.actuales.get(servidor_id)

        if not cancion or not voz or not (
            voz.is_playing() or voz.is_paused()
        ):

            await interaction.response.send_message(
                "📭 No hay ninguna canción reproduciéndose."
            )

            return

        titulo = discord.utils.escape_markdown(
            cancion["titulo"]
        )

        await interaction.response.send_message(
            f"🎧 **Ahora suena:** {titulo}",
            allowed_mentions=discord.AllowedMentions.none()
        )

    # ========================================================
    # COMANDO /TESTAUDIO
    # ========================================================

    @app_commands.command(
        name="testaudio",
        description="Comprueba el sistema de audio de Auralis"
    )
    async def testaudio(
        self,
        interaction: discord.Interaction
    ):

        # Verificamos que el usuario esté en un canal de voz
        canal = await self.validar_voz(interaction)

        if canal is None:
            return

        await interaction.response.defer()

        # Buscamos el archivo de prueba en la carpeta principal
        archivo = (
            Path(__file__).resolve().parent.parent
            / "prueba.opus"
        )

        if not archivo.is_file():

            await interaction.followup.send(
                "❌ No encontré prueba.opus en la carpeta principal."
            )

            return

        try:

            # Obtenemos o creamos la conexión de voz
            voz = await self.conectar_voz(
                interaction,
                canal
            )

            servidor_id = interaction.guild.id

            # Cancelamos la sesión musical anterior
            self.invalidar_sesion(servidor_id)

            # Vaciamos la cola para realizar la prueba
            self.obtener_cola(servidor_id).clear()

            self.actuales.pop(servidor_id, None)

            # Detenemos cualquier audio anterior
            if voz.is_playing() or voz.is_paused():
                voz.stop()

            # Prueba directa con PCM local
            audio = discord.FFmpegPCMAudio(str(archivo))

            print("🔊 Iniciando prueba de audio local...")

            voz.play(
                audio,
                after=lambda e: print("FIN TESTAUDIO:", e)
            )

            # Mostramos información de diagnóstico
            print(f"Conectado: {voz.is_connected()}")
            print(f"Reproductor activo: {voz.is_playing()}")

            # Confirmamos al usuario
            await interaction.followup.send(
                "🔊 Reproduciendo el sonido de prueba."
            )

        except Exception:

            logging.exception(
                "Error durante la prueba de audio"
            )

            await interaction.followup.send(
                "❌ Error al ejecutar la prueba de audio."
            )


# ============================================================
# CARGAR EXTENSIÓN
# ============================================================

# Esta función debe quedar fuera de la clase Musica
async def setup(bot):

    # Registramos todos los comandos musicales
    await bot.add_cog(Musica(bot))
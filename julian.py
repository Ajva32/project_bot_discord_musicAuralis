# ============================================================
# AURALIS - SISTEMA DE REPRODUCCIÓN MUSICAL
# ============================================================

import asyncio
import logging
import sys
from collections import deque
from urllib.parse import urlparse

import discord
import yt_dlp

from discord import app_commands
from discord.ext import commands


# ============================================================
# CONFIGURACIÓN
# ============================================================

logger = logging.getLogger("auralis.musica")


# Configuración para buscar canciones
YDL_OPTIONS = {
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "skip_download": True
}


# Configuración de FFmpeg
FFMPEG_OPTIONS = {
    "before_options": (
        "-reconnect 1 "
        "-reconnect_streamed 1 "
        "-reconnect_delay_max 5"
    ),
    "options": "-vn -loglevel warning"
}


# ============================================================
# BUSCADOR DE CANCIONES
# ============================================================

def buscar_cancion(busqueda):

    # Eliminamos espacios innecesarios
    busqueda = busqueda.strip()

    if not busqueda:
        raise ValueError(
            "Debes escribir el nombre de una canción."
        )

    # Comprobamos si el usuario escribió una URL
    url = urlparse(busqueda)

    if url.scheme in ("http", "https"):

        # Identificamos el dominio
        dominio = (url.hostname or "").lower()

        # Dominios aceptados en esta versión
        permitidos = {
            "youtube.com",
            "www.youtube.com",
            "music.youtube.com",
            "m.youtube.com",
            "youtu.be"
        }

        if dominio not in permitidos:

            raise ValueError(
                "Por ahora se admiten enlaces de YouTube."
            )

        consulta = busqueda

    else:

        # Buscamos por nombre
        consulta = f"ytsearch1:{busqueda}"

    # Creamos nuestro extractor
    with yt_dlp.YoutubeDL(YDL_OPTIONS) as ydl:

        informacion = ydl.extract_info(
            consulta,
            download=False
        )

        if not informacion:

            raise ValueError(
                "No se encontró la canción."
            )

        # Cuando buscamos por texto obtenemos resultados
        if "entries" in informacion:

            entradas = [
                entrada
                for entrada in informacion["entries"]
                if entrada is not None
            ]

            if not entradas:

                raise ValueError(
                    "No se encontraron resultados."
                )

            informacion = entradas[0]

        # Obtenemos los datos musicales
        titulo = informacion.get(
            "title",
            "Canción desconocida"
        )

        enlace = informacion.get("webpage_url")

        audio = informacion.get("url")

        # Comprobamos que exista una fuente
        if not audio:

            raise ValueError(
                "No se encontró una fuente de audio."
            )

        return {
            "titulo": titulo,
            "enlace": enlace or busqueda,
            "audio": audio
        }


# ============================================================
# CLASE MUSICAL
# ============================================================

class Musica(commands.Cog):

    def __init__(self, bot):

        self.bot = bot

        # Colas independientes para cada servidor
        self.colas = {}

        # Canciones actuales
        self.actuales = {}

        # Sesiones de reproducción
        self.sesiones = {}

        # Bloqueos para evitar reproducciones simultáneas
        self.bloqueos = {}

        # Servidores que están preparando una canción
        self.preparando = set()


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

        self.sesiones[servidor_id] = (
            self.sesiones.get(servidor_id, 0) + 1
        )


    # ========================================================
    # VALIDAR CANAL DE VOZ
    # ========================================================

    async def validar_voz(self, interaction):

        # Comprobamos que sea un servidor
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
                "❌ Primero entra a un canal de voz.",
                ephemeral=True
            )

            return None

        canal = usuario.voice.channel

        voz = interaction.guild.voice_client

        # Si Auralis ya está conectado, comprobamos el canal
        if voz and voz.channel != canal:

            await interaction.response.send_message(
                "❌ Debes estar en el canal de Auralis.",
                ephemeral=True
            )

            return None

        return canal


    # ========================================================
    # CONECTAR AURALIS AL CANAL
    # ========================================================

    async def conectar_voz(self, interaction, canal):

        voz = interaction.guild.voice_client

        if voz is None:

            print("Conectando Auralis al canal de voz...")

            voz = await canal.connect(
                timeout=30,
                reconnect=True,
                self_deaf=True
            )

            print("Conexión de voz establecida.")

        elif not voz.is_connected():

            await voz.disconnect(force=True)

            voz = await canal.connect(
                timeout=30,
                reconnect=True,
                self_deaf=True
            )

        return voz


    # ========================================================
    # REPRODUCIR SIGUIENTE CANCIÓN
    # ========================================================

    async def reproducir_siguiente(
        self,
        servidor_id,
        sesion
    ):

        bloqueo = self.obtener_bloqueo(servidor_id)

        async with bloqueo:

            # Comprobamos que la sesión sea válida
            if self.sesiones.get(servidor_id, 0) != sesion:
                return

            servidor = self.bot.get_guild(servidor_id)

            if servidor is None:
                return

            voz = servidor.voice_client

            if voz is None or not voz.is_connected():
                return

            # Evitamos iniciar otro audio sobre el actual
            if voz.is_playing() or voz.is_paused():
                return

            cola = self.obtener_cola(servidor_id)

            self.preparando.add(servidor_id)

            try:

                while cola:

                    # Obtenemos la siguiente canción
                    cancion = cola.popleft()

                    print(
                        f"\nPreparando canción: "
                        f"{cancion['titulo']}"
                    )

                    try:

                        # Actualizamos la fuente de audio
                        informacion = await asyncio.to_thread(
                            buscar_cancion,
                            cancion["enlace"]
                        )

                        # Comprobamos que la sesión siga activa
                        if self.sesiones.get(
                            servidor_id, 0
                        ) != sesion:
                            return

                        if not voz.is_connected():
                            return

                        # Preparamos la fuente de FFmpeg
                        audio = discord.FFmpegOpusAudio(
                            informacion["audio"],
                            before_options=FFMPEG_OPTIONS[
                                "before_options"
                            ],
                            options=FFMPEG_OPTIONS["options"],
                            codec="libopus",
                            bitrate=128,
                            stderr=sys.stderr
                        )

                        print("FFmpeg preparado correctamente.")

                        # Función que se ejecuta al terminar
                        def al_terminar(error):

                            if error:

                                logger.error(
                                    "Error de reproducción: %s",
                                    error
                                )

                            else:

                                print(
                                    "La reproducción terminó "
                                    "sin excepción del reproductor."
                                )

                            # Programamos la siguiente canción
                            futuro = asyncio.run_coroutine_threadsafe(
                                self.reproducir_siguiente(
                                    servidor_id,
                                    sesion
                                ),
                                self.bot.loop
                            )

                            # Detectamos posibles errores del callback
                            def comprobar(f):

                                try:
                                    f.result()

                                except Exception:

                                    logger.exception(
                                        "Error avanzando la cola"
                                    )

                            futuro.add_done_callback(comprobar)

                        # Iniciamos la reproducción
                        voz.play(
                            audio,
                            after=al_terminar
                        )

                        # Guardamos la canción actual
                        self.actuales[servidor_id] = informacion

                        print(
                            f"Reproduciendo: "
                            f"{informacion['titulo']}"
                        )

                        print(
                            f"Conectado: {voz.is_connected()}"
                        )

                        print(
                            f"Reproductor activo: {voz.is_playing()}"
                        )

                        return

                    except Exception:

                        logger.exception(
                            "No se pudo reproducir la canción"
                        )

                # La cola no tiene más canciones
                self.actuales.pop(servidor_id, None)

                print("La cola de Auralis terminó.")

            finally:

                self.preparando.discard(servidor_id)


    # ========================================================
    # COMANDO /PLAY
    # ========================================================

    @app_commands.command(
        name="play",
        description="Reproduce una canción por nombre o enlace"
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

            # Buscamos la canción en otro hilo
            informacion = await asyncio.to_thread(
                buscar_cancion,
                cancion
            )

            servidor_id = interaction.guild.id

            # Conectamos el bot
            voz = await self.conectar_voz(
                interaction,
                canal
            )

            # Agregamos la canción a la cola
            cola = self.obtener_cola(servidor_id)

            cola.append(informacion)

            print(
                f"Canción agregada: {informacion['titulo']}"
            )

            sesion = self.sesiones.setdefault(
                servidor_id,
                0
            )

            # Comprobamos si ya está reproduciendo
            ocupado = (
                voz.is_playing()
                or voz.is_paused()
                or servidor_id in self.preparando
            )

            # Si está libre, comenzamos
            if not ocupado:

                await self.reproducir_siguiente(
                    servidor_id,
                    sesion
                )

            titulo = discord.utils.escape_markdown(
                informacion["titulo"]
            )

            if ocupado:

                mensaje = "📥 Canción agregada a la cola."

            elif voz.is_playing():

                mensaje = "🎵 Reproducción iniciada."

            else:

                mensaje = (
                    "❌ El reproductor no pudo iniciar. "
                    "Revisa Git Bash."
                )

            await interaction.followup.send(
                f"{mensaje}\n**{titulo}**",
                allowed_mentions=discord.AllowedMentions.none()
            )

        except Exception:

            logger.exception("Error en /play")

            await interaction.followup.send(
                "❌ No pude preparar la canción. "
                "Revisa Git Bash."
            )


    # ========================================================
    # COMANDO /PAUSE
    # ========================================================

    @app_commands.command(
        name="pause",
        description="Pausa la música"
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
                "▶️ Reproducción reanudada."
            )

        else:

            await interaction.response.send_message(
                "❌ No hay música pausada.",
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

        if voz and (
            voz.is_playing() or voz.is_paused()
        ):

            # Esto activa el callback de reproducción
            voz.stop()

            await interaction.response.send_message(
                "⏭️ Saltando canción."
            )

        else:

            await interaction.response.send_message(
                "❌ No hay ninguna canción activa.",
                ephemeral=True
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

        # Cancelamos la sesión anterior
        self.invalidar_sesion(servidor_id)

        # Vaciamos la cola
        self.obtener_cola(servidor_id).clear()

        self.actuales.pop(servidor_id, None)

        voz = interaction.guild.voice_client

        if voz:
            voz.stop()

        await interaction.response.send_message(
            "⏹️ Reproducción detenida."
        )


    # ========================================================
    # COMANDO /QUEUE
    # ========================================================

    @app_commands.command(
        name="queue",
        description="Muestra las canciones pendientes"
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
            f"{discord.utils.escape_markdown(c['titulo'])}"
            for numero, c in enumerate(canciones, 1)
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
        description="Vacía las canciones pendientes"
    )
    async def clear(self, interaction: discord.Interaction):

        if await self.validar_voz(interaction) is None:
            return

        self.obtener_cola(
            interaction.guild.id
        ).clear()

        await interaction.response.send_message(
            "🗑️ Cola vaciada."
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

        self.invalidar_sesion(servidor_id)

        self.obtener_cola(servidor_id).clear()

        self.actuales.pop(servidor_id, None)

        voz = interaction.guild.voice_client

        if voz:

            voz.stop()

            await voz.disconnect()

        await interaction.response.send_message(
            "👋 Auralis salió del canal."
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
                "📭 No hay ninguna canción sonando."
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
        description="Comprueba la transmisión de audio"
    )
    async def testaudio(
        self,
        interaction: discord.Interaction
    ):

        canal = await self.validar_voz(interaction)

        if canal is None:
            return

        await interaction.response.defer()

        try:

            # Conectamos Auralis al canal
            voz = await self.conectar_voz(
                interaction,
                canal
            )

            servidor_id = interaction.guild.id

            # Cancelamos la reproducción musical anterior
            self.invalidar_sesion(servidor_id)

            self.obtener_cola(servidor_id).clear()

            self.actuales.pop(servidor_id, None)

            # Detenemos cualquier reproducción
            if voz.is_playing() or voz.is_paused():
                voz.stop()

            # Generamos un tono directamente con FFmpeg
            # No necesitamos archivos ni enlaces de YouTube
            audio = discord.FFmpegOpusAudio(
                "sine=frequency=440:duration=5",
                before_options="-f lavfi",
                options="-vn -loglevel info",
                codec="libopus",
                bitrate=128,
                stderr=sys.stderr
            )

            # Función que se ejecutará al terminar
            def al_terminar(error):

                if error:

                    logger.error(
                        "Error en prueba de audio: %s",
                        error
                    )

                else:

                    print(
                        "La prueba de audio terminó."
                    )

            # Reproducimos el sonido
            voz.play(
                audio,
                after=al_terminar
            )

            print("\n========== PRUEBA DE AUDIO ==========")

            print(
                f"Conexión activa: {voz.is_connected()}"
            )

            print(
                f"Reproduciendo: {voz.is_playing()}"
            )

            print(
                f"Fuente Opus: {audio.is_opus()}"
            )

            print("=====================================\n")

            await interaction.followup.send(
                "🔊 Reproduciendo tono de prueba de 5 segundos."
            )

        except Exception:

            logger.exception(
                "Error durante /testaudio"
            )

            await interaction.followup.send(
                "❌ No se pudo ejecutar la prueba de audio."
            )


# ============================================================
# CARGAR EXTENSIÓN
# ============================================================

async def setup(bot):

    await bot.add_cog(Musica(bot))
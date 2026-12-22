# ============================================================
# AURALIS - REPRODUCTOR MUSICAL
# ============================================================

# Importamos las bibliotecas necesarias
import asyncio
import logging
import sys
import re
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


def formatear_duracion(segundos, en_vivo=False):
    if en_vivo:
        return "En vivo"
    if segundos is None or segundos < 0:
        return "Duración no disponible"

    minutos, segundos = divmod(int(segundos), 60)
    horas, minutos = divmod(minutos, 60)
    if horas:
        return f"{horas}:{minutos:02d}:{segundos:02d}"
    return f"{minutos}:{segundos:02d}"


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
            "id": informacion.get("id"),
            "enlace": enlace or busqueda,
            "audio": audio,
            "duracion": informacion.get("duration"),
            "en_vivo": informacion.get("is_live", False),
            "acodec": informacion.get("acodec"),
            "vcodec": informacion.get("vcodec")
        }


def obtener_mix(video_id):
    """Obtiene solo metadatos. Cada pista se resuelve al llegar su turno."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id or ""):
        return []
    opciones = {
        **YDL_OPTIONS,
        "noplaylist": False,
        "extract_flat": "in_playlist",
        "playlistend": 25,
        "socket_timeout": 10,
        "retries": 1,
        "extractor_retries": 1,
        "ignoreerrors": True,
    }
    url = f"https://www.youtube.com/watch?v={video_id}&list=RD{video_id}&start_radio=1"
    vistos = {video_id}
    pistas = []
    with yt_dlp.YoutubeDL(opciones) as ydl:
        resultado = ydl.extract_info(url, download=False) or {}
        for entrada in resultado.get("entries") or ():
            if not entrada or entrada.get("live_status") in ("is_live", "is_upcoming"):
                continue
            clave = entrada.get("id")
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", clave or "") or clave in vistos:
                continue
            vistos.add(clave)
            pistas.append({
                "id": clave,
                "titulo": entrada.get("title") or "Canción de YouTube",
                "enlace": f"https://www.youtube.com/watch?v={clave}",
            })
            if len(pistas) == 15:
                break
    return pistas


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
        self.mixes = {}
        self.solicitudes_dj = {}
        self.conexiones = {}

    def vigente(self, sid, sesion, mix=None):
        return (self.sesiones.get(sid, 0) == sesion
                and (mix is None or self.mixes.get(sid) is mix))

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
        self.mixes.pop(servidor_id, None)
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
            while self.vigente(servidor_id, sesion):
                mix = None
                if cola:
                    cancion = cola.popleft()
                else:
                    mix = self.mixes.get(servidor_id)
                    if not mix or not mix["pistas"]:
                        if mix and not mix["cargando"]:
                            self.mixes.pop(servidor_id, None)
                        break
                    cancion = mix["pistas"].popleft()

                try:

                    print(f"🎵 Preparando: {cancion['titulo']}")

                    # Reutilizamos el stream si ya viene; solo refrescamos si falta
                    informacion = cancion
                    if not informacion.get("audio"):
                        informacion = await asyncio.to_thread(
                            buscar_cancion,
                            cancion["enlace"]
                        )

                    if not self.vigente(servidor_id, sesion):
                        return
                    if mix is not None and self.mixes.get(servidor_id) is not mix:
                        continue
                    if mix is not None and cola:
                        mix["pistas"].appendleft(cancion)
                        continue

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
            if not self.vigente(servidor_id, sesion):
                return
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

        await self.solicitar(interaction, cancion, False)

    @app_commands.command(name="dj", description="Reproduce una canción y hasta 15 recomendaciones de YouTube")
    @app_commands.describe(cancion="Nombre o enlace de la canción de referencia")
    async def dj(self, interaction: discord.Interaction, cancion: str):
        await self.solicitar(interaction, cancion, True)

    async def solicitar(self, interaction, cancion, usar_dj):
        canal = await self.validar_voz(interaction)
        if canal is None:
            return
        sid = interaction.guild.id
        sesion = self.sesiones.setdefault(sid, 0)
        if usar_dj:
            solicitud = object()
            self.solicitudes_dj[sid] = solicitud
        await interaction.response.defer()

        async def avisar(texto):
            await interaction.followup.send(texto, allowed_mentions=discord.AllowedMentions.none())

        try:
            info = await asyncio.to_thread(buscar_cancion, cancion)
            if usar_dj and info["en_vivo"]:
                return await avisar("Elige una canción grabada para iniciar el DJ.")
            async with self.conexiones.setdefault(sid, asyncio.Lock()):
                if not self.vigente(sid, sesion) or (usar_dj and self.solicitudes_dj.get(sid) is not solicitud):
                    return await avisar("Solicitud cancelada. La sesión cambió.")
                voz = interaction.guild.voice_client
                if (getattr(interaction.user.voice, "channel", None) != canal
                        or (voz and voz.channel != canal)):
                    return await avisar("El canal de voz cambió. Vuelve a intentarlo.")
                voz = await self.conectar_voz(interaction, canal)
                if not self.vigente(sid, sesion) or (usar_dj and self.solicitudes_dj.get(sid) is not solicitud):
                    return await avisar("Solicitud cancelada.")
                cola = self.obtener_cola(sid)
                ocupado = voz.is_playing() or voz.is_paused() or bool(cola) or self.obtener_bloqueo(sid).locked()
                if ocupado:
                    info.pop("audio", None)
                if usar_dj:
                    mix = {"titulo": info["titulo"], "pistas": deque(), "cargando": True}
                    self.mixes[sid] = mix
                cola.append(info)
            if not ocupado:
                await self.reproducir_siguiente(sid, sesion)
            if not self.vigente(sid, sesion):
                return await avisar("Solicitud cancelada.")
            if not ocupado and not voz.is_playing() and not voz.is_paused():
                if usar_dj and self.mixes.get(sid) is mix:
                    self.mixes.pop(sid)
                return await avisar("No pude iniciar el audio. Comprueba FFmpeg y la conexión de voz.")
        except ValueError as error:
            return await avisar(str(error)[:300])
        except Exception:
            logging.exception("Error al preparar la solicitud")
            return await avisar("No pude preparar la canción. Prueba con otro enlace de YouTube.")

        titulo = discord.utils.escape_markdown(info["titulo"])
        duracion = formatear_duracion(info["duracion"], info["en_vivo"])
        estado = "📥 Canción agregada a la cola." if ocupado else "🎵 Reproducción iniciada."
        mensaje = f"{estado}\n**{titulo}** · ⏱️ {duracion}"
        if not usar_dj:
            return await avisar(mensaje)

        try:
            await avisar(mensaje + "\n🎧 Buscando el mix de YouTube…")
            pistas = await asyncio.wait_for(asyncio.to_thread(obtener_mix, info["id"]), timeout=45)
        except Exception:
            logging.exception("No se pudo cargar el mix de YouTube")
            pistas = []
        if not self.vigente(sid, sesion, mix):
            return
        if not pistas or not voz.is_connected():
            self.mixes.pop(sid)
            return await avisar("No pude cargar el mix. Puedes intentar /dj con otra canción.")
        mix["pistas"].extend(pistas)
        mix["cargando"] = False
        await avisar(f"🎧 Mix listo · {len(pistas)} recomendaciones. /play tiene prioridad. Usa /djoff para terminar el mix.")
        await self.reproducir_siguiente(sid, sesion)

    @app_commands.command(name="djoff", description="Quita las recomendaciones sin interrumpir la canción actual")
    async def djoff(self, interaction: discord.Interaction):
        if await self.validar_voz(interaction) is None:
            return
        self.solicitudes_dj.pop(interaction.guild.id, None)
        mix = self.mixes.pop(interaction.guild.id, None)
        await interaction.response.send_message(
            "🎧 DJ desactivado. Se conservan los pedidos manuales." if mix else "No hay un mix activo."
        )

    @app_commands.command(name="djinfo", description="Muestra la referencia y las recomendaciones pendientes")
    @app_commands.guild_only()
    async def djinfo(self, interaction: discord.Interaction):
        mix = self.mixes.get(interaction.guild.id)
        if not mix:
            return await interaction.response.send_message("No hay un mix activo.")
        estado = "Buscando recomendaciones…" if mix["cargando"] else f"Recomendaciones pendientes: {len(mix['pistas'])}"
        await interaction.response.send_message(
            f"🎧 **{discord.utils.escape_markdown(mix['titulo'])}** · {estado}",
            allowed_mentions=discord.AllowedMentions.none()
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

        cola = list(self.obtener_cola(interaction.guild.id))
        mix = self.mixes.get(interaction.guild.id)
        if mix:
            cola.extend(mix["pistas"])

        if not cola:

            await interaction.response.send_message(
                "📭 No hay canciones pendientes."
            )

            return

        canciones = cola[:10]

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

        self.mixes.pop(interaction.guild.id, None)
        self.solicitudes_dj.pop(interaction.guild.id, None)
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
            if voz.is_playing() or voz.is_paused() or servidor_id in self.mixes:
                await interaction.followup.send("Detén la música antes de probar el audio.")
                return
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
                after=lambda e, version=self.sesiones[servidor_id]: asyncio.run_coroutine_threadsafe(
                    self.reproducir_siguiente(servidor_id, version), self.bot.loop
                )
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
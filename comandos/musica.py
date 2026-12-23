"""Auralis: reproductor con panel Components V2.
Conserva FFmpegPCMAudio y no modifica la configuración de voz.
"""
import asyncio
import logging
import random
import re
import sys
from collections import deque
from pathlib import Path
from urllib.parse import urlparse

import discord
import yt_dlp
from discord import app_commands
from discord.ext import commands
from ._interfaz import PanelMusical

LOG = logging.getLogger('auralis.musica')
YDL = {'format': 'bestaudio/best', 'noplaylist': True, 'quiet': True, 'no_warnings': True, 'skip_download': True}
FFMPEG = {'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5', 'options': '-vn'}


def buscar_cancion(consulta):
    consulta = consulta.strip()
    if not consulta:
        raise ValueError('Escribe el nombre o enlace de una canción.')
    u = urlparse(consulta)
    if u.scheme in ('http', 'https'):
        if (u.hostname or '').lower() not in {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtu.be'}:
            raise ValueError('Por ahora solo se admiten enlaces de YouTube.')
    else:
        consulta = 'ytsearch1:' + consulta
    with yt_dlp.YoutubeDL(YDL) as ydl:
        info = ydl.extract_info(consulta, download=False)
        if not info:
            raise ValueError('No se encontró la canción.')
        if 'entries' in info:
            info = next((x for x in info['entries'] if x), None)
        if not info or not info.get('url'):
            raise ValueError('No se pudo obtener una fuente de audio.')
        return {
            'titulo': info.get('title', 'Canción'), 'id': info.get('id'),
            'enlace': info.get('webpage_url') or consulta,
            'audio': info['url'], 'duracion': info.get('duration'),
            'portada': info.get('thumbnail'), 'artista': info.get('artist') or info.get('uploader'),
            'en_vivo': info.get('is_live', False)
        }


def obtener_mix(video_id):
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id or ''):
        return []
    opts = {**YDL, 'noplaylist': False, 'extract_flat': 'in_playlist', 'playlistend': 25, 'ignoreerrors': True, 'socket_timeout': 10}
    url = f'https://www.youtube.com/watch?v={video_id}&list=RD{video_id}&start_radio=1'
    vistos = {video_id}
    resultado = []
    with yt_dlp.YoutubeDL(opts) as ydl:
        datos = ydl.extract_info(url, download=False) or {}
        for entrada in datos.get('entries') or []:
            if not entrada:
                continue
            clave = entrada.get('id')
            if not re.fullmatch(r'[A-Za-z0-9_-]{11}', clave or '') or clave in vistos:
                continue
            vistos.add(clave)
            resultado.append({'id': clave, 'titulo': entrada.get('title') or 'Canción', 'enlace': f'https://www.youtube.com/watch?v={clave}'})
            if len(resultado) >= 15:
                break
    return resultado


class Musica(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.colas = {}
        self.actuales = {}
        self.anteriores = {}
        self.sesiones = {}
        self.bloqueos = {}
        self.preparando = set()
        self.mixes = {}
        self.paneles = {}
        self.repetir = {}
        self.volumen = {}

    def cola(self, sid):
        return self.colas.setdefault(sid, deque())

    def bloqueo(self, sid):
        return self.bloqueos.setdefault(sid, asyncio.Lock())

    def voz(self, sid):
        guild = self.bot.get_guild(sid)
        return guild.voice_client if guild else None

    def pendientes(self, sid):
        lista = list(self.cola(sid))
        mix = self.mixes.get(sid)
        if mix:
            lista.extend(mix['pistas'])
        return lista

    def mezclar(self, sid):
        canciones = list(self.cola(sid))
        random.shuffle(canciones)
        self.cola(sid).clear()
        self.cola(sid).extend(canciones)

    def invalidar(self, sid):
        self.sesiones[sid] = self.sesiones.get(sid, 0) + 1
        self.mixes.pop(sid, None)

    async def actualizar_panel(self, sid, estado=None):
        panel = self.paneles.get(sid)
        if panel:
            await panel.refrescar(estado)

    async def mostrar_panel(self, interaction):
        sid = interaction.guild.id
        panel = self.paneles.get(sid)
        if panel and panel.mensaje:
            await panel.refrescar()
            return
        panel = PanelMusical(self, sid)
        self.paneles[sid] = panel
        await panel.enviar(interaction)

    async def validar(self, interaction):
        if interaction.guild is None:
            await interaction.response.send_message('Solo disponible en servidores.', ephemeral=True)
            return None
        usuario = interaction.user
        if not isinstance(usuario, discord.Member) or not usuario.voice or not usuario.voice.channel:
            await interaction.response.send_message('Entra primero a un canal de voz.', ephemeral=True)
            return None
        canal = usuario.voice.channel
        voz = interaction.guild.voice_client
        if voz and voz.is_connected() and voz.channel != canal:
            await interaction.response.send_message('Debes estar en el mismo canal que Auralis.', ephemeral=True)
            return None
        return canal

    async def conectar(self, interaction, canal):
        voz = interaction.guild.voice_client
        if voz is None:
            voz = await canal.connect()
        elif not voz.is_connected():
            await voz.disconnect(force=True)
            voz = await canal.connect()
        return voz

    async def detener(self, sid):
        self.invalidar(sid)
        self.cola(sid).clear()
        self.actuales.pop(sid, None)
        voz = self.voz(sid)
        if voz:
            voz.stop()
        await self.actualizar_panel(sid, 'Detenido')
        self.paneles.pop(sid, None)

    async def anterior(self, sid):
        anterior = self.anteriores.get(sid)
        if not anterior:
            return
        copia = dict(anterior)
        copia.pop('audio', None)
        self.cola(sid).appendleft(copia)
        voz = self.voz(sid)
        if voz and (voz.is_playing() or voz.is_paused()):
            voz.stop()
        elif voz:
            await self.reproducir_siguiente(sid, self.sesiones.get(sid, 0))

    async def reproducir_siguiente(self, sid, sesion):
        async with self.bloqueo(sid):
            if self.sesiones.get(sid, 0) != sesion:
                return
            voz = self.voz(sid)
            if not voz or not voz.is_connected() or voz.is_playing() or voz.is_paused():
                return
            self.preparando.add(sid)
            try:
                while self.sesiones.get(sid, 0) == sesion:
                    mix = None
                    if self.cola(sid):
                        cancion = self.cola(sid).popleft()
                    else:
                        mix = self.mixes.get(sid)
                        if not mix or not mix['pistas']:
                            if mix and not mix['cargando']:
                                self.mixes.pop(sid, None)
                            break
                        cancion = mix['pistas'].popleft()
                    try:
                        info = cancion if cancion.get('audio') else await asyncio.to_thread(buscar_cancion, cancion['enlace'])
                        if self.sesiones.get(sid, 0) != sesion or not voz.is_connected():
                            return
                        if mix and self.mixes.get(sid) is not mix:
                            continue
                        if mix and self.cola(sid):
                            mix['pistas'].appendleft(cancion)
                            continue
                        fuente = discord.FFmpegPCMAudio(info['audio'], before_options=FFMPEG['before_options'], options=FFMPEG['options'], stderr=sys.stderr)
                        audio = discord.PCMVolumeTransformer(fuente, volume=self.volumen.get(sid, 100) / 100)
                        anterior = self.actuales.get(sid)
                        if anterior:
                            self.anteriores[sid] = anterior

                        def al_terminar(error):
                            if error:
                                LOG.error('Error de audio: %s', error)

                            async def continuar():
                                if self.sesiones.get(sid, 0) != sesion:
                                    return
                                if self.repetir.get(sid, False):
                                    copia = dict(info)
                                    copia.pop('audio', None)
                                    self.cola(sid).appendleft(copia)
                                await self.reproducir_siguiente(sid, sesion)

                            futuro = asyncio.run_coroutine_threadsafe(continuar(), self.bot.loop)
                            def revisar(f):
                                try:
                                    f.result()
                                except Exception:
                                    LOG.exception('Error al avanzar cola')
                            futuro.add_done_callback(revisar)

                        voz.play(audio, after=al_terminar)
                        self.actuales[sid] = info
                        await self.actualizar_panel(sid, 'Reproduciendo')
                        return
                    except Exception:
                        LOG.exception('Error preparando canción')
                self.actuales.pop(sid, None)
                await self.actualizar_panel(sid, 'Finalizado')
                self.paneles.pop(sid, None)
            finally:
                self.preparando.discard(sid)

    async def solicitar(self, interaction, texto, dj=False):
        canal = await self.validar(interaction)
        if canal is None:
            return
        await interaction.response.defer()
        sid = interaction.guild.id
        sesion = self.sesiones.setdefault(sid, 0)
        try:
            info = await asyncio.to_thread(buscar_cancion, texto)
            if dj and info.get('en_vivo'):
                return await interaction.followup.send('Elige una canción grabada para iniciar DJ.', ephemeral=True)
            voz = await self.conectar(interaction, canal)
            ocupado = voz.is_playing() or voz.is_paused() or bool(self.cola(sid)) or sid in self.preparando or self.bloqueo(sid).locked()
            if ocupado:
                info.pop('audio', None)
            if dj:
                mix = {'titulo': info['titulo'], 'pistas': deque(), 'cargando': True}
                self.mixes[sid] = mix
            self.cola(sid).append(info)
            if not ocupado:
                await self.reproducir_siguiente(sid, sesion)
            if self.sesiones.get(sid, 0) != sesion:
                return
            if not ocupado and not (voz.is_playing() or voz.is_paused()):
                return await interaction.followup.send('No se pudo iniciar el audio. Revisa Git Bash.', ephemeral=True)
            await self.mostrar_panel(interaction)
            if dj:
                try:
                    pistas = await asyncio.wait_for(asyncio.to_thread(obtener_mix, info['id']), timeout=45)
                except Exception:
                    LOG.exception('No se pudo obtener el mix')
                    pistas = []
                if self.sesiones.get(sid, 0) != sesion or self.mixes.get(sid) is not mix:
                    return
                mix['pistas'].extend(pistas)
                mix['cargando'] = False
                await self.actualizar_panel(sid)
                if not pistas:
                    await interaction.followup.send('No se encontraron recomendaciones.', ephemeral=True)
        except ValueError as error:
            await interaction.followup.send(str(error)[:300], ephemeral=True)
        except Exception:
            LOG.exception('Error en solicitud musical')
            await interaction.followup.send('No se pudo preparar la canción. Revisa Git Bash.', ephemeral=True)

    @app_commands.command(name='play', description='Reproduce una canción por nombre o enlace')
    @app_commands.describe(cancion='Nombre o enlace de YouTube')
    async def play(self, interaction: discord.Interaction, cancion: str):
        await self.solicitar(interaction, cancion)

    @app_commands.command(name='dj', description='Reproduce música con recomendaciones')
    @app_commands.describe(cancion='Nombre o enlace de referencia')
    async def dj(self, interaction: discord.Interaction, cancion: str):
        await self.solicitar(interaction, cancion, True)

    @app_commands.command(name='pause', description='Pausa la reproducción')
    async def pause(self, interaction: discord.Interaction):
        if await self.validar(interaction) is None:
            return
        voz = self.voz(interaction.guild.id)
        if voz and voz.is_playing():
            voz.pause()
            await interaction.response.defer()
            await self.actualizar_panel(interaction.guild.id, 'Pausado')
        else:
            await interaction.response.send_message('No hay música reproduciéndose.', ephemeral=True)

    @app_commands.command(name='resume', description='Reanuda la reproducción')
    async def resume(self, interaction: discord.Interaction):
        if await self.validar(interaction) is None:
            return
        voz = self.voz(interaction.guild.id)
        if voz and voz.is_paused():
            voz.resume()
            await interaction.response.defer()
            await self.actualizar_panel(interaction.guild.id, 'Reproduciendo')
        else:
            await interaction.response.send_message('No hay música pausada.', ephemeral=True)

    @app_commands.command(name='skip', description='Salta a la siguiente canción')
    async def skip(self, interaction: discord.Interaction):
        if await self.validar(interaction) is None:
            return
        voz = self.voz(interaction.guild.id)
        if voz and (voz.is_playing() or voz.is_paused()):
            await interaction.response.defer()
            voz.stop()
        else:
            await interaction.response.send_message('No hay canción activa.', ephemeral=True)

    @app_commands.command(name='stop', description='Detiene la música y limpia la cola')
    async def stop(self, interaction: discord.Interaction):
        if await self.validar(interaction) is None:
            return
        await interaction.response.defer()
        await self.detener(interaction.guild.id)

    @app_commands.command(name='leave', description='Desconecta Auralis')
    async def leave(self, interaction: discord.Interaction):
        if await self.validar(interaction) is None:
            return
        await interaction.response.defer()
        sid = interaction.guild.id
        await self.detener(sid)
        voz = self.voz(sid)
        if voz:
            await voz.disconnect()

    @app_commands.command(name='queue', description='Muestra la cola musical')
    async def queue(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message('Solo disponible en servidores.', ephemeral=True)
        pistas = self.pendientes(interaction.guild.id)[:10]
        texto = '\n'.join(f'{i}. {discord.utils.escape_markdown(p.get("titulo", "Canción"))}' for i, p in enumerate(pistas, 1)) or 'La cola está vacía.'
        await interaction.response.send_message(texto[:1900], ephemeral=True)

    @app_commands.command(name='clear', description='Vacía las canciones pendientes')
    async def clear(self, interaction: discord.Interaction):
        if await self.validar(interaction) is None:
            return
        sid = interaction.guild.id
        self.cola(sid).clear()
        self.mixes.pop(sid, None)
        await interaction.response.defer()
        await self.actualizar_panel(sid)

    @app_commands.command(name='djoff', description='Desactiva recomendaciones sin parar la canción')
    async def djoff(self, interaction: discord.Interaction):
        if await self.validar(interaction) is None:
            return
        sid = interaction.guild.id
        self.mixes.pop(sid, None)
        await interaction.response.defer()
        await self.actualizar_panel(sid)

    @app_commands.command(name='djinfo', description='Información del modo DJ')
    @app_commands.guild_only()
    async def djinfo(self, interaction: discord.Interaction):
        mix = self.mixes.get(interaction.guild.id)
        texto = (f'{mix["titulo"]}: {len(mix["pistas"])} recomendaciones pendientes' if mix else 'No hay mix activo.')
        await interaction.response.send_message(discord.utils.escape_mentions(texto), ephemeral=True)

    @app_commands.command(name='nowplaying', description='Muestra la canción actual')
    async def nowplaying(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message('Solo disponible en servidores.', ephemeral=True)
        if not self.actuales.get(interaction.guild.id):
            return await interaction.response.send_message('No hay canción activa.', ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        # El panel principal se mantiene en el mensaje musical existente
        await self.actualizar_panel(interaction.guild.id)
        await interaction.followup.send('Panel musical actualizado.', ephemeral=True)

    @app_commands.command(name='testaudio', description='Comprueba la transmisión de audio')
    async def testaudio(self, interaction: discord.Interaction):
        canal = await self.validar(interaction)
        if canal is None:
            return
        await interaction.response.defer(ephemeral=True)
        archivo = Path(__file__).resolve().parent.parent / 'prueba.opus'
        if not archivo.is_file():
            return await interaction.followup.send('No encontré prueba.opus.', ephemeral=True)
        voz = await self.conectar(interaction, canal)
        if voz.is_playing() or voz.is_paused():
            return await interaction.followup.send('Detén la música antes de probar el audio.', ephemeral=True)
        self.invalidar(interaction.guild.id)
        voz.play(discord.FFmpegPCMAudio(str(archivo)), after=lambda e: LOG.error('Error en testaudio: %s', e) if e else None)
        await interaction.followup.send('Reproduciendo prueba de audio.', ephemeral=True)


async def setup(bot):
    await bot.add_cog(Musica(bot))

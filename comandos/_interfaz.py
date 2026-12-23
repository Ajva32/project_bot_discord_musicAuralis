import discord
from ._tarjeta import tarjeta

class PanelMusical(discord.ui.View):
    """Tarjeta visual en imagen con controles nativos realmente interactivos."""
    def __init__(self, musica, sid):
        super().__init__(timeout=3600)
        self.musica = musica
        self.sid = sid
        self.mensaje = None
        self.reconstruir()

    def estado(self):
        voz = self.musica.voz(self.sid)
        return 'Pausado' if voz and voz.is_paused() else ('Reproduciendo' if voz and voz.is_playing() else 'En espera')

    def crear_imagen(self, estado=None):
        return tarjeta(self.musica.actuales.get(self.sid), estado or self.estado(), len(self.musica.pendientes(self.sid)), self.musica.repetir.get(self.sid, False), self.musica.volumen.get(self.sid, 100))

    def reconstruir(self, estado=None):
        self.clear_items()
        estado = estado or self.estado()
        for icono, accion, estilo, fila in [
            ('⏮', 'anterior', discord.ButtonStyle.secondary, 0),
            ('⏸' if estado != 'Pausado' else '▶', 'pausa', discord.ButtonStyle.primary, 0),
            ('⏭', 'siguiente', discord.ButtonStyle.secondary, 0),
            ('⏹', 'detener', discord.ButtonStyle.danger, 0),
            ('☷', 'cola', discord.ButtonStyle.secondary, 0),
            ('↻', 'repetir', discord.ButtonStyle.secondary, 1),
            ('⤨', 'aleatorio', discord.ButtonStyle.secondary, 1),
            ('◖', 'volumen', discord.ButtonStyle.secondary, 1),
        ]:
            b = discord.ui.Button(label=icono, style=estilo, row=fila, custom_id=f'auralis:{self.sid}:{accion}')
            b.callback = self.callback_para(accion)
            self.add_item(b)

    async def enviar(self, interaction):
        imagen = discord.File(self.crear_imagen(), filename='auralis.png')
        embed = discord.Embed(color=0x512B81)
        embed.set_image(url='attachment://auralis.png')
        self.mensaje = await interaction.followup.send(embed=embed, file=imagen, view=self, wait=True)

    async def refrescar(self, estado=None):
        self.reconstruir(estado)
        if self.mensaje:
            try:
                imagen = discord.File(self.crear_imagen(estado), filename='auralis.png')
                embed = discord.Embed(color=0x512B81)
                embed.set_image(url='attachment://auralis.png')
                await self.mensaje.edit(embed=embed, attachments=[imagen], view=self)
            except discord.HTTPException:
                pass

    def callback_para(self, accion):
        async def ejecutar(interaction: discord.Interaction):
            if not interaction.guild or interaction.guild.id != self.sid:
                return await interaction.response.send_message('Servidor incorrecto.', ephemeral=True)
            voz = self.musica.voz(self.sid)
            usuario = interaction.user
            if not voz or not isinstance(usuario, discord.Member) or not usuario.voice or usuario.voice.channel != voz.channel:
                return await interaction.response.send_message('Entra al canal de voz de Auralis.', ephemeral=True)
            await interaction.response.defer()
            if accion == 'pausa':
                if voz.is_playing(): voz.pause()
                elif voz.is_paused(): voz.resume()
            elif accion == 'siguiente':
                if voz.is_playing() or voz.is_paused(): voz.stop()
            elif accion == 'anterior':
                await self.musica.anterior(self.sid)
            elif accion == 'detener':
                await self.musica.detener(self.sid)
            elif accion == 'repetir':
                self.musica.repetir[self.sid] = not self.musica.repetir.get(self.sid, False)
            elif accion == 'aleatorio':
                self.musica.mezclar(self.sid)
            elif accion == 'volumen':
                anterior = self.musica.volumen.get(self.sid, 100)
                nuevo = {100: 25, 25: 50, 50: 75, 75: 100}.get(anterior, 100)
                self.musica.volumen[self.sid] = nuevo
                if isinstance(voz.source, discord.PCMVolumeTransformer):
                    voz.source.volume = nuevo / 100
                await interaction.followup.send(f'Volumen: {nuevo}%', ephemeral=True)
            elif accion == 'cola':
                pistas = self.musica.pendientes(self.sid)[:10]
                texto = '\n'.join(f'{i}. {discord.utils.escape_markdown(str(p.get("titulo", "Canción")))}' for i, p in enumerate(pistas, 1)) or 'La cola está vacía.'
                await interaction.followup.send(texto[:1900], ephemeral=True)
            await self.musica.actualizar_panel(self.sid)
        return ejecutar

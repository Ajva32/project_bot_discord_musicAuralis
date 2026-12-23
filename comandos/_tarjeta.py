"""Compone datos de la canción sobre un fondo artístico prediseñado."""
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

FONDO = Path(__file__).resolve().parent.parent / 'auralis_fondo.png'
if not FONDO.is_file():
    FONDO = Path(__file__).resolve().parent / 'auralis_fondo.png'
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
# En Windows, Pillow puede usar Arial si no existe DejaVu.

def fuente(tam, negrita=False):
    rutas = ([BOLD, 'C:/Windows/Fonts/arialbd.ttf'] if negrita else [FONT, 'C:/Windows/Fonts/arial.ttf'])
    for ruta in rutas:
        try:
            return ImageFont.truetype(ruta, tam)
        except OSError:
            pass
    return ImageFont.load_default()

def recortar(texto, maximo=38):
    texto = str(texto or '')
    return texto if len(texto) <= maximo else texto[:maximo - 1] + '…'

def tarjeta(cancion, estado, pendientes, repetir=False, volumen=100):
    cancion = cancion or {}
    imagen = Image.open(FONDO).convert('RGB').resize((1100, 620))
    d = ImageDraw.Draw(imagen)
    d.rounded_rectangle((46, 40, 1054, 580), radius=45, fill=(22, 15, 47, 190))
    # Composición: el fondo visual fue generado previamente, solo se superponen datos.
    d.text((100, 80), 'A U R A L I S', font=fuente(37, True), fill='#FFFFFF')
    d.text((102, 136), 'MUSIC PLAYER  /  ' + estado.upper(), font=fuente(19), fill='#AFC5FF')
    d.text((100, 235), recortar(cancion.get('titulo', 'Sin canción'), 33), font=fuente(36, True), fill='#FFFFFF')
    d.text((102, 291), recortar(cancion.get('artista') or 'Auralis', 43), font=fuente(23), fill='#D1D7FF')
    duracion = cancion.get('duracion')
    if duracion is not None:
        try:
            minutos, segundos = divmod(max(0, int(duracion)), 60)
            tiempo = f'{minutos}:{segundos:02d}'
        except (ValueError, TypeError):
            tiempo = '--:--'
    else:
        tiempo = '--:--'
    d.text((102, 445), f'DURACIÓN   {tiempo}     EN COLA   {pendientes}', font=fuente(20, True), fill='#FFFFFF')
    d.text((102, 488), f'REPETIR   {"ON" if repetir else "OFF"}      VOLUMEN   {volumen}%', font=fuente(19), fill='#BFD2FF')
    output = BytesIO()
    imagen.save(output, format='PNG', optimize=True)
    output.seek(0)
    return output

import discord #imporra la bibliuteca de discord
import os #permite acceder a variables de entorno
from dotenv import load_dotenv 

load_dotenv("secret.env") # carga las variables de entorno desde el archivo .env

TOKEN = os.getenv("DISCORD_TOKEN") #obtiene el token

intents = discord.Intents.default() #configura eventos basicos que recibira el bot

client = discord.Client(intents=intents) #crea el cliente que se conectara a discord

@client.event
async def on_ready(): #se ejecuta cuando el bot se conecta a Discord
    print(f"Auralis conectado como {client.user}")

if not TOKEN:
    raise RuntimeError("Falta DISCORD_TOKEN en el archivo .env")

client.run(TOKEN) #inica la conexion utilizando el token de discord
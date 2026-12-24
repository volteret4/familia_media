# Arranca con cada perfil: si se acaba de entrar en Adultos por una orden de voz, la completa.
import xbmc
from comun import ejecutar_adultos, perfil, sacar_pendiente

if perfil() == "Adultos":
    orden, ruta = sacar_pendiente()
    if orden:
        xbmc.Monitor().waitForAbort(3)
        ejecutar_adultos(orden, ruta)

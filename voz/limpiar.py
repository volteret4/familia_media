"""limpiar.py: corre DENTRO del contenedor de Home Assistant (lo lanza instalar_voz.sh).

Recibe por la entrada un JSON {url, token, ids}. Borra del registro los scripts de esos ids que HA da
por huérfanos (no disponibles y «restored»). Escribe los que siguen pendientes, uno por línea.
"""
import asyncio
import json
import sys

import aiohttp


async def main():
    d = json.load(sys.stdin)
    async with aiohttp.ClientSession() as s, s.ws_connect(d["url"].replace("http", "ws", 1) + "/api/websocket") as ws:
        await ws.receive_json()
        await ws.send_json({"type": "auth", "access_token": d["token"]})
        if (await ws.receive_json())["type"] != "auth_ok":
            sys.exit("HA no acepta el token")
        n = 0

        async def pide(**m):
            nonlocal n
            n += 1
            await ws.send_json({"id": n, **m})
            return await ws.receive_json()

        estados = {e["entity_id"]: e for e in (await pide(type="get_states"))["result"]}
        registro = {e["unique_id"]: e["entity_id"] for e in (await pide(type="config/entity_registry/list"))["result"] if e["platform"] == "script"}
        for i in d["ids"]:
            entidad = registro.get(i)
            if not entidad:
                continue
            e = estados.get(entidad, {})
            if e.get("state") != "unavailable" or not e.get("attributes", {}).get("restored"):
                print(i)
                continue
            r = await pide(type="config/entity_registry/remove", entity_id=entidad)
            print(f"Eliminada {entidad}" if r["success"] else r, file=sys.stderr)
            if not r["success"]:
                print(i)


asyncio.run(main())

# subir_panel.py: corre DENTRO del contenedor de HA (lo copia instalar_panel.sh). Crea el panel «Tele»
# (url familia-tele) si no existe y le guarda la configuración. Entrada (stdin): {"url","token","config"}.
import asyncio, json, sys
import aiohttp

async def main(p):
    async with aiohttp.ClientSession() as s, s.ws_connect(p["url"].replace("http", "ws", 1) + "/api/websocket") as ws:
        await ws.receive_json()
        await ws.send_json({"type": "auth", "access_token": p["token"]})
        if (await ws.receive_json())["type"] != "auth_ok":
            sys.exit("Token rechazado")
        n = 0
        async def pide(**m):
            nonlocal n
            n += 1
            await ws.send_json({"id": n, **m})
            while True:
                r = await ws.receive_json()
                if r.get("id") == n:
                    return r
        r = await pide(type="lovelace/dashboards/list")
        if not any(d["url_path"] == "familia-tele" for d in r["result"]):
            r = await pide(type="lovelace/dashboards/create", url_path="familia-tele", title="Tele",
                           icon="mdi:television", show_in_sidebar=True, require_admin=False, mode="storage")
            if not r["success"]:
                sys.exit(f"No se pudo crear el panel: {r}")
        r = await pide(type="lovelace/config/save", url_path="familia-tele", config=p["config"])
        if not r["success"]:
            sys.exit(f"No se pudo guardar el panel: {r}")
        print("Panel «Tele» guardado: /familia-tele")

asyncio.run(main(json.load(sys.stdin)))

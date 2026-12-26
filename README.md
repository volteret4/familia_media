# familia_media

Kodi en `doctrina` (Beelink N150, Arch) para la tele TCL. doctrina sigue con sus contenedores; Kodi arranca solo, sin contraseña.

| Perfil | Entra | Ve |
|---|---|---|
| Familia | Solo, al arrancar | `/mnt/NFS/Enanos/{pelis,series}`, Navidrome y Navidrome (mix). Ajustes, archivos y addons piden el PIN |
| Adultos | Favoritos → «Adultos (PIN)» | Lo anterior más `/mnt/NFS/{pelis,series,documentales}` |

Para volver: Favoritos → «Volver a Familia», o reiniciar. Navidrome va siempre por Tailscale a pepecono. El PIN evita accidentes; no es seguridad fuerte (quien tenga la contraseña de la web de Kodi o acceso al disco se lo salta).

## Tema

El mismo que pollo_media, Arctic Zephyr Mod: `deploy.sh` lo baja del repositorio oficial de Kodi con sus dependencias (`instalar/repo.py`). Cada perfil tiene su menú de inicio, con una entrada por cosa y un solo widget en cada una, para que no se pierdan:

| Perfil | Menú (widget) |
|---|---|
| Adultos | Pelis (últimas), Series (últimas), Documentales, Enanos (sus series; dentro, Pelis y Series), Buscar, Música (lo último de Navidrome), Pedir (lo mejor del año), Familia, Ajustes |
| Familia | Pelis y Series (las de Enanos), Buscar, Música, Pedir (para los enanos), Adultos (pide el PIN) |

El menú se rehace en cada despliegue: los cambios hechos desde el tema se pierden. TMDb Helper y Embuary van sin claves (ni OMDb ni Trakt): no comparten cuenta con la Pi, y por eso no salen las notas de Rotten Tomatoes.

Subtítulos en castellano: Subdivx (el de siempre, como en la Pi) y Subtis, sin cuenta. Durante la peli, en el menú de subtítulos → «Descargar»; Kodi no pausa mientras busca.

Letras: CU LRC Lyrics (`script.cu.lrclyrics`), que el tema ya trae preparado. Al poner música y abrir la pantalla de reproducción, la letra sale sobre la portada (sincronizada si la encuentra en lrclib o Musixmatch). La busca por internet; no hace falta que los ficheros la lleven.

`script.module.imdbratings` queda siempre activado: el scraper de pelis lo necesita y, si está desactivado, cada búsqueda de títulos se corta a medias (pasó: Adultos se quedó sin series).

## Pedir pelis y series

Favorito «Pedir pelis y series» en los dos perfiles (`plugin.video.peticiones`, en el repo **cine**: `../cine/kodi/`, clonado al lado de este), con el catálogo de TMDB. En Adultos hay un panel para Pelis, otro para Series, otro para Documentales y «Para los enanos», que junta los tres. Cada panel tiene Buscar, Mejor valoradas del año, Grandes clásicos, Populares (más En cines y Próximamente en pelis, y En emisión en series) y lo que se ha pedido desde él. Marca lo que ya está en Kodi («En Kodi»: la peli se pone y la serie se abre) y lo ya pedido. Al pedir llega un Telegram con el tipo, el título, el perfil, «Para Enanos» si toca y los enlaces de TMDB e IMDb, por el mismo bot del orquestador de Tdarr (solo envía; no escucha).

Las pelis y documentales llegan con el botón «🔎 Buscar en HD-Olimpo». Lo atiende el orquestador de Tdarr en pepecono (`~/Scripts/utilities/tdarr`, que lee el mismo bot): enseña las versiones que hay en el tracker (las 10 con más semillas) y la elegida va a la carpeta vigilada de qbittorrent_pelis (`/mnt/NFS/Pelis/watch_folder`). A partir de ahí sigue el camino de siempre: Enanos o Adultos, Tdarr y copia a doctrina. La API key del tracker solo está en pepecono (`state/hdo.encrypted.env`, con sops).

Familia solo ve el panel de los enanos: pelis con el género Familia y calificación US hasta PG, sin terror, thriller, crimen ni bélicas, y series con el género Infantil (con solo Animación se colaba Evangelion; con Familia en series, telenovelas). Las peticiones quedan en `addon_data/plugin.video.peticiones/pedidas.json` del perfil maestro.

Necesita `TMDB_API_KEY`, `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` en `.env`; sin ellas el deploy avisa y el addon no funciona. La Pi (pollo_media) instala el mismo addon desde este repo, con sus propias claves, y lo enseña como widget en Pelis, Series y Enanos.

## Trakt (qué se ha visto)

`script.trakt` va en los dos perfiles, sin pedir nota al acabar. La cuenta es la de doctrina (no la de pepecono). Para saber qué se ha visto allí y qué se puede borrar: pestaña Conversión → Comparar de la web de películas (repo cine).

- **Kodi**: la primera vez que arranca cada perfil, el addon enseña un código en la tele. Se mete en https://trakt.tv/activate con la sesión de la cuenta de doctrina abierta. Si se pasa el tiempo, se vuelve a pedir en Addons → Trakt → Ajustes.
- **Web de películas**: en la pestaña Cola, «Conectar Trakt 🏠 doctrina». Se mete su código igual, con la misma cuenta. No hace falta contraseña en ningún `.env`.

## Desplegar

1. Rellena `PIN_ADULTOS` y `KODI_PASS` en `.env` (las de Navidrome salen de `pollo_media/.env`).
2. En una terminal normal, porque pide la contraseña de sudo de doctrina:

```bash
~/gits/pollo/familia_media/deploy.sh
```

3. En Home Assistant y en Kore, pon el usuario y la contraseña nuevos de la web de Kodi.

Se puede repetir. Antes de tocar nada guarda `~/kodi-antes-FECHA.tar.gz` en doctrina y, si algo falla, vuelve a arrancar SDDM.

## Volver atrás

En doctrina, cambiando FECHA:

```bash
sudo systemctl stop sddm && mv ~/.kodi ~/.kodi.malo && tar -xzf ~/kodi-antes-FECHA.tar.gz -C ~ && sudo systemctl start sddm
```

La línea `Relogin=true` de `/etc/sddm.conf.d/autologin.conf` es lo único que cambia fuera de `~/.kodi`.

## Pendiente

- Mando de la TCL por HDMI-CEC (adaptador USB-CEC; Kodi necesitará acceso a su puerto serie, grupo `uucp`).
- NFC: `sobrinos` ya guarda rutas. Asociar las tarjetas contra el Kodi de doctrina (`100.78.177.97:8080`), con el perfil que tenga ese contenido.

## Matter (voz con el Nest Hub)

Copia `matter/` a `~/contenedores/matter` en doctrina, rellena su `.env` y arranca:

```bash
cd ~/contenedores/matter && chmod 600 .env && docker compose up -d
```

En `http://192.168.1.37:8482` (usuario `familia`) crea un puente que incluya solo el patrón `script.google_*` y escanea su QR desde la app Google Home, en la wifi de esa casa y con la cuenta dueña del Nest Hub.

## Cámara del garaje (Reolink)

RLC-510WA en `192.168.1.11`, con la integración Reolink de HA (`camera.garaje_*`). RTSP y el audio están activados en la cámara.

- «Ok Google, enciende cámara» (`script.google_camara`): recuadro con la cámara arriba a la derecha de Kodi, encima de lo que se vea, durante 30 s. OK: pantalla completa con sonido; Atrás o Stop: vuelve a lo que se veía por donde iba. Lo hace `kodi/script.familia.voz/camara.py` (ffmpeg saca fotogramas del flujo pequeño).
- Sale solo si la cámara ve a una persona y Kodi está encendido, como mucho una vez por minuto (`camara/familia_camara.yaml`).
- «Ok Google, enciende garaje» (`script.google_garaje`): la cámara en el Nest Hub, por Cast.
- `camara/instalar_camara.sh` (en doctrina, como `familia`): escribe para Kodi las direcciones de la cámara con las credenciales que ya tiene HA y carga la automatización. Repetirlo si cambia la contraseña de la cámara.

## Voz

«Ok Google, enciende…» + cine, series, favorito (guarda lo que se ve), cenando (sigue lo guardado), dibujos, sorpresa, música, cartelera o un título de Enanos. Cine, series y cenando necesitan Adultos y piden el PIN si está Familia; el perfil no vuelve solo. Aparte de cenando, por voz nunca se reproduce nada de fuera de Enanos.

- `kodi/script.familia.voz`: addon que ejecuta las órdenes (lo instala `deploy.sh`). Si llegan varias a la vez («enciende todo») no hace ninguna.
- `voz/generar.py`: genera los scripts de HA. Los nombres que se dicen se cambian en `voz/nombres.json`.
- `voz/instalar_voz.sh`: en doctrina, como `familia`. Los carga en HA y deja un repaso cada hora: añade los títulos nuevos y borra de HA los que ya no están (solo títulos, y solo con el disco conectado). Antes hay que borrar en HA el script de prueba «Up».

## Disco de /mnt/NFS

El Toshiba USB (NTFS) se desconecta a veces un segundo y vuelve con otro nombre (`sdb` → `sdc`): `/mnt/NFS` se queda muerto (error de E/S), Kodi deja de reproducir y antes había que reiniciar. `sudo disco/disco.sh` (en doctrina) instala una regla udev y `familia-disco-nfs`: cuando el disco vuelve, para los contenedores que lo usan (si no, el kernel reutiliza el montaje muerto y no se puede montar), desmonta lo muerto, lo monta otra vez en `/mnt/NFS` a través de `mnt-NFS.mount` y vuelve a arrancar esos contenedores. Plex, Jellyfin y Airsonic están parados y sin arranque automático desde el 17-12-2026. También impide que se monte solo en `/run/media`. `sudo disco/disco.sh ahora` lo remonta ya. Registro: `journalctl -t familia-disco-nfs`.

La causa de fondo es física: el disco va a 480 Mb/s (USB 2, 500 mA), y a esa potencia un disco de 2,5" se puede quedar corto al arrancar a girar. Hay que enchufarlo en un puerto USB 3 (azul) y, si sigue pasando, cambiar el cable o ponerle un hub con alimentación.

## Mando G10S

`mando/mando.sh` (en doctrina, con sudo): regla udev para que ningún mando USB apague ni suspenda el equipo, y teclas de Kodi (botón rojo = parar). `mando.sh probar` enseña qué manda cada tecla.

## Tele a Kodi (botón rojo)

La TCL es Google TV: HA la maneja con la integración Android TV Remote, sin adaptador CEC. `script.google_tele` («Kodi»; no «Tele», porque Google ya tiene la TCL como tele propia y se quedaría la orden) la enciende si está apagada y la pone en la entrada HDMI de doctrina. Lo lanzan el botón rojo del mando (el servicio `familia-voz-mando`; Kodi sigue recibiendo el Stop), la voz del mando («Kodi» o «tele») y el Nest Hub («Ok Google, enciende Kodi»: el puente Matter lo incluye solo, por el patrón `script.google_*`).

1. Delante de la tele, en HA: Ajustes → Dispositivos y servicios → Añadir integración → Android TV Remote → IP de la tele → el código que sale en pantalla. Mejor fijar la IP de la tele en el router.
2. En doctrina, como `familia`, con el número de la entrada HDMI de doctrina:

```bash
~/familia_media/tele/instalar_tele.sh 1
```

3. `sudo systemctl restart familia-voz-mando` para que el botón rojo lo use.

«Ok Google, enciende Orange» (`script.google_orange`) pone la tele en HDMI 1, el deco de Orange TV. Los dos scripts llaman a `script.tele_entrada` (campo `hdmi`), que hace las pulsaciones. Entradas de la TCL: HDMI 1 = Orange, HDMI 3 = doctrina (Kodi).

La TCL no dice en qué HDMI está (la app es `com.tcl.tv` en todas). `tele_entrada` apunta la que pone en `input_text.tele_entrada` y, si se le pide la misma y la tele sigue en `com.tcl.tv`, no toca nada. «Tele: olvidar la entrada apuntada» la vacía en cuanto se apaga la tele, se pierde la conexión o se abre otra app o el menú de entradas (cambiar con el mando físico pasa por ese menú). La automatización usa `remote.living_room_beyondtv` a mano: si se vuelve a emparejar la tele con otro nombre, cambiarlo en `tele/familia_tele_auto.yaml`.

Si la tele no cambia de entrada con `TV_INPUT_HDMI_N` (algunos modelos lo ignoran), la alternativa es la integración ADB con la depuración de red de la tele. El botón rojo se cambia con `MANDO_TELE` en `mando/mando.conf`.

## Panel «Tele» de HA

`panel/instalar_panel.sh` (en doctrina, como `familia`; se puede repetir) crea en HA el panel **Tele** (`/familia-tele`, en la barra lateral) con botones Kodi, Orange, Cine (Adultos, pide el PIN si está Familia) y Cámara garaje (el recuadro en Kodi), los selectores **Enanos** y **Cine (Adultos)** y la cámara en vivo.

- El selector es `input_select.enanos`. «Panel: opciones de Enanos» lo rellena con los `script.google_*` de títulos al arrancar, al recargar y cada 15 min. Si `voz/generar.py` gana una orden fija, hay que añadirla a `fijos` en `panel/familia_panel_auto.yaml`.
- `input_select.adultos`: las pelis de `/mnt/NFS/pelis`, con un `script.adultos_*` por peli que hace `voz/generar.py` (los carga y repasa `instalar_voz.sh`). No empiezan por `google_`: ni el Nest ni la voz del mando los ven. El addon (orden `adulto`) solo acepta rutas de `/mnt/NFS/pelis/` que existan; si está Familia, pide el PIN y la pone al entrar en Adultos. Las copias repetidas de una peli (mismo título y año) salen una vez.
- Al elegir un título, «Panel: poner lo elegido» lanza su script (Kodi y la tele a Kodi) y el selector vuelve a «—». (Los ids de las automatizaciones siguen siendo `panel_opciones_de_enanos` y `panel_poner_lo_elegido_en_enanos`.)
- Para cambiar solo el addon sin reiniciar Kodi basta con copiar los `.py` a `~/.kodi/addons/script.familia.voz/` en doctrina: se leen en cada orden (`servicio.py`, al cambiar de perfil).
- El panel se guarda por WebSocket (`panel/subir_panel.py`): si se cambia a mano en HA, el instalador lo pisa con `panel/panel.json`.

## Botón de voz sin Google

`sudo mando/mando.sh voz` (en doctrina) instala `familia-whisper` (reconocedor local, `127.0.0.1:10300`) y el servicio `familia-voz-mando`. Botón → micrófono del mando → Whisper → `script.google_*` de HA: los mismos nombres que con el Nest Hub, leídos de HA en cada orden, sin «Ok Google, enciende». Usa el `HASS_TOKEN` de `~/contenedores/matter/.env`. No guarda el sonido. Ante la duda no pone nada. `sudo mando/mando.sh sin-voz` lo quita; ajustes en `mando/mando.conf.example`.

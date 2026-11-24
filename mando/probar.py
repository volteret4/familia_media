"""Enseña las teclas de los aparatos USB (root). Solo mira: las teclas siguen llegando a Kodi. Ctrl+C para salir."""
import glob, os, select, struct
EV = struct.Struct("llHHi")
NOMBRES = {1: "ESC", 14: "BORRAR", 28: "ENTER", 96: "ENTER num.", 103: "ARRIBA", 105: "IZQUIERDA", 106: "DERECHA",
           108: "ABAJO", 102: "INICIO", 104: "RE PÁG", 109: "AV PÁG", 113: "SILENCIO", 114: "VOL-", 115: "VOL+",
           116: "APAGAR", 127: "MENÚ CTX", 139: "MENÚ", 142: "DORMIR", 158: "ATRÁS", 164: "PLAY/PAUSA",
           172: "CASA", 217: "BUSCAR", 272: "CLIC", 273: "CLIC DCHO", 353: "OK (select)", 582: "VOZ"}
fds = {}
for d in sorted(glob.glob("/sys/class/input/event*")):
    if "/usb" not in os.path.realpath(d):
        continue
    nombre = open(d + "/device/name").read().strip()
    ids = ":".join(open(d + "/device/id/" + x).read().strip() for x in ("vendor", "product"))
    print(f"{os.path.basename(d)}  {ids}  {nombre}")
    fds[os.open("/dev/input/" + os.path.basename(d), os.O_RDONLY | os.O_NONBLOCK)] = os.path.basename(d)
if not fds:
    raise SystemExit("No veo ningún mando USB. ¿Está enchufado el receptor?")
print("Tarjetas de sonido:\n" + open("/proc/asound/cards").read().rstrip())
print("Micrófonos:", [l.strip() for l in open("/proc/asound/pcm") if "capture" in l] or "ninguno")
print("Pulsa las teclas una a una (Ctrl+C para salir)…", flush=True)
scan = {}
try:
    while fds:
        for fd in select.select(list(fds), [], [])[0]:
            try:
                datos = os.read(fd, EV.size * 64)
            except OSError:
                print(f"{fds.pop(fd)}: desconectado")
                continue
            for _, _, tipo, code, valor in EV.iter_unpack(datos):
                if (tipo, code) == (4, 4):
                    scan[fd] = valor & 0xFFFFFFFF
                elif tipo == 1 and valor == 1:
                    raton = 272 <= code <= 279
                    aviso = "" if code <= 247 or raton else "   <- Kodi no la ve, hay que traducirla"
                    print(f"{fds[fd]}  tecla {code} {NOMBRES.get(code, '')}  scan {scan.get(fd, 0):x}{aviso}", flush=True)
except KeyboardInterrupt:
    print()

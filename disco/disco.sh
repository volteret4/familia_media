#!/usr/bin/env bash
# disco.sh: corre EN doctrina con sudo. Hace que /mnt/NFS se remonte solo si el disco USB se
# desconecta y vuelve (antes había que reiniciar). Se puede repetir.
#   sudo disco.sh          instala
#   sudo disco.sh ahora    además lo remonta ya, si está muerto
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecútalo con sudo"; exit 1; }
DIR="$(cd "$(dirname "$0")" && pwd)"
install -m755 "$DIR/familia-disco-nfs" /usr/local/bin/
install -m644 "$DIR/familia-disco-nfs.service" /etc/systemd/system/
install -m644 "$DIR/98-disco-nfs.rules" /etc/udev/rules.d/
systemctl daemon-reload
udevadm control --reload
[[ "${1:-}" == ahora ]] && /usr/local/bin/familia-disco-nfs
echo "Listo. Registro: journalctl -t familia-disco-nfs"

#!/bin/sh
# Ouvre l'inventaire du dossier voisin, sans terminal. Rien à installer.
# Le programme part en arrière-plan ; il montre lui-même ses erreurs dans une boîte de dialogue.
BASE=$(cd "$(dirname "$0")/../../.." && pwd)
ICI=
for D in "$BASE/../@LOGICIEL@" "$BASE" "$BASE/.." "$BASE"/../*; do
    [ -f "$D/logiciel/cryotheque.pyz" ] && ICI=$(cd "$D" && pwd) && break
done
PYZ="$ICI/logiciel/cryotheque.pyz"
dire() {
    /usr/bin/osascript -e 'on run a' -e 'display dialog (item 1 of a) with title "Cryothèque" buttons {"OK"} default button 1' -e 'end run' "$1" >/dev/null 2>&1
}
if [ -z "$ICI" ]; then
    dire "@SEPARE@"
    exit 1
fi
lancer() {
    /usr/bin/osascript -e 'on run a' -e 'display notification (item 1 of a) with title "Cryothèque"' -e 'end run' "@DEMARRE@" >/dev/null 2>&1 &
    # Pas de nohup : sans terminal, celui du Mac refuse de démarrer.
    (trap '' HUP; exec "$@" -d "$ICI" ouvrir --arret-auto --fenetre) </dev/null >"${TMPDIR:-/tmp}/cryotheque.log" 2>&1 &
    exit 0
}
case "$(uname -m)" in arm64) ARCH=aarch64 ;; *) ARCH=x86_64 ;; esac
PY="$ICI/logiciel/python/mac-$ARCH/bin/python3.14"
if [ -f "$PY" ]; then
    [ -x "$PY" ] || chmod +x "$PY" 2>/dev/null
    lancer "$PY" -I "$PYZ"
fi
[ -x "$ICI/logiciel/mac/Cryotheque" ] && lancer "$ICI/logiciel/mac/Cryotheque"
for P in /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/bin/python3; do
    [ -x "$P" ] || continue
    # Sans les outils d'Apple, /usr/bin/python3 ne fait que proposer de les installer.
    [ "$P" != /usr/bin/python3 ] || /usr/bin/xcode-select -p >/dev/null 2>&1 || continue
    "$P" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null && lancer "$P" -I "$PYZ"
done
dire "@ABSENT@"
exit 1

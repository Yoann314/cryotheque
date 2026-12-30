#!/bin/sh
# Ouvre l'inventaire du dossier voisin, sans terminal. Rien à installer.
# Le programme ouvre sa propre fenêtre ; il montre lui-même ses erreurs dans une boîte de dialogue.
BASE=$(cd "$(dirname "$0")/../../.." && pwd)
ICI=
chercher() {
    for D in "$1/../@LOGICIEL@" "$1" "$1/.." "$1"/../*; do
        [ -f "$D/logiciel/cryotheque.pyz" ] && ICI=$(cd "$D" && pwd) && return
    done
}
chercher "$BASE"
# Après un téléchargement, macOS ouvre l'application depuis une copie isolée, sans ses voisins : mount dit d'où elle vient.
case "$ICI$BASE" in */AppTranslocation/*)
    VRAI=$(/sbin/mount | /usr/bin/sed -n 's#^\(/.*\) on [^ ]*/AppTranslocation/'"$(echo "$BASE" | /usr/bin/sed 's#.*/AppTranslocation/\([^/]*\).*#\1#')"'.*#\1#p' | /usr/bin/head -1)
    case "$VRAI" in *.app) VRAI=$(dirname "$VRAI") ;; esac
    [ -n "$VRAI" ] && chercher "$VRAI" ;;
esac
PYZ="$ICI/logiciel/cryotheque.pyz"
# Le programme s'est déjà copié sur ce Mac : le prendre là, il démarre bien plus vite qu'à travers le réseau.
COPIE="$HOME/Library/Caches/Cryotheque/logiciel-$(/usr/bin/stat -f '%m-%z' "$PYZ").pyz"
if [ -f "$COPIE" ]; then
    export CRYOTHEQUE_LOGICIEL="$PYZ"
    PYZ="$COPIE"
fi
dire() {
    /usr/bin/osascript -e 'on run a' -e 'display dialog (item 1 of a) with title "Cryothèque" buttons {"OK"} default button 1' -e 'end run' "$1" >/dev/null 2>&1
}
if [ -z "$ICI" ]; then
    dire "@SEPARE@"
    exit 1
fi
# Attend l'ouverture à la place du lanceur : un message le dit si c'est long, un autre si elle échoue.
surveiller() {
    TOURS=0; MESSAGE=
    while ! /usr/bin/grep -q 'http://127\|affich' "$JOURNAL" && kill -0 "$1" 2>/dev/null; do
        TOURS=$((TOURS + 1))
        if [ "$TOURS" = 10 ]; then
            /usr/bin/osascript -e 'on run a' -e 'display dialog (item 1 of a) with title "Cryothèque" buttons {"OK"} default button 1 giving up after 900' -e 'end run' "@DEMARRE@" >/dev/null 2>&1 &
            MESSAGE=$!
        fi
        sleep 0.3
    done
    [ -n "$MESSAGE" ] && kill "$MESSAGE" 2>/dev/null
    # Arrêt avant l'ouverture : le programme montre ses propres erreurs, pas celles de Python lui-même.
    if ! /usr/bin/grep -qE 'http://127|affich|^Erreur |programme/cli' "$JOURNAL"; then
        dire "@ECHEC@

$(/usr/bin/tail -3 "$JOURNAL" | /usr/bin/cut -c1-400)"
    fi
}
# Le programme prend la place de ce lanceur : pour le Mac, c'est la même application, avec son nom et son icône dans le Dock.
lancer() {
    JOURNAL="${TMPDIR:-/tmp}/cryotheque.log"
    : >"$JOURNAL"
    surveiller $$ </dev/null >/dev/null 2>&1 &
    trap '' HUP
    exec "$@" -d "$ICI" ouvrir --arret-auto --fenetre </dev/null >"$JOURNAL" 2>&1
}
case "$(uname -m)" in arm64) ARCH=aarch64 ;; *) ARCH=x86_64 ;; esac
# Une mise à jour a posé un Python plus récent : un seul fichier, déplié une fois sur ce Mac.
N=$(/usr/bin/head -1 "$ICI/logiciel/python/mac-$ARCH.txt" 2>/dev/null)
case "$N" in ""|*[!0-9.-]*) N= ;; esac
if [ -n "$N" ]; then
    NEUF="$HOME/Library/Caches/Cryotheque/portable-$N"
    ARCHIVE="$ICI/logiciel/python/nouveau-mac-$ARCH-$N.tgz"
    if [ ! -f "$NEUF/complet" ] && [ -f "$ARCHIVE" ]; then
        mkdir -p "$NEUF.$$.tmp" && /usr/bin/tar -xzf "$ARCHIVE" -C "$NEUF.$$.tmp" 2>/dev/null &&
            rm -rf "$NEUF" && mv "$NEUF.$$.tmp" "$NEUF"
        rm -rf "$NEUF.$$.tmp"
    fi
    # S'il ne marche pas sur ce Mac, celui d'origine est toujours là.
    [ -f "$NEUF/complet" ] && "$NEUF/bin/python3.14" -I -c 'import ssl, zlib' 2>/dev/null && lancer "$NEUF/bin/python3.14" -I "$PYZ"
fi
PY="$ICI/logiciel/python/mac-$ARCH/bin/python3.14"
if [ -f "$PY" ]; then
    # Python déjà copié sur ce Mac par le programme : bien plus rapide qu'à travers le réseau.
    CLE=$(/usr/bin/stat -f '%m-%z' "$PY")
    LOCAL="$HOME/Library/Caches/Cryotheque/python-$CLE"
    # Un collègue l'a déjà ouvert : tout Python tient dans un seul fichier, copié en quelques secondes.
    ARCHIVE="$ICI/logiciel/python/mac-$ARCH-$CLE.tgz"
    if [ ! -f "$LOCAL/complet" ] && [ -f "$ARCHIVE" ]; then
        mkdir -p "$LOCAL.$$.tmp" && /usr/bin/tar -xzf "$ARCHIVE" -C "$LOCAL.$$.tmp" 2>/dev/null &&
            rm -rf "$LOCAL" && mv "$LOCAL.$$.tmp" "$LOCAL"
        rm -rf "$LOCAL.$$.tmp"
    fi
    [ -f "$LOCAL/complet" ] && [ -x "$LOCAL/bin/python3.14" ] && lancer "$LOCAL/bin/python3.14" -I "$PYZ"
    # Téléchargé par un navigateur, il serait refusé sans explication : on demande, une fois pour toute l'équipe.
    if /usr/bin/xattr -p com.apple.quarantine "$PY" "${PY%/bin/*}"/lib/python3.14/lib-dynload/zlib*.so 2>/dev/null | /usr/bin/grep -q .; then
        /usr/bin/osascript -e 'on run a' -e 'display dialog (item 1 of a) with title "Cryothèque" buttons {item 2 of a, item 3 of a} default button 2 cancel button 1' -e 'end run' "@QUARANTAINE@" "@ANNULER@" "@AUTORISER@" >/dev/null 2>&1 || exit 0
        /usr/bin/find "$ICI/logiciel/python/mac-$ARCH" -type f \( -path '*/bin/*' -o -name '*.dylib' -o -name '*.so' \) -exec /usr/bin/xattr -d com.apple.quarantine {} + 2>/dev/null
        /usr/bin/xattr -dr com.apple.quarantine "${VRAI:-$BASE}"/Cryoth*.app 2>/dev/null
    fi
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

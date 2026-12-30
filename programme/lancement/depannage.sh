#!/bin/sh
# Double-clic : ouvre Cryothèque sur l'inventaire de ce dossier. Rien à installer :
# le programme utilise le Python portable rangé dans logiciel/python/.
ICI=$(cd "$(dirname "$0")@REMONTE@" && pwd)
CIBLE="$ICI@CIBLE@"
PYZ="$ICI/logiciel/cryotheque.pyz"
case "$(uname -m)" in
    arm64|aarch64) ARCH=aarch64 ;;
    x86_64|amd64) ARCH=x86_64 ;;
    *) ARCH=$(uname -m) ;;
esac
PY="$ICI/logiciel/python/@SYSTEME@-$ARCH/bin/python3.14"
# Une mise à jour a posé un Python plus récent : un seul fichier, déplié une fois sur cet ordinateur.
N=$(head -1 "$ICI/logiciel/python/@SYSTEME@-$ARCH.txt" 2>/dev/null)
case "$N" in ""|*[!0-9.-]*) N= ;; esac
if [ -n "$N" ]; then
    case "$(uname -s)" in
        Darwin) CACHE="$HOME/Library/Caches/Cryotheque" ;;
        *) CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/cryotheque" ;;
    esac
    NEUF="$CACHE/portable-$N"
    ARCHIVE="$ICI/logiciel/python/nouveau-@SYSTEME@-$ARCH-$N.tgz"
    if [ ! -f "$NEUF/complet" ] && [ -f "$ARCHIVE" ]; then
        mkdir -p "$NEUF.$$.tmp" && tar -xzf "$ARCHIVE" -C "$NEUF.$$.tmp" 2>/dev/null && rm -rf "$NEUF" && mv "$NEUF.$$.tmp" "$NEUF"
        rm -rf "$NEUF.$$.tmp"
    fi
    # S'il ne marche pas ici, celui d'origine est toujours là.
    [ -f "$NEUF/complet" ] && "$NEUF/bin/python3.14" -I -c "import ssl, zlib" 2>/dev/null && PY="$NEUF/bin/python3.14"
fi
if [ -f "$PY" ]; then
    [ -x "$PY" ] || chmod +x "$PY" 2>/dev/null
    exec "$PY" -I "$PYZ" -d "$CIBLE" ouvrir --arret-auto "$@"
fi
if [ -x "$ICI/logiciel/@SYSTEME@/Cryotheque" ]; then
    exec "$ICI/logiciel/@SYSTEME@/Cryotheque" -d "$CIBLE" ouvrir --arret-auto "$@"
fi
for P in python3.14 python3.13 python3.12 python3.11 python3.10 python3 /usr/bin/python3; do
    if command -v "$P" >/dev/null 2>&1 && "$P" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
        exec "$P" -I "$PYZ" -d "$CIBLE" ouvrir --arret-auto "$@"
    fi
done
echo "Aucun Python utilisable pour ce système ($(uname -s) $(uname -m)). Voir LISEZ-MOI.pdf."
read -r _

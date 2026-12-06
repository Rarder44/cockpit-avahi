#!/bin/bash
# Genera dist/install.sh: installer self-contained (curl | bash).
# I file di package/ e units/ sono embeddati in base64 (un heredoc per file),
# cosi' l'installer non dipende da file esterni.
#
# Opzioni:
#   -V <version>   versione da iniettare nel backend (default: quella del sorgente)
#   -R <owner/repo> repo GitHub per l'auto-update (default: quello del sorgente)
#
# Uso:
#   bash tools/generate_install.sh
#   bash tools/generate_install.sh -V 5 -R mio/cockpit-avahi
set -euo pipefail
cd "$(dirname "$0")/.."

# ===== Opzioni =====
VERSION_ARG=""
REPO_ARG=""
while [ $# -gt 0 ]; do
    case "$1" in
        -V) VERSION_ARG="$2"; shift 2 ;;
        -R) REPO_ARG="$2"; shift 2 ;;
        *) echo "Opzione sconosciuta: $1" >&2; exit 1 ;;
    esac
done

OUT=dist/install.sh
mkdir -p dist

files=(
    package/manifest.json
    package/index.html
    package/main.js
    package/style.css
    package/icon.svg
    package/backend.py
    package/restore.sh
    units/cockpit-avahi-restore.service
    units/avahi-daemon.service.d/cockpit-avahi.conf
)

for f in "${files[@]}"; do
    [ -f "$f" ] || { echo "Manca $f" >&2; exit 1; }
done

# ===== Testata (statica) =====
cat > "$OUT" <<'HEADER'
#!/bin/bash
# cockpit-avahi — installer self-contained.
#   install:    curl -fsSL <link>/install.sh | bash
#   uninstall:  curl -fsSL <link>/install.sh | bash -s -- uninstall
set -euo pipefail

MODE=${1:-install}
VERSION="__VERSION__"
PREFIX=/usr/local
PKG=cockpit-avahi
DEST="$PREFIX/share/cockpit/$PKG"
SYSTEMD_UNITS=/etc/systemd/system
AVAHI_SERVICES=/etc/avahi/services
AVAHID=avahi-daemon

have_systemd() { command -v systemctl >/dev/null 2>&1; }

have_cockpit() {
    command -v cockpit >/dev/null 2>&1 && return 0
    [ -d /usr/share/cockpit ] && return 0        # pagine cockpit di sistema
    [ -d /usr/lib/cockpit ] && return 0
    have_systemd && systemctl list-unit-files 2>/dev/null | grep -q '^cockpit\.service' && return 0
    # flatpak/altre installazioni: cockpit in ascolto su 9090
    command -v ss >/dev/null 2>&1 && ss -ltn 2>/dev/null | grep -q ':9090 ' && return 0
    return 1
}

if [ "$(id -u)" -ne 0 ]; then
    echo "ERROR: must be run as root." >&2
    echo "  Correct usage:  curl -fsSL <url> | sudo bash" >&2
    echo "  (note: 'sudo curl ... | bash' does NOT work: sudo applies only to curl, the bash on the right of the pipe still runs as your user)" >&2
    exit 1
fi

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# ===== File embeddati (base64, un heredoc per file) =====

HEADER

VERSION="${VERSION_ARG:-dev}"
# Versione/repo iniettati in una copia di backend.py (il sorgente non cambia).
BACKEND_SRC=package/backend.py
BACKEND_TMP=""
if [ -n "$VERSION_ARG" ] || [ -n "$REPO_ARG" ]; then
    BACKEND_TMP=$(mktemp)
    trap 'rm -f "$BACKEND_TMP" 2>/dev/null' EXIT
    cp package/backend.py "$BACKEND_TMP"
    [ -n "$VERSION_ARG" ] && sed -i "s|^VERSION = .*|VERSION = \"$VERSION_ARG\"|" "$BACKEND_TMP"
    [ -n "$REPO_ARG" ] && sed -i "s|^UPDATE_REPO = .*|UPDATE_REPO = \"$REPO_ARG\"|" "$BACKEND_TMP"
    BACKEND_SRC="$BACKEND_TMP"
fi

for f in "${files[@]}"; do
    src="$f"
    [ "$f" = "package/backend.py" ] && src="$BACKEND_SRC"
    {
        echo "mkdir -p \"\$WORK/$(dirname "$f")\""
        echo "base64 -d > \"\$WORK/$f\" <<'B64'"
        base64 -w0 "$src"
        echo ""
        echo "B64"
    } >> "$OUT"
done

# Versione stampata dall'installer (placeholder nel header statico).
sed -i "s|__VERSION__|$VERSION|" "$OUT"

# ===== Coda (statica) =====
cat >> "$OUT" <<'FOOTER'

# ===== Install / uninstall =====

install_avahi() {
    if command -v avahi-daemon >/dev/null 2>&1 || [ -e "/lib/systemd/system/$AVAHID.service" ]; then
        return 0
    fi
    echo "avahi-daemon not found: trying to install it..."
    if command -v dnf >/dev/null 2>&1; then
        dnf install -y avahi avahi-python || true
    elif command -v yum >/dev/null 2>&1; then
        yum install -y avahi || true
    elif command -v apt-get >/dev/null 2>&1; then
        apt-get update -qq || true
        apt-get install -y avahi-daemon || true
    elif command -v pacman >/dev/null 2>&1; then
        pacman -S --noconfirm avahi || true
    fi
}

do_install() {
    install_avahi

    # Check cockpit (warning solo: la pagina funziona comunque se cockpit c'e').
    if ! have_cockpit; then
        echo "WARNING: cockpit does not seem to be installed (the page will not be visible until it is)."
    fi

    # Package cockpit.
    mkdir -p "$DEST"
    # updates/ e' la cache di install.sh della versione in carica: e' vecchia,
    # e install non cancella i file in eccesso, quindi si toglie esplicitamente.
    rm -rf "$DEST/updates"
    for f in manifest.json index.html main.js style.css icon.svg backend.py restore.sh; do
        install -m 644 "$WORK/package/$f" "$DEST/$f"
    done
    chmod 755 "$DEST/restore.sh" "$DEST/backend.py"

    # Unit systemd + drop-in.
    if have_systemd; then
        install -m 644 "$WORK/units/cockpit-avahi-restore.service" "$SYSTEMD_UNITS/"
        mkdir -p "$SYSTEMD_UNITS/avahi-daemon.service.d"
        install -m 644 "$WORK/units/avahi-daemon.service.d/cockpit-avahi.conf" "$SYSTEMD_UNITS/avahi-daemon.service.d/"
        systemctl daemon-reload || true
        systemctl enable --now cockpit-avahi-restore || \
            echo "WARNING: could not enable cockpit-avahi-restore (try: systemctl enable --now cockpit-avahi-restore)"
    else
        echo "WARNING: systemd not available: restore units not installed."
    fi

    echo
    echo "=== cockpit-avahi v${VERSION} installed ==="
    echo "Page:     https://localhost:9090/$PKG/   (menu System > mDNS (Avahi))"
    echo "Services: $AVAHI_SERVICES/cockpit-avahi-*.service"
    echo "Restore:  systemctl status cockpit-avahi-restore"
}

do_uninstall() {
    if have_systemd; then
        systemctl disable --now cockpit-avahi-restore 2>/dev/null || true
        rm -f "$SYSTEMD_UNITS/cockpit-avahi-restore.service"
        rm -f "$SYSTEMD_UNITS/avahi-daemon.service.d/cockpit-avahi.conf"
        systemctl daemon-reload || true
    fi
    rm -rf "$DEST"
    # Solo i file nostri (prefix cockpit-avahi-): mai toccare .service altrui.
    rm -f "$AVAHI_SERVICES"/cockpit-avahi-*.service
    rm -f /etc/avahi/cockpit-avahi.json
    echo "=== cockpit-avahi removed ==="
    echo "Note: /etc/avahi/avahi-daemon.conf has been left as it was."
}

case "$MODE" in
    install)   do_install ;;
    uninstall) do_uninstall ;;
    *) echo "Usage: install.sh [install|uninstall]" >&2; exit 1 ;;
esac
FOOTER

chmod +x "$OUT"
echo "Generato $OUT ($(wc -l < "$OUT") righe, $(du -h "$OUT" | cut -f1))"

#!/bin/bash
# Genera gli artifact di rilascio in dist/:
#   install.sh                — installer PURO: scarica lo zip della STESSA
#                               release da cui e' stato scaricato e lo
#                               installa. Per ogni release cambia solo la
#                               riga VERSION (e REPO).
#   cockpit-avahi-v<ver>.zip  — tutti i file installabili (package/*, units/*),
#                               con backend.py gia' iniettato
#                               (VERSION/UPDATE_REPO). Serve anche a chi
#                               installa a mano (vedi README "Manual install").
#
# Opzioni:
#   -V <version>     versione (default: dev)
#   -R <owner/repo>  repo GitHub per l'auto-update (default: Rarder44/cockpit-avahi)
#
# Uso:
#   bash tools/generate_install.sh
#   bash tools/generate_install.sh -V 5 -R mio/cockpit-avahi
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)

VERSION_ARG=""
REPO_ARG=""
while [ $# -gt 0 ]; do
    case "$1" in
        -V) VERSION_ARG="$2"; shift 2 ;;
        -R) REPO_ARG="$2"; shift 2 ;;
        *) echo "Opzione sconosciuta: $1" >&2; exit 1 ;;
    esac
done

VERSION="${VERSION_ARG:-dev}"
REPO="${REPO_ARG:-Rarder44/cockpit-avahi}"

files=(
    package/manifest.json
    package/index.html
    package/main.js
    package/style.css
    package/icon.svg
    package/fonts/RedHatText-Regular.woff2
    package/fonts/RedHatText-Medium.woff2
    package/fonts/RedHatText-Bold.woff2
    package/fonts/RedHatDisplay-Regular.woff2
    package/fonts/RedHatDisplay-Medium.woff2
    package/fonts/RedHatDisplay-Bold.woff2
    package/backend.py
    package/restore.sh
    package/restore-files.sh
    package/publish-noreverse.sh
    units/cockpit-avahi-restore.service
    units/cockpit-avahi-noreverse.service
    units/avahi-daemon.service.d/cockpit-avahi.conf
)

for f in "${files[@]}"; do
    [ -f "$f" ] || { echo "Manca $f" >&2; exit 1; }
done

mkdir -p dist
rm -f "dist/install.sh" "dist/cockpit-avahi-v${VERSION}.zip"

# ===== Staging: copia dei file + iniezione versione/repo in backend.py =====
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT

for f in "${files[@]}"; do
    mkdir -p "$STAGE/$(dirname "$f")"
    cp "$f" "$STAGE/$f"
done
# Versione/repo iniettati nella copia (il sorgente non cambia).
sed -i "s|^VERSION = .*|VERSION = \"$VERSION\"|" "$STAGE/package/backend.py"
sed -i "s|^UPDATE_REPO = .*|UPDATE_REPO = \"$REPO\"|" "$STAGE/package/backend.py"

# ===== Zip dei file installabili (entry: package/... units/...) =====
( cd "$STAGE" && python3 -m zipfile -c "$ROOT/dist/cockpit-avahi-v${VERSION}.zip" package units )

# ===== install.sh (testata stabile) =====
OUT=dist/install.sh
cat > "$OUT" <<'HEADER'
#!/bin/bash
# cockpit-avahi — pure installer.
# Downloads the files zip of THIS release from GitHub and installs it.
# Per release only the two lines below change; the script is stable.
#   install:    curl -fsSL <link>/install.sh | sudo bash
#   uninstall:  curl -fsSL <link>/install.sh | sudo bash -s -- uninstall
set -euo pipefail

MODE=${1:-install}
VERSION="__VERSION__"
REPO="__REPO__"
# =========================================================
PREFIX=/usr/local
PKG=cockpit-avahi
DEST="$PREFIX/share/cockpit/$PKG"
SYSTEMD_UNITS=/etc/systemd/system
AVAHI_SERVICES=/etc/avahi/services
AVAHID=avahi-daemon

ZIP="cockpit-avahi-v${VERSION}.zip"
ZIP_URL="https://github.com/${REPO}/releases/download/v${VERSION}/${ZIP}"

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

# ===== Download + estrazione dello zip (solo in modalità install) =====
if [ "$MODE" = install ]; then
    echo "Downloading $ZIP_URL ..."
    curl -fsSL "$ZIP_URL" -o "$WORK/$ZIP"
    if command -v python3 >/dev/null 2>&1; then
        python3 -m zipfile -e "$WORK/$ZIP" "$WORK"
    elif command -v unzip >/dev/null 2>&1; then
        unzip -q "$WORK/$ZIP" -d "$WORK"
    else
        echo "ERROR: cannot extract $ZIP: install python3 or unzip." >&2
        exit 1
    fi
fi

HEADER
sed -i "s|__VERSION__|$VERSION|" "$OUT"
sed -i "s|__REPO__|$REPO|" "$OUT"

# ===== Coda (stabile) =====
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
    for f in manifest.json index.html main.js style.css icon.svg backend.py restore.sh restore-files.sh publish-noreverse.sh; do
        install -m 644 "$WORK/package/$f" "$DEST/$f"
    done
    # Font Red Hat (issue 16): cartella propria, copiata intera.
    install -d "$DEST/fonts"
    install -m 644 "$WORK"/package/fonts/*.woff2 "$DEST/fonts/"
    chmod 755 "$DEST/restore.sh" "$DEST/restore-files.sh" "$DEST/backend.py" "$DEST/publish-noreverse.sh"

    # Unit systemd + drop-in.
    if have_systemd; then
        install -m 644 "$WORK/units/cockpit-avahi-restore.service" "$SYSTEMD_UNITS/"
        install -m 644 "$WORK/units/cockpit-avahi-noreverse.service" "$SYSTEMD_UNITS/"
        mkdir -p "$SYSTEMD_UNITS/avahi-daemon.service.d"
        install -m 644 "$WORK/units/avahi-daemon.service.d/cockpit-avahi.conf" "$SYSTEMD_UNITS/avahi-daemon.service.d/"
        systemctl daemon-reload || true
        systemctl enable --now cockpit-avahi-restore || \
            echo "WARNING: could not enable cockpit-avahi-restore (try: systemctl enable --now cockpit-avahi-restore)"
        systemctl enable --now cockpit-avahi-noreverse || \
            echo "WARNING: could not enable cockpit-avahi-noreverse (try: systemctl enable --now cockpit-avahi-noreverse)"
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
        systemctl disable --now cockpit-avahi-noreverse 2>/dev/null || true
        rm -f "$SYSTEMD_UNITS/cockpit-avahi-restore.service"
        rm -f "$SYSTEMD_UNITS/avahi-daemon.service.d/cockpit-avahi.conf"
        rm -f "$SYSTEMD_UNITS/cockpit-avahi-noreverse.service"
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
echo "Generato $OUT ($(wc -l < "$OUT") righe) + dist/cockpit-avahi-v${VERSION}.zip"

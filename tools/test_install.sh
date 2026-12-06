#!/bin/bash
# Verifica che i file embeddati in dist/install.sh, decodificati,
# coincidano byte-per-byte con le sorgenti in package/ e units/.
# Esegue:  bash tools/test_install.sh
set -euo pipefail
cd "$(dirname "$0")/.."

SRC_FILES=(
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

# Estrai il blocco "base64 -d > "$WORK/<rel>" <<'B64' ... B64" per ogni file.
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

fail=0
for f in "${SRC_FILES[@]}"; do
    # Trova il blocco relativo a questo file e decodifica.
    python3 - "$f" <<'PY'
import sys, re, base64, os, tempfile
f = sys.argv[1]
txt = open("dist/install.sh").read()
# regex: base64 -d > "$WORK/<f>" <<'B64'\n(payload)\nB64
pat = re.compile(r'base64 -d > "\$WORK/' + re.escape(f) + r'" <<.B64.\n(.*?)\nB64', re.S)
m = pat.search(txt)
if not m:
    print(f"MISS {f}"); sys.exit(1)
data = base64.b64decode(m.group(1))
orig = open(f, "rb").read()
out = os.path.join(tempfile.gettempdir(), "dec_" + f.replace("/", "_"))
open(out, "wb").write(data)
print(f"{'OK  ' if data == orig else 'DIFF'} {f} ({len(orig)}b)")
if data != orig:
    sys.exit(2)
PY
    rc=$?
    if [ $rc -ne 0 ]; then fail=1; fi
done

if [ $fail -ne 0 ]; then
    echo "FAIL: un file embeddato non corrisponde alla sorgente." >&2
    exit 1
fi
echo "TUTTI I FILE EMBEDDATI OK"

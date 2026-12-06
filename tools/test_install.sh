#!/bin/bash
# Verifica gli artifact di rilascio generati da tools/generate_install.sh:
#   1. zip: lista esatta dei 15 file, contenuto byte-identico alle sorgenti
#      (backend.py: confronto con sorgente + iniezione simulata);
#   2. install.sh: stabile tra release — generare con due versioni diverse
#      produce lo stesso script tranne le righe VERSION/REPO;
#   3. install.sh: sintassi ok, URL zip coerente con la versione.
# Nota: confronti in python3 (questo ambiente non ha cmp/diff).
# Esegue:  bash tools/test_install.sh
set -euo pipefail
cd "$(dirname "$0")/.."

fail=0

# ===== 1) zip: contenuto == sorgenti =====
bash tools/generate_install.sh -V 99 -R test/repo
[ -f dist/cockpit-avahi-v99.zip ] || { echo "FAIL: zip non generato" >&2; exit 1; }

if ! python3 - <<'PY'
import re, sys, zipfile
zf = zipfile.ZipFile("dist/cockpit-avahi-v99.zip")
src_files = [
    "package/manifest.json", "package/index.html", "package/main.js",
    "package/style.css", "package/icon.svg",
    "package/fonts/RedHatText-Regular.woff2", "package/fonts/RedHatText-Medium.woff2",
    "package/fonts/RedHatText-Bold.woff2", "package/fonts/RedHatDisplay-Regular.woff2",
    "package/fonts/RedHatDisplay-Medium.woff2", "package/fonts/RedHatDisplay-Bold.woff2",
    "package/backend.py", "package/restore.sh", "package/restore-files.sh",
    "package/publish-noreverse.sh",
    "units/cockpit-avahi-restore.service",
    "units/cockpit-avahi-noreverse.service",
    "units/avahi-daemon.service.d/cockpit-avahi.conf",
]
names = sorted(n for n in zf.namelist() if not n.endswith("/"))
if names != sorted(src_files):
    print(f"FAIL: lista zip != sorgenti: {names}"); sys.exit(1)
src = open("package/backend.py").read()
exp_backend = re.sub(r'^VERSION = .*', 'VERSION = "99"', src, flags=re.M)
exp_backend = re.sub(r'^UPDATE_REPO = .*', 'UPDATE_REPO = "test/repo"', exp_backend, flags=re.M)
fail = 0
for f in src_files:
    data = zf.read(f)
    exp = exp_backend.encode() if f == "package/backend.py" else open(f, "rb").read()
    ok = data == exp
    print(("OK  " if ok else "DIFF") + " " + f + (" (iniettato)" if f == "package/backend.py" else ""))
    if not ok:
        fail = 1
sys.exit(fail)
PY
then fail=1; fi

# ===== 2) stabilità di install.sh tra versioni =====
# Rimuovi le righe VERSION/REPO: il resto deve essere identico tra versioni.
strip() { grep -v '^VERSION="' "$1" | grep -v '^REPO="'; }

bash tools/generate_install.sh -V 77 -R test/repo
strip dist/install.sh > /tmp/_inst-77.sh
grep -q '^VERSION="77"$' dist/install.sh || { echo "FAIL: VERSION=\"77\" assente in install.sh" >&2; fail=1; }
grep -q '^REPO="test/repo"$' dist/install.sh || { echo "FAIL: REPO=\"test/repo\" assente in install.sh" >&2; fail=1; }

bash tools/generate_install.sh -V 88 -R test/repo
strip dist/install.sh > /tmp/_inst-88.sh

if python3 -c '
import sys
a = open("/tmp/_inst-77.sh", "rb").read()
b = open("/tmp/_inst-88.sh", "rb").read()
sys.exit(0 if a == b else 2)'; then
    echo "OK  install.sh stabile tra versioni (differenza solo VERSION/REPO)"
else
    echo "FAIL: install.sh cambia oltre VERSION/REPO tra versioni" >&2
    fail=1
fi

# ===== 3) sintassi + URL coerente + lista-copia completa =====
bash -n dist/install.sh || { echo "FAIL: sintassi install.sh" >&2; fail=1; }
# La lista-copia di do_install deve includere fonts/ (issue 16: i woff2
# erano nello zip ma non copiati → 404 sul VM).
grep -q 'install -d "\$DEST/fonts"' dist/install.sh \
    || { echo "FAIL: install.sh non copia fonts/" >&2; fail=1; }
grep -q 'package/fonts/\*\.woff2' dist/install.sh \
    || { echo "FAIL: install.sh non copia i woff2" >&2; fail=1; }

# Simulazione della copia di do_install (senza root): zip → DEST, come
# la fa l'installer: 9 file + 6 woff2 = 15 file totali.
SIM=$(mktemp -d)
python3 -m zipfile -e dist/cockpit-avahi-v99.zip "$SIM"
mkdir -p "$SIM/DEST"
if ( cd "$SIM" && \
      for f in manifest.json index.html main.js style.css icon.svg backend.py restore.sh restore-files.sh publish-noreverse.sh; do \
          install -m 644 "package/$f" "DEST/$f"; done && \
      install -d DEST/fonts && \
      install -m 644 package/fonts/*.woff2 DEST/fonts/ ); then
    n=$(find "$SIM/DEST" -type f | wc -l)
    if [ "$n" -eq 15 ]; then
        echo "OK  simulazione copia do_install (15 file, fonts/ incluso)"
    else
        echo "FAIL: simulazione copia: $n file, attesi 14" >&2; fail=1
    fi
else
    echo "FAIL: simulazione copia (comandi install falliti)" >&2; fail=1
fi
rm -rf "$SIM"
grep -q 'ZIP_URL="https://github.com/${REPO}/releases/download/v${VERSION}/${ZIP}"' dist/install.sh \
    || { echo "FAIL: URL zip non coerente" >&2; fail=1; }
if grep -q "B64" dist/install.sh; then
    echo "FAIL: resta del base64 in install.sh" >&2
    fail=1
fi

if [ $fail -ne 0 ]; then
    echo "FAIL: test install" >&2
    exit 1
fi
echo "TUTTI I TEST INSTALL OK"

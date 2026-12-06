#!/usr/bin/env bash
# Scopo: verificare la logica SKIP dello step "Bump versione" di
# .github/workflows/release.yml nell'ESATTO ambiente di CI
# (actions/checkout = --no-tags --depth=1: i tag non ci sono).
# Parametri: -R repo (default Rarder44/cockpit-avahi)
# Uso: bash tools/test_release_skip.sh
# NOTE: il blocco qui sotto E'RISSPECCHIA lo step del workflow — se cambi
# quello, cambia anche qui (e viceversa).
set -e
R="${1:-Rarder44/cockpit-avahi}"
T=$(mktemp -d)
trap "rm -rf $T" EXIT
git clone -q --depth 1 --no-tags "https://github.com/$R.git" "$T/repo"
cd "$T/repo"

# --- inizio specchietto dello step Bump versione ---
LAST=$(curl -fsSL -H 'Accept: application/vnd.github+json' \
  "https://api.github.com/repos/$R/releases?per_page=1" \
  2>/dev/null | grep -m1 -o '"tag_name": *"[^"]*"' | grep -o '[0-9]\+' | head -1 || true)
NEW=$(( ${LAST:-0} + 1 ))
SKIP=false
if [ -n "$LAST" ]; then
  TAG="v$LAST"
  git fetch --depth=1 origin "refs/tags/$TAG:refs/tags/$TAG" 2>/dev/null || true
  if git cat-file -e "${TAG}^{commit}" 2>/dev/null; then
    N=$(git diff --name-only "${TAG}" HEAD -- package/ units/ | wc -l)
    [ "$N" -eq 0 ] && SKIP=true
  fi
fi
# --- fine specchietto ---

echo "LAST=$LAST NEW=$NEW SKIP=$SKIP"
[ -n "$LAST" ] || { echo "FALLITO: nessun release trovato?"; exit 1; }
[ "$SKIP" = "true" ] || { echo "FALLITO: SKIP atteso (package/ invariato da v$LAST) — il fetch del tag probabilmente non ha creato il ref locale"; exit 1; }
echo "PASS"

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
# Specchia il workflow (issue 30): API autenticata se gh c'e' (come in CI, dove
# GH_TOKEN=CI_PAT), fallback curl anonimo; retry 3; guard: LAST vuoto → FALLITO
# (mai NEW=1 → collisione con il tag v1 antico).
LAST=""
for i in 1 2 3; do
  if command -v gh >/dev/null 2>&1; then
    LAST=$(gh api "repos/$R/releases?per_page=1" --jq '.[0].tag_name // empty' 2>/dev/null | grep -o '[0-9]\+' | head -1 || true)
  else
    LAST=$(curl -fsSL -H 'Accept: application/vnd.github+json' \
      "https://api.github.com/repos/$R/releases?per_page=1" \
      2>/dev/null | grep -m1 -o '"tag_name": *"[^"]*"' | grep -o '[0-9]\+' | head -1 || true)
  fi
  [ -n "$LAST" ] && break
  sleep 5
done
[ -n "$LAST" ] || { echo "FALLITO: impossibile leggere l'ultimo release dall'API GitHub. Meglio fallire che pubblicare v1." >&2; exit 1; }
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
git cat-file -e "${TAG}^{commit}" 2>/dev/null || { echo "FALLITO: tag $TAG non fetchato (ref locale mancante) — bug v26 classe"; exit 1; }
# Attesa indipendente: SKIP true solo se N=0 file diversi in package/+units/
N=$(git diff --name-only "${TAG}" HEAD -- package/ units/ | wc -l)
EXP=$( [ "$N" -eq 0 ] && echo true || echo false )
[ "$SKIP" = "$EXP" ] || { echo "FALLITO: SKIP=$SKIP atteso $EXP (N=$N file diversi da $TAG)"; exit 1; }
echo "PASS (SKIP corretto: $SKIP, N=$N)"

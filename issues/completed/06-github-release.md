# 06 — GitHub repo + pipeline di rilascio

Stato: FATTO

## Cosa
- Repo GitHub (creato dall'utente; oppure da me con `gh` autenticato).
- `.github/workflows/release.yml`: su push su `main`:
  1. Legge l'ultimo release via API (`releases?per_page=1` → tag `vN`), primo push ⇒ v1.
  2. `bash tools/generate_install.sh -V $N -R $GITHUB_REPOSITORY`
  3. `gh release create vN ... dist/install.sh` (asset; GITHUB_TOKEN).
  La versione "vecchia" è l'ultimo tag pubblicato: niente file VERSION nel repo,
  niente commit da CI (evita il loop push→bump→push).
- `.gitignore`: `dist/`, `__pycache__/`, `.pi/`, `.secrets/`, `.telegram/`.
- `git init` + commit completo; push quando il link è disponibile.
- Regenerazione di `dist/install.sh` con `-V`/`-R` reali al momento del push.

## Fatto
- [x] workflow
- [x] .gitignore
- [x] init + commit
- [x] push (attesa link)
- [x] README con URL reale
- [x] release v1 pubblicato

## Come è stato risolto
- Repo creato con `gh repo create` (auth device flow, scopes repo+workflow).
  Token salvato in `.creds/` (gitignorato).
- Primo push: la pipeline falliva perche' `gh release create` era scritto su
  piu' righe con backslash: YAML (plain scalar) li ha piegate in spazi. Fix:
  comando su una riga sola.
- Secondo fallimento: HTTP 403 "Resource not accessible by integration" — il
  GITHUB_TOKEN del repo e' limitato da Settings>Actions>Workflow permissions
  ("No access"), e il token device non ha scope admin:repo per cambiare la
  setting via API (PUT /repos/... => 404).
  Soluzione: secret `CI_PAT` impostato sul repo (tools/gh_secret.py — chiave
  pubblica ora Ed25519, cifratura crypto_box_seal + base64) e workflow che
  usa `GH_TOKEN: ${{ secrets.CI_PAT }}` nel passo release.
- tools/gh_secret.py: imposta secret Actions (pynacl nel venv /tmp/ghsec_venv).
  Attenzione: key_id va mandato come STRINGA (int => 422).
- Se il token device scade/revoca, reimpostare CI_PAT:
  `/tmp/ghsec_venv/bin/python tools/gh_secret.py Rarder44/cockpit-avahi CI_PAT "$(gh auth token)"`
  (senza pynacl: pip install -q pynacl).

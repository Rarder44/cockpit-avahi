# 06 — GitHub repo + pipeline di rilascio

Stato: DA FARE (bloccato sul link del repo, da dare l'utente)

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
- [ ] push (attesa link)
- [ ] README con URL reale

## Come è stato risolto
(da compilare al completamento)

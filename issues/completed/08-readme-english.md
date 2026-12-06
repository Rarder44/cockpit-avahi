# 08 — README + repo description in English, real GitHub links

Stato: FATTO

## Cosa
- `README.md` tradotto in inglese (ora in italiano).
- Sostituiti i placeholder `https://<host>/install.sh` con gli URL reali GitHub:
  - stabile: `https://github.com/Rarder44/cockpit-avahi/releases/latest/download/install.sh`
  - da main: `https://raw.githubusercontent.com/Rarder44/cockpit-avahi/main/dist/install.sh`
- Link al progetto (repo GitHub) in testa al README.
- Descrizione del repo GitHub (ora in italiano) → inglese, via `gh repo edit --description`.

## Come è stato risolto
- README riscritto in inglese; placeholder `https://<host>/install.sh` → URL reali GitHub
  (releases/latest/download/install.sh + raw main); link al repo in testa.
- Descrizione repo → inglese con `gh repo edit --description`.
- Commit a9cc413; il push genera automaticamente la release successiva (pipeline).

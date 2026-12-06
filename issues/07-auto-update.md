# 07 — Auto-update: check versione + banner "Installa"

Stato: FATTO

## Cosa
- `package/backend.py`:
  - Costanti `VERSION = "dev"` e `UPDATE_REPO = ""` (iniettate dal generatore al build;
    override da env `AVAHI_COCKPIT_UPDATE_REPO` / `AVAHI_COCKPIT_UPDATE_API` solo per i test).
  - Comando `update-check`: legge l'API GitHub `releases/latest` di UPDATE_REPO,
    restituisce `{ok, installed, latest, update_available, download_url}`.
    Errore di rete NON è un fallimento: `{ok, update_available:false, error:msg}`.
    Versione installata non numerica ("dev") ⇒ se esiste un release è disponibile.
  - Comando `update`: scarica l'asset `install.sh` del release più recente
    (browser_download_url) in /tmp e lo esegue con `bash` (timeout 300s).
    Restituisce `{ok, message (coda output), version}`; version letto dal
    backend.py appena riscritto a disco.
- `package/main.js`: all'apertura della pagina `api("update-check")`;
  se `update_available` ⇒ banner giallo in cima:
  "Nuova versione N disponibile (installata: M)" + pulsante **Installa**.
  Click ⇒ busy ⇒ `api("update")` ⇒ notifica + nascondi banner; errore ⇒ notifica rossa.
- `tools/generate_install.sh`: nuove opzioni `-V <version>` e `-R <owner/repo>`:
  sed sulla copia di backend.py prima del base64 (`VERSION`, `UPDATE_REPO`),
  e `VERSION` stampato nel banner dell'installer.

## Regola di confronto
`latest > int(installed)` se installed è numerico; se "dev"/non numerico e
esiste un release ⇒ `update_available = true`.

## Fatto
- [x] backend: update-check + update
- [x] main.js: banner + Installa
- [x] generator: -V / -R
- [x] test_backend.py: update-check (API finta file://) + update (install.sh finto)
- [x] docs + README aggiornati

## Come è stato risolto
- Versione: costante VERSION in backend.py, iniettata dal generatore (-V) nel
  base64 embeddato; UPDATE_REPO iniettato con -R. install.sh la stampa nel banner.
- update-check: GET api.github.com/repos/<repo>/releases/latest (urllib stdlib,
  timeout 30s). Errore rete = ok:true + update_available:false (la pagina non
  mostra il banner, nessun allarme). installed non numerico ("dev") =>
  aggiornamento disponibile se esiste un release.
- update: scarica l'asset install.sh (browser_download_url) in /tmp, lo esegue
  con bash (timeout 300s), riporta la coda dell'output e la version letta dal
  backend.py riscritto a disco. Il processo in esecuzione non soffre la
  sovrascrittura (python ha gia' letto il file; su Linux rewrite e' legale).
- UI: all'apertura checkUpdate() (silenziosa); banner .update-banner con
  "Installa" (api update) e "Più tardi".
- Test: 23 test, API release finta via file:// (urllib la supporta) e
  install.sh finto che tocca un marker.

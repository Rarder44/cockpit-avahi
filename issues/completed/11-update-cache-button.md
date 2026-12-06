# 11 — Cache installer + pulsante versione

Data: 2026-07-02 — stato: completato

## Obiettivo (richiesta utente)
1. Quando il plugin offre un aggiornamento (check), scaricare subito install.sh e
   salvarlo in un cache dedicato: `/usr/local/share/cockpit/cockpit-avahi/updates/`.
   L'installazione poi usa quella copia (niente rete al momento del click).
2. In alto a destra un pulsante con la versione installata (es. "v4");
   al click rilancia il check aggiornamento.

## Perché
- Il download all'atto del click era il punto fragile (rete assente = update bloccato).
- Vedere la versione installata e poter rilanciare il check on-demand.

## Piani
### backend.py
- Cache: `<PKG_DIR>/updates/install-latest.sh`; dir overridable via
  `AVAHI_COCKPIT_UPDATE_CACHE` (per i test, senza sporcare il repo).
- `update-check`: se c'e' l'update, scarica l'asset nel cache (non bloccante:
  se il download fallisce, il banner resta, `cached: false`).
- `update`: usa il cache se esiste; altrimenti scarica nel cache e poi esegue.
### tools/generate_install.sh
- All'installazione: `rm -rf "$PKG_DIR/updates"` (il cache della versione
  vecchia e' vecchio; il `cp -r` da solo non lo cancellerebbe).
### UI (main.js/style.css)
- Header destra: `<button id="check-ver" class="btn ver-btn">vN</button>`
  (titolo "Check for updates now"); N dalla risposta update-check (fin prima "?").
- Click → `checkUpdate()` (stesso flusso del load; delega click esistente).
### Test (tools/test_backend.py)
- Stesso schema file://: check → `cached: true` + file in cache;
  poi cancello l'asset finto e `update` va lo stesso a buon fine (dimostra che
  usa il cache); `update` senza cache → scarica e esegue.

## Fatto (v8)
- backend: `cache_dir()` (override `AVAHI_COCKPIT_UPDATE_CACHE`), `download_to_cache()`;
  `update-check` pre-scarica install.sh nel cache quando c'e' l'update (`cached: true/false`,
  `cache_error` se il download fallisce — non bloccante);
  `update` usa il cache se c'e', altrimenti scarica nel cache e poi esegue.
- installer: `rm -rf "$DEST/updates"` prima della copia (il cache della versione
  vecchia non sopravviverebbe al `cp` altrimenti).
- UI: pulsante `vN` in alto a destra (header, a sinistra di Refresh),
  `#btn-check-ver`, click → `checkUpdate()`. N arriva da `update-check.installed`.
- Test: check con cache (file esposto), update da cache con asset rimosso,
  update senza cache (scarica + esegue).

## Note / scoperte
- `bash install.sh` (self-update) esegue il cache da `bash cache_path()`: ok su Linux
  (inode vivo anche se il file viene tolto a install completato).
chiuso (spedito in v8: cache install.sh al check, pulsante vN in alto a destra; vedi commit 06104e7).

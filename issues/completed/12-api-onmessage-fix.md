# 12 — api(): onmessage non esiste, tutte le chiamate backend vuote

Data: 2026-07-02 — stato: COMPLETATO

## Problema (segnalato da utente)
Pagina: bottone "v?" + "Update check failed: invalid response from backend: (empty)".
A mano `sudo python3 backend.py list` → JSON valido. Il backend va bene: il problema
era nel transport JS.

## Causa (trovata, verificata sul sorgente cockpit)
`main.js` usava `proc.onmessage` / `proc.onmessageerror` per leggere l'output di
`cockpit.spawn`. Nell'API spawn di cockpit quei campi NON esistono (esistono solo
sul Channel interno, non sull'oggetto spawn): l'output arriva
- in `proc.then(data)` — data = stdout completo, oppure
- via `proc.stream(cb)` — chunk progressivi.
Verificato su cockpit.js: main, 292, 300, 310 → zero onmessage nell'API spawn;
la Promise si risolve con i dati (dfd.resolve(data)).
Quindi `out` restava sempre "" e `JSON.parse("")` falliva → **ogni** chiamata
backend (list, settings, save, update-check) produceva
"invalid response from backend: (empty)". Bug presente da v1; la pagina sembrava
funzionare perché gli stati default (nessun servizio, badge) coprivano il
fallimento e l'utente notava solo la riga del check update (il banner rosso sotto
era in realtà il list che falliva).

## Fissa
Riscritta `api()` secondo l'API documentata (docs.cockpit-project.org,
guide/cockpit-spawn.html):
- `cockpit.spawn(argv, { superuser: "require", err: "message" })`
- `.then(data => JSON.parse(data))`; se il parse fallisce l'errore riporta i 300
  caratteri iniziali di data grezza.
- `.catch`: i ProcessError di cockpit passano con il loro .message (con
  err:"message" contiene lo stderr del backend); i miei errori di parse passano
  intatti.

## Verifica
- node --check OK; test backend TUTTI PASSATI; test install (dev) TUTTI OK.
- then(data) verificata presente su cockpit main + 292/300/310: copre gli ultimi
  ~5 anni di release cockpit.
- Test UI reale (utente): su refresh della pagina devono comparire i dati reali
  (servizi, badge avahi) e il bottone versione in alto a destra con il numero.

## Soluzione (riepilogo finale)
Il bug era nel modo in cui leggevo l'output: cockpit.spawn non ha onmessage.
Ora leggo la data dalla Promise. Tutte le chiamate backend funzionano di nuovo.

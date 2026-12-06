# 21 — Salvar solo il nome (senza IP e senza type)

Stato: **IN LAVORO**

## Richiesta (utente)

Salvare SOLO il nome (IP vuoto, Type = dash) dava l'errore
"Specify at least an IP address or a type." — **non deve succedere**: il nome
da solo si deve poter salvare.

## Analisi

Avahi non sa pubblicare un nome nudo (niente riga hosts senza IP, niente
.service senza type — verificato: nessuna feature di "alias hostname" nel
daemon, avahi/avahi#319 chiuso come duplicate). Quindi un entry **name-only**
= entry salvata nello stato (visibile in tabella), che non pubblica NIENTE fin
ché non gli si aggiunge IP e/o type. È un "segnaposto": si crea l'entry adesso,
si completa dopo.

## Cambiamenti

- Backend `validate_entry`: rimosso il vincolo "almeno uno di ip/type".
  Regole rimaste: name obbligatorio; type → port obbligatorio; port/txt
  senza type rifiutati (senza senso).
- Frontend: rimosso il pre-check "Specify at least an IP address or a type."
- Test: `save-nameonly` ora deve PASSARE + nessun file creato + list/remove ok.
- Docs: README / 03-MECHANICS aggiornati.

## Esito

- `validate_entry`: rimosso il vincolo "almeno uno di ip/type" — name-only
  salvato come segnaposto (nessun file generato, hosts intatto).
- main.js: rimosso il pre-check corrispondente (restano: name obbligatorio,
  port se type).
- Test: `save-nameonly-*` (save ok, nessun .service, hosts intatto, list con
  ip/type/port null, remove ok) — tutti i test passano.
- Release v24 pubblicata e verificata nel zip (niente più "Specify at least").
- Effetto collaterale della serie di push: il workflow rilasciava su OGNI push
  (anche solo docs) → v21-v23 vuoti. Fix in release.yml: skip se rispetto
  all'ultimo release tag non cambia package/ o units/ (verificato: il push
  della fix non ha creato un nuovo release).

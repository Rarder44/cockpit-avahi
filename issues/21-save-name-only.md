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

(da compilare)

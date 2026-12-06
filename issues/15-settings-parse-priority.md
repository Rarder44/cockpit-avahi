# 15 — Settings: riga attiva batte riga commentata nella lettura di avahi-daemon.conf

Data: 2026-12-06 — stato: COMPLETATO (test ok, pushato, release automatica)

## Problema (segnalato dall'utente)
Nel file /etc/avahi/avahi-daemon.conf: `enable-ipv4 = yes` e `enable-ipv6 = no`,
ma in pagina la tab Settings mostra entrambe le caselle spuntate.

## Causa
`parse_conf_bool` (backend.py) fa `for line in reversed(text.splitlines())` e
ritorna la PRIMA match dal basso — commentata o no. Il conf di avahi originale
lascia gli esempi `#enable-ipv4=yes` / `#enable-ipv6=yes` in fondo alla
sezione [server]; se l'utente aggiunge le righe attive sopra (senza cancellare
i commenti), il match dal basso e' quello commentato => valore sbagliato.
Riproduzione sandbox: conf con righe attive in alto + commenti standard in
basso → backend risponde `{"ipv4": true, "ipv6": true}` (ipv6 dovrebbe essere
false).
Il comment nel codice promette "riga attiva > riga commentata > default":
l'implementazione non lo faceva.

## Fix
`parse_conf_bool`: una passata, due categorie — ultima riga ATTIVA vince;
se non c'e' attiva, ultima riga commentata; altrimenti default (yes).
Test: tools/test_backend.py, caso "settings-priority" (attiva in alto,
commenti standard in basso → vince l'attiva).

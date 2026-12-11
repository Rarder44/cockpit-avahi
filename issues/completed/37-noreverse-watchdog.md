# Issue 37 — Publisher -R: riavvio automatico se il processo muore

## Problema (segnalato dall'utente, analisi statica)

Una entry no-reverse risolveva da giorni, poi ha smesso di risolvere
(ping/curl da macchina esterna: nome non risolto). Togliendo e riapplicando
la checkbox "No reverse" (save → `sync_publisher` → `systemctl restart`
della unit) è tornata a funzionare.

Causa strutturale trovata per analisi statica:

- `publish-noreverse.sh` (oneshot + RemainAfterExit=yes) lancia un
  `avahi-publish-address -R nome ip` in BACKGROUND per entry ed esce dopo
  2s. systemd considera la unit "active (exited)" per sempre.
- I processi `avahi-publish-address` sono client effimeri del daemon:
  possono morire per flap di rete, cambio IP, suspend, collisione post-
  startup, ecc. Quando muiono **nessuno li riavvia** (niente watchdog/timer).
  La UI mostra solo il warning "publisher not running".
- Corrisponde esattamente al sintomo: morto = morto fino a restart manuale.

Bug secondari:

1. `sync_publisher` confronta solo i NOMI del set no-reverse
   (`set(prev_nr)` vs `set(publisher_entries())`): se cambia solo l'IP di
   una entry -R la unit NON viene riavviata e resta pubblicato l'IP vecchio.
2. `publish-noreverse.sh`: nomi duplicati su righe diverse si
   sovrascrivono nella mappa `pids` (un wrapper orfano, doppio publish).

## Piano (fatto)

- `publish-noreverse.sh`: ogni entry gira in un loop wrapper
  `publish_loop` che rilancia `avahi-publish-address -R` se muore
  (RETRY_DELAY=5s, log nel journal a ogni retry). Il check dopo 2s
  verifica il wrapper. Lista `name|pid` invece della mappa per nome
  (fix duplicati).
- `backend.py sync_publisher`: confronto intera mappa {nome: ip} invece
  che solo i nomi (fix IP cambiato senza riavvio).
- Test: `tools/test_backend.py` (noreverse-save/list) + `bash -n`.

## Esito

- Fatto: loop wrapper in publish-noreverse.sh + retry log; sync_publisher
  confronta {nome: ip}; lista "nome|pid" nel publisher. `bash -n` ok,
  test_backend.py ok (noreverse-save, noreverse-list, noreverse-off...).
- Il trigger esatto che ha ucciso il processo quel giorno resta da
  verificare coi log (se il problema si ripresenta: script raccogli-log).
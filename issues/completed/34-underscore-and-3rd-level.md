# Issue 34 — Undo score nel nome/dominio (bug nostro) + dominio di 3° livello (NON un bug)

## Segnalazione dell'utente

1. I domini di terzo livello (es. `pippo.test.local`) "non funzionano".
2. Le entry con underscore spariscono dalla lista quando le salvo
   (modificando una entry vecchia aggiungendo un underscore).

## Diagnosi (verificata)

### 1) pippo.test.local — NON è un bug (né nostro, né di avahi)

- Il backend lo salva e lo elenca correttamente (sandbox:
  name=pippo, domain=test.local → hosts `IP pippo.test.local`, list ok).
  Attenzione: il campo Name NON accetta punti (per progetto: nome+dominio
  sono due campi separati) — se l'utente ha digitato il nome COMPLETO nel
  campo Name ottiene "Invalid name" ed è il comportamento voluto.
- avahi-daemon pubblica i nomi multi-label senza problemi:
  `avahi_server_add_address` valida con `avahi_is_valid_fqdn`
  (avahi-common/domain.c) = almeno 2 label, NESSUN limite, `_` è carattere
  lecito. Verificato sul sorgente avahi master.
- Il "non funziona" è il client: nss-mdns SENZA /etc/mdns.allow accetta
  solo nomi con ESATTAMENTE 2 label che finiscono in .local
  (verify_name_allowed, src/util.c: `ends_with(".local") &&
  label_count(name) == 2`). `pippo.test.local` = 3 label → scartato →
  fallback su DNS unicast → NXDOMAIN. Quindi su Linux `ping
  pippo.test.local` fallisce anche se la pubblicazione funziona.
  - Verifica lato server: `journalctl -u avahi-daemon` deve dire
    "Static host name \"pippo.test.local\" successfully established".
  - Verifica lato client: `avahi-resolve-host-name -4 pippo.test.local`
    (interroga mDNS direttamente, bypassa nss).
  - Per far funzionare ping/curl: sul client creare /etc/mdns.allow con
    `local.` dentro (o `*`).

### 2) Underscore — BUG NOSTRO, due regex in backend.py

Riproduzione in sandbox: `save {"name":"pip_po","ip":...}` → ok:true, riga
`IP pip_po.local` SCRITTA in hosts, ma `list` la salta → la entry
"sparisce" (per avahi è pubblicata comunque; nel file c'è ancora).

- `HOSTS_NAME_RE` (parse_hosts_file): le label ammettono solo
  `[A-Za-z0-9-]` → una riga hosts con `_` viene ignorata dal parse →
  entry invisibile in list (chi ha il type riappare dal .service ma SENZA
  ip; name-only sparisce del tutto).
- `DOMAIN_RE` (validate_entry): rifiuta `_` nel campo Domain con errore,
  anche se il campo Name lo ammette e avahi lo accetta. Incoerenza.

## Fix (da fare)

1. `HOSTS_NAME_RE`: aggiungere `_` alle label interne (prima char
   alfanumerica, come NAME_RE).
2. `DOMAIN_RE`: aggiungere `_` alle label (interna e finale) + aggiornare
   il messaggio d'errore.
3. test_backend.py 6i: `bad_domain` deve ora essere ACCETTATO; aggiungere
   un caso davvero invalido (es. spazio) e un round-trip name con
   underscore (save→list).
4. Docs: gotcha in 04-CONVENTIONS-GOTCHAS.md (regex parse vs save +
  finding nss-mdns 2 label).

## Stato — COMPLETATO

- [x] Diagnosi (sorgenti avahi + nss-mdns, riproduzione sandbox)
- [x] Fix regex + messaggi: `HOSTS_NAME_RE` e `DOMAIN_RE` accettano ora
      `_` (prima char alfanumerica), errore "Invalid domain" aggiornato.
- [x] Test: 6i `bad_domain` ora è un caso davvero invalido (`bad domain`
      con spazio) + nuovo caso 6i2 round-trip save→list→remove con nome e
      dominio con underscore. `python3 tools/test_backend.py`: TUTTO PASS.
- [x] Docs: gotcha in 04-CONVENTIONS-GOTCHAS.md (parse-vs-save regex +
      nss-mdns 2 label).

Nessuna modifica per il problema 1: il comportamento è corretto
(nome e dominio sono due campi; il punto nel campo Name resta rifiutato).
La "non funzionante" risoluzione lato client è spiegata nella sezione
Diagnosi e nel README non toccato — se l'utente vorrà, la nota nss-mdns
può finire nel README in un secondo issue.
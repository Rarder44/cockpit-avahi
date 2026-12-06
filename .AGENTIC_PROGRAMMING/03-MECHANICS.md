# Mechanics

## Flusso UI → backend
1. `main.js` fa `cockpit.spawn(["python3", BACKEND, CMD, JSON], {superuser:"require"})`.
   Prima chiamata come root apre la dialog polkit.
2. `backend.py` esegue UNA operazione e stampa UNA riga JSON su stdout
   (`{"ok":..., }`), exit code sempre 0 → la promise di spawn resolve sempre;
   i problemi (permesso negato, python mancante) arrivano come problem/reject
   della promise e vengono mostrati in alert.
3. `main.js` al close fa `JSON.parse(stdout)` e ri-renderizza.

## File di avahi
- Entry = **nome + (IP e/o type)** — il nome è la chiave UNICA (stesso nome
  salvato di nuovo = aggiornamento in place; issue 20). IP e type sono ENTRAMBI
  opzionali: un entry name-only è un segnaposto che non pubblica nulla finché
  non gli si aggiunge IP e/o type (avahi non sa pubblicare un nome nudo;
  issue 21).
- `.service` (`/etc/avahi/services/cockpit-avahi-<slug>.service`, solo prefix
  nostri; slug = nome COMPLETO name.domain, `<name>` nel file = nome corto) —
  esiste **solo se l'entry ha un type** — avahi non sa pubblicare un
  servizio senza type. Il daemon watcha questa dir con inotify (main.c) →
  hot reload senza restart.
- **`/etc/avahi/hosts`** — mappature statiche `name.domain → IP` (man
  avahi.hosts(5), formato riga `IP nome [nome...]`). Righe no­stre = ESATTO
  `"<ip> <name.domain>"` (da state, idempotente: riga cancellata a mano →
  ri-aggiunta). Le righe/commenti altrui nel file NON si toccano mai. SIGHUP
  → `reload_config()` → `static_hosts_load()` (main.c): `systemctl reload`
  ricarica anche i hosts, nessun restart.
- **Nome completo = name.domain** (issue 23): il campo Domain è
  user-editable (default `local`); è la chiave unica (upsert) e il nome
  pubblicato. Migrazione v24→v25 in `load_state` (entry senza `domain` →
  split alla prima punto, else domain=local) + DEDUP per nome completo
  (issue 24: v24 poteva avere "test" E "test.local" → entrambi migravano a
  test.local, righe duplicate in tabella; si fondono, primo valore
  non-nullo vince). LA TABELLA LEGGE LO STATO JSON, non il file hosts (che
  è generato dallo stato: le righe manuali in /etc/avahi/hosts non appaiono
  in UI; le righe nostre non più in stato vengono rimosse a ogni sync). Orphan: `rewrite_all_services`
  rimuove i `.service` nostri (prefix) non più nello stato — mai file altrui.
- **Errori publish visibili**: `list` legge `journalctl -u avahi-daemon
  --lines 2000` e riporta per nome l'ultima riga `Static host name X: ...`
  (es. "Local name collision" = nome già occupato in rete, avahi non
  pubblica; issue 22). UI: ⚠ con tooltip nella tabella.
- Stato source-of-truth: `/etc/avahi/cockpit-avahi.json` =
  `{"services":[{name, domain, ip|null, type|null, port|null, txt, file|null}]}`.
- Conf: `/etc/avahi/avahi-daemon.conf` [server] `use-ipv4=`/`use-ipv6=`
  (default implicito: yes). Modifica riga-per-riga, preserva il resto.
  - Chiavi: avahi moderno legge SOLO `use-ipvN` (verificato in
    avahi-daemon/main.c); `enable-ipvN` e' il nome legacy (< 0.7) ed e' FATAL
    sui daemon attuali (chiave sconosciuta → crash, NON ignorata). Se la
    chiave moderna c'e', vince SEMPRE su quella legacy, in qualsiasi ordine
    (come fa avahi). Solo se non c'e' nessuna `use-ipvN` si legge la legacy.
    (issue 17 — prima il backend usava solo i nomi legacy: read → default
    sempre true; write → righe che oggi FERMARONO avahi, issue 19.)
  - SINTASSI ESATTA (issue 19, da avahi-daemon/ini-file-parser.c): trim solo
    " \t" a SINISTRA; chiave = fino al primo '=' SENZA trim → `use-ipv6 = no`
    (spazio prima di '=') NON e' una chiave valida e avahi MUORE
    ("Invalid configuration key", exit 255). Forma corretta: `use-ipv6=no`
    senza spazi. Valore: is_yes = primo carattere in y/Y/1/t/T.
  - Lettura (parse_conf_bool + _avahi_bool): stessa semantica del daemon —
    scansione top-down, ultima riga ATTIVA vince, commenti ignorati, default
    yes. Righe "rotte" (con spazi) contano come assenti (per avahi uccidono il
    daemon). Gli esempi commentati stock (`#use-ipvN=yes` in fondo) non
    contano mai (issue 15/17/19).
  - Scrittura (set_conf_bool): SEMPRE la forma pulita `use-ipvN=yes/no`
    (mai spazi); sostituisce la prima riga trovata (anche rotta o legacy —
    self-heal), ripulisce le righe duplicate rotte; se non c'e', appende in
    [server]. Non tocca i commenti.

## Restore
- DUE livelli (issue 18 — mai chiamare systemctl DENTRO l'avvio di avahi stesso):
  - `restore-files.sh` → `backend.py restore-files`: SOLO riscrittura file dallo
    stato, zero systemctl. Usato come ExecStartPost drop-in di avahi-daemon
    (ogni (ri)start di avahi via systemd). Prima (v17 e prima) l'ExecStartPost
    era `restore.sh` completo → `ensure_avahi` → `systemctl` sullo stesso unit
    ancora in "activating" → ri-entrata systemd, restart fallito, avahi fermo.
  - `restore.sh` → `backend.py restore`: riscrive i file + `ensure_avahi`
    (reload/restart se attivo, start se spento; best effort). Usato dall'unit
    oneshot al boot (After=avahi-daemon) e da install.sh.

## Auto-update
- Versione installata = costante `VERSION` in backend.py, iniettata nello zip
  da `tools/generate_install.sh -V N` (il sorgente resta "dev").
  install.sh (installer puro) porta VERSION/REPO per scaricare lo zip della
  stessa release: `.../releases/download/vN/cockpit-avahi-vN.zip`.
- `update-check`: GET `api.github.com/repos/<UPDATE_REPO>/releases/latest`
  (urllib stdlib, timeout 30s; override env solo per test:
  AVAHI_COCKPIT_UPDATE_API/REPO/VERSION). Errore rete = ok:true +
  update_available:false (niente banner, nessun allarme). Confronto:
  `latest > int(installed)`; installed non numerico ("dev") => disponibile
  se esiste un release.
- `update`: scarica l'asset `install.sh` (browser_download_url) in
  /tmp/cockpit-avahi-update-<pid>.sh e lo esegue con bash (timeout 300s).
  L'installer sovrascrive i file della pagina: sicuro anche se il backend in
  esecuzione è proprio quel file (python l'ha già letto; rewrite su inode
  attivo ok su Linux). Restituisce coda dell'output + version letta a disco.
- UI: `checkUpdate()` all'apertura (silenziosa, mai bloccante); banner
  `.update-banner` con **Installa** (api "update") e **Più tardi**.
- Pipeline: `.github/workflows/release.yml` su push a main:
  ultimo release + 1 => `generate_install.sh -V N -R $GITHUB_REPOSITORY` =>
  `gh release create vN dist/install.sh dist/cockpit-avahi-vN.zip`.
  Se rispetto all'ultimo release tag non cambia NIENTE in `package/` o
  `units/` (commit solo docs/issues), il workflow salta il release (niente
  release vuoti — v21-v23 erano nati cosi').

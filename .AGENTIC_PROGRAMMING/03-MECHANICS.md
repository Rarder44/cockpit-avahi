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
- **Source of truth = i FILE avahi** (issue 25, da v26):
  - `/etc/avahi/hosts` = i nomi→IP (riga `IP nome`, avahi.hosts(5); il
    reader tollera anche `nome IP` e più nomi per riga).
  - `/etc/avahi/services/cockpit-avahi-<slug>.service` = type/port/txt
    (solo prefix nostri; slug = nome COMPLETO name.domain; `<name>` nel
    file = nome COMPLETO — pre-v25 faceva già così; i file della v25 con
    `<name>` corto vengono ricostruiti dal filename alla lettura, finché
    non ri-salvati). Esiste solo se l'entry ha un type.
  `list` = UNION dei due (join per nome completo, ordine: righe hosts poi
  .service). Cosa c'è nei file = cosa si vede in tabella = cosa pubblica
  avahi: niente stato parallelo, niente migrazioni, niente dedup.
  `/etc/avahi/cockpit-avahi.json` (stato delle versioni ≤v25) NON viene
  più letto né scritto: i file esistenti restano lì, ignoti e innocui.
  Le righe altrui in hosts restano intatte (e VEDUTE: sono entry legittime
  per avahi); i .service altrui (senza prefix) non sono MAI né toccati né
  mostrati. Entry name-only: rifiutati al save ("at least an IP address or
  a type") — senza IP né type non c'è nulla da scrivere su disco.
  (Il "segnaposto" delle versioni ≤v25 viveva solo nello stato json, issue
  21; il modello file lo rende impossibile.)
- `save` = upsert: riga hosts per nome (vecchia riga con quel nome via,
  nuova `IP nome` in fondo, solo se IP) + .service scritto/rimosso. `remove`
  = rimuove riga + file (idempotente).
  **Rename (issue 31)**: `save` accetta `old` (chiave vecchia completa);
  se diversa da `full`, PRIMA delle scritture nuove fa `remove_service(old)`
  + `write_hosts_line(old, None)`. L'ordine conta: `slug(old)` può coincidere
  con `slug(full)` (es. `a-b.local` → `a.b.local`, stesso file .service) e un
  cleanup AFTER cancellerebbe il file appena scritto. Il daemon watcha services/ con
  inotify e SIGHUP → `static_hosts_load()` (main.c): reload basta, nessun
  restart.
- **Errori publish visibili**: `list` legge `journalctl -u avahi-daemon
  --lines 2000` e riporta per nome l'ultima riga `Static host name X: ...`
  (es. "Local name collision" = nome già occupato in rete, avahi non
  pubblica; issue 22). UI: ⚠ con tooltip nella tabella.
- **No reverse (issue 26/28)**: entry con checkbox "No reverse" (es.
  più nomi per lo stesso IP, che altrimenti collidono sul PTR inverso
  del hostname della macchina) NON sono pubblicati dal daemon: la riga hosts
  si scrive comunque (files = state) come COMMENTO COMPLETO
  `#cockpit-avahi-noreverse IP nome` → il daemon la ignora del tutto
  (commento), la leggiamo noi per il publisher. La pubblica invece la unit
  `cockpit-avahi-noreverse` (oneshot, RemainAfterExit, **PartOf=
  avahi-daemon**: al boot dopo il daemon, stop/restart propagati) che
  esegue `publish-noreverse.sh`: per riga marcata un **loop wrapper** in
  BACKGROUND (`publish_loop`) che lancia `avahi-publish-address -R <nome>
  <ip>` e lo **rilancia se muore** (RETRY_DELAY=5s, log "exited, retrying"
  nel journal; issue 37 — prima il processo morto restava morto fino al
  restart manuale della unit). I wrapper vivono nel cgroup della unit,
  muoiono al suo stop. `save`/`remove` riavviano la unit se il set
  no-reverse cambia (`sync_publisher`): il confronto è sulla mappa
  completa {nome: ip}, non sui soli nomi (issue 37: cambiando solo l'IP
  la unit va riavviata comunque). `list` per le entry -R NON
  mostra le collisioni del daemon (sono ATTESE: il daemon perde sempre
  sul nome) ma l'errore dal journal della unit (collision/FAILED — le righe
  "exited, retrying" del wrapper NON matchano questo filtro) o
  "publisher not running" se il processo `avahi-publish-address -R` (cmdline
  esatta, pgrep -fx) non gira. UI: badge "-R" nella riga della tabella +
  pallino di stato accanto (issue 38): campo `pub_alive` di `list`
  (true/false dal pgrep, null se non -R o senza IP) → `.dot.ok` verde /
  `.dot.ko` rosso; aggiornato a ogni refresh/caricamento pagina.
- Conf: `/etc/avahi/avahi-daemon.conf` [server] `use-ipv4=`/`use-ipv6=`
  (default implicito: yes). Modifica riga-per-riga, preserva il resto.
  - [publish] `enable-wide-area=` (default implicito: NO, issue 27 —
    abilita la pubblicazione in domini wide area, non solo .local):
    stesso modello — lettura `parse_wide_area` (ultima riga attiva vince),
    scrittura `set_conf_wide_area` (forma pulita senza spazi in [publish]).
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
- Issue 25: i file SONO lo stato → `restore`/`restore-files` NON riscrivono
  più nulla. Restano DUE comandi (issue 18 — mai chiamare systemctl DENTRO
  l'avvio di avahi stesso):
  - `restore-files` (ExecStartPost drop-in di avahi-daemon, ogni (ri)start
    via systemd): no-op puro, zero systemctl (ri-entrare systemctl sullo
    stesso unit in "activating" = restart fallito, issue 17/18).
  - `restore` (unit oneshot al boot After=avahi-daemon + install.sh):
    no-op file + `ensure_avahi` (reload/restart se attivo, start se
    spento; best effort).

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

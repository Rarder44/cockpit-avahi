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
- Servizi: `/etc/avahi/services/cockpit-avahi-<slug>.service` (solo prefix nostri).
  Il daemon watcha questa dir con inotify (avahi-daemon/main.c) → modifica di
  file = hot reload, senza restart.
- Stato source-of-truth: `/etc/avahi/cockpit-avahi.json` =
  `{"services":[{name,type,port,txt,file}]}`.
- Conf: `/etc/avahi/avahi-daemon.conf` [server] `use-ipv4=`/`use-ipv6=`
  (default implicito: yes). Modifica riga-per-riga, preserva il resto.
  - Chiavi: avahi moderno legge SOLO `use-ipvN` (verificato in
    avahi-daemon/main.c); `enable-ipvN` e' il nome legacy (< 0.7), ignorato dai
    daemon attuali. Se la chiave moderna c'e', vince SEMPRE su quella legacy,
    in qualsiasi ordine (come fa avahi). Solo se non c'e' nessuna `use-ipvN`
    si legge la legacy. (issue 17 — prima il backend usava solo i nomi legacy:
    read → default sempre true; write → righe ininfluenti per avahi.)
  - Lettura (parse_conf_bool): stessa semantica del daemon — scansione
    top-down, ultima riga ATTIVA vince, commenti ignorati, default yes.
    Gli esempi commentati stock (`#use-ipvN=yes` in fondo) non contano mai
    (issue 15/17).
  - Scrittura (set_conf_bool): sostituisce la prima riga attiva esistente
    (moderna prima di legacy, chiave preservata); se non c'e', appende
    `use-ipvN` in [server]. Non tocca i commenti.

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

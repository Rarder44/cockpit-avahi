# cockpit-avahi — Overview

Cockpit addon (package) per gestire **avahi-daemon** (mDNS/DNS-SD) dal web.

## Cosa fa

- Pagina **mDNS**: elenco/creazione/eliminazione di servizi mDNS (type, name,
  port, TXT records) pubblicati da avahi. Il form ha un CAMPO UNICO per il
  nome con suffisso fisso non editabile ".local" (issue 35): l'utente scrive
  solo la parte variabile (anche multi-label, es. test.a.b) e il nome
  completo pubblicato è sempre `<campo>.local`. I file avahi sono lo stato
  (issue 25): la tabella è il parse di `/etc/avahi/hosts` (righe `IP nome`) +
  dei file XML `/etc/avahi/services/cockpit-avahi-<slug>.service` (type/port/TXT).
- Pagina **Settings**: `enable-ipv4` / `enable-ipv6` in
  `/etc/avahi/avahi-daemon.conf` (sezione `[server]`), con restart di avahi.
- **Auto-update**: all'apertura della pagina il backend confronta la versione
  installata (costante `VERSION` in backend.py) con l'ultimo GitHub Release del
  repo (`releases/latest`). Se c'è di più recente: banner con pulsante
  **Installa**, che scarica l'asset `install.sh` del release ed esegue
  l'aggiornamento in place.
- **Pipeline di rilascio**: ogni push su `main` (`.github/workflows/release.yml`)
  pubblica un release `vN` (N = ultimo tag + 1) con due asset: `install.sh`
  (installer puro, stabile: cambia solo la riga VERSION) e
  `cockpit-avahi-vN.zip` (tutti i file installabili, in chiaro, con
  backend.py iniettato) — generati da `tools/generate_install.sh -V N -R owner/repo`.
  La versione "vecchia" è sempre l'ultimo tag: niente file VERSION nel repo,
  niente commit da CI.

## Architettura (verificata sui fonti cockpit/avahi)

```
package/
  manifest.json   -> registro del package (menu "mDNS (Avahi)", order 35)
  index.html      -> pagina cockpit (2 tab: mDNS, settings)
  main.js         -> vanilla JS, chiama il backend con cockpit.spawn(superuser)
  style.css       -> stile pagina
  icon.svg        -> icona menu
  backend.py      -> CLI python3 one-shot: list/save/remove/settings/
                     set-settings/restore/update-check/update;
                     output = 1 riga JSON {"ok":...}
  restore.sh      -> exec python3 backend.py restore (chiamato dai unit)
units/
  cockpit-avahi-restore.service  -> oneshot, WantedBy=multi-user, After=avahi-daemon
  avahi-daemon.service.d/cockpit-avahi.conf -> drop-in ExecStartPost=restore.sh
install.sh  -> generato in dist/, installer PURO (scarica lo zip della stessa
               release da GitHub e lo installa): per release cambia solo VERSION
cockpit-avahi-vN.zip -> i file installabili (package/*, units/*), entry come nel repo
```

- La UI chiama il backend così: `cockpit.spawn(["python3",
  "/usr/local/share/cockpit/cockpit-avahi/backend.py", CMD, JSON(args)],
  {superuser:"require"})` — una invocazione per operazione, stdout = 1 riga
  JSON `{"ok":true,...}` o `{"ok":false,"error":"..."}` (exit code sempre 0,
  l'errore è nei dati).
- I file `.service` sono in `/etc/avahi/services/` (directory canonica, watchata
  via inotify dal daemon -> hot reload senza restart). Il restore service
  (ExecStartPost drop-in + unit al boot) riscrive idempotentemente tutti i
  nostri file e fa `systemctl reload avahi-daemon` se il daemon è attivo.

## Install

`curl -fsSL <link>/install.sh | sudo bash` -> install.sh scarica
`cockpit-avahi-vN.zip` della STESSA release (N iniettato nello script) da
GitHub, lo estrae (python3 -m zipfile, fallback unzip) e copia `package/` in
`/usr/local/share/cockpit/cockpit-avahi/` + unit + drop-in + daemon-reload.
Serve internet al momento dell'installazione. La pagina si apre in
`https://localhost:9090/cockpit-avahi/` (menu System > mDNS (Avahi)).
`install.sh uninstall` rimuove tutto (nessun download). Installazione manuale:
README sezione "Manual install" (stesso zip, cp/chmod a mano).

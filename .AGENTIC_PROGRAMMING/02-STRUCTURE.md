# Structure

Repo GitHub: https://github.com/Rarder44/cockpit-avahi · Token auth: `.creds/github_token` (gitignorato).

| File | Ruolo |
|---|---|
| `package/manifest.json` | Manifest package cockpit (menu, requires, CSP) |
| `package/index.html` | Pagina cockpit: carica base1/cockpit.js + main.js (stili/font autocontenuti, issue 16) |
| `package/main.js` | UI vanilla JS: 2 tab, chiama backend via cockpit.spawn, render table/form, banner auto-update. Per riga: edit (icona penna, form precompilato, name/domain modificabili = rename con 'old', issue 29/31) + remove (icona cestino). Header: in alto a destra link icona GitHub (octicon mark-github) verso il repo, target _blank (issue 36). Form: campo unico name + suffisso fisso non editabile ".local" (issue 35): la UI manda name=<parte inserita>, domain="local", e toglie un eventuale ".local" digitato dall'utente. Blocco tema in cima (issue 32): replica di cockpit-dark-theme.ts, classe pf-v6-theme-dark su <html> |
| `package/style.css` | Stili pagina (tab, form, alert) + @font-face font Red Hat (issue 16) |
| `package/fonts/*.woff2` | Font RedHatText/RedHatDisplay (Regular/Medium/Bold), gli stessi di cockpit (da @patternfly/patternfly); necessari perché base1/cockpit.css non esiste piu' nei cockpit recenti (issue 16) |
| `package/fonts/OFL.txt` | Licenza SIL OFL 1.1 dei font (repo ufficiale RedHatOfficial/RedHatFont); NON copiato dall'installer (è documentazione, non file da installare) |
| `package/icon.svg` | Icona menu |
| `package/backend.py` | CLI python3 one-shot (stdlib only): comandi list, save, remove, settings, set-settings, restore, restore-files, update-check, update; 1 riga JSON su stdout. Costanti VERSION/UPDATE_REPO iniettate dal generatore |
| `package/restore.sh` | Wrapper: `exec python3 .../backend.py restore` (file + ensure_avahi; unit di boot e install.sh) |
| `package/restore-files.sh` | Wrapper: `exec python3 .../backend.py restore-files` (SOLO file, no systemctl; ExecStartPost di avahi-daemon — issue 18) |
| `units/cockpit-avahi-restore.service` | Oneshot restore, al boot dopo avahi |
| `units/cockpit-avahi-noreverse.service` | Oneshot RemainAfterExit, **PartOf=avahi-daemon**: avvia publish-noreverse.sh dopo il daemon e segue i suoi stop/restart (issue 28) |
| `package/publish-noreverse.sh` | Publisher no-reverse: legge le righe marcate `#cockpit-avahi-noreverse` in /etc/avahi/hosts e per riga lancia in background un loop wrapper (`publish_loop`, issue 37) che tiene vivo `avahi-publish-address -R nome ip` e lo rilancia se muore (RETRY_DELAY=5s); dopo 2s loggia OK/FAILED per wrapper; exit sempre 0 (best effort, errori nel journal) |
| `units/avahi-daemon.service.d/cockpit-avahi.conf` | Drop-in: ExecStartPost = restore-files.sh |
| `dist/install.sh` | Installer PURO (stabile tra release: cambia solo la riga VERSION/REPO): scarica lo zip della stessa release da GitHub e lo installa. Generato da tools/generate_install.sh |
| `dist/cockpit-avahi-v<ver>.zip` | Tutti i file installabili (package/*, units/*) con backend.py iniettato; anche per l'installazione manuale (README). Generato da tools/generate_install.sh |
| `tools/generate_install.sh` | Genera dist/install.sh + dist/cockpit-avahi-v<ver>.zip (staging + iniezione VERSION/UPDATE_REPO in backend.py + python3 -m zipfile). Opzioni `-V <ver>` e `-R <owner/repo>` |
| `.github/workflows/release.yml` | Su push su main: bump versione (ultimo RELEASE +1, da `gh api` autenticato con retry 3 + guard), rigenera install.sh + zip con -V/-R, pubblica GitHub Release con entrambi gli asset |
| `tools/test_backend.py` | Test piccolo di backend.py (save/list/remove/set-settings/restore/restore-files/update-check/update) su sandbox locale |
| `tools/test_theme.js` | Test del blocco tema di main.js (issue 32): estrae l'IIFE e la gira in vm con stub di DOM: auto/esplicito × sistema, eventi storage/cockpit-style/mq-change |
| `tools/test_install.sh` | Verifica: contenuto zip byte-identico a package/ + units/ (backend.py iniettato), install.sh stabile tra versioni (differenza solo VERSION/REPO), sintassi ok |
| `tools/dns_probe.py` | Sonde un server DNS (default 169.254.1.1 = proxy podman) e stampa risposte A/PTR con TTL: serve a diagnosticare cosa risponde il router su nomi mDNS (issue 34). `--names n1 n2 --count N --interval S` |
| `tools/gh_secret.py` | Imposta il secret Actions `CI_PAT` (cifra con pynacl `crypto_box_seal` + base64; usare venv /tmp/ghsec_venv con pynacl; key_id come STRINGA) |
| `README.md` | Uso + installazione |
| `issues/` | Workflow task |

## Note

- `dist/install.sh` e lo zip non si editano a mano: `bash tools/generate_install.sh` li rigenera.
- backend.py è l'unico posto che tocca i file di avahi: tutto il resto lo chiama.
- `tools/generate_install.sh` ha un baco evitato: la funzione `install()` ombreggia il builtin `install` di bash (ricorsione infinita); per questo si chiamano `do_install`/`do_uninstall`.

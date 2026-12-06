# Structure

Repo GitHub: https://github.com/Rarder44/cockpit-avahi · Token auth: `.creds/github_token` (gitignorato).

| File | Ruolo |
|---|---|
| `package/manifest.json` | Manifest package cockpit (menu, requires, CSP) |
| `package/index.html` | Pagina cockpit: carica base1/cockpit.js + main.js |
| `package/main.js` | UI vanilla JS: 2 tab, chiama backend via cockpit.spawn, render table/form, banner auto-update |
| `package/style.css` | Stili pagina (tab, form, alert) |
| `package/icon.svg` | Icona menu |
| `package/backend.py` | CLI python3 one-shot (stdlib only): comandi list, save, remove, settings, set-settings, restore, update-check, update; 1 riga JSON su stdout. Costanti VERSION/UPDATE_REPO iniettate dal generatore |
| `package/restore.sh` | Wrapper: `exec python3 .../backend.py restore` (chiamato da ExecStartPost e dall'unit) |
| `units/cockpit-avahi-restore.service` | Oneshot restore, al boot dopo avahi |
| `units/avahi-daemon.service.d/cockpit-avahi.conf` | Drop-in: ExecStartPost del restore |
| `dist/install.sh` | Installer generico self-contained (file embedded in base64), generato da tools/generate_install.sh |
| `tools/generate_install.sh` | Genera dist/install.sh embeddando package/ + units/ in base64. Opzioni `-V <ver>` e `-R <owner/repo>` (iniezione versione/repo) |
| `.github/workflows/release.yml` | Su push su main: bump versione (ultimo tag+1), rigenera install.sh con -V/-R, pubblica GitHub Release con install.sh come asset |
| `tools/test_backend.py` | Test piccolo di backend.py (save/list/remove/set-settings/restore/update-check/update) su sandbox locale |
| `tools/test_install.sh` | Verifica che i file decodificati da dist/install.sh siano identici a package/ + units/ |
| `tools/gh_secret.py` | Imposta il secret Actions `CI_PAT` (cifra con pynacl `crypto_box_seal` + base64; usare venv /tmp/ghsec_venv con pynacl; key_id come STRINGA) |
| `README.md` | Uso + installazione |
| `issues/` | Workflow task |

## Note

- `dist/install.sh` non si edita a mano: `bash tools/generate_install.sh` lo rigenera.
- backend.py è l'unico posto che tocca i file di avahi: tutto il resto lo chiama.
- `tools/generate_install.sh` ha un baco evitato: la funzione `install()` ombreggia il builtin `install` di bash (ricorsione infinita); per questo si chiamano `do_install`/`do_uninstall`.

# Run & Test

## Run locale (dev)
Il backend si testa senza toccare il sistema reale:
```
python3 tools/test_backend.py          # test sandbox, nessun systemd
```
I test usano env override (AVAHI_COCKPIT_HOSTS / _SERVICES_DIR / _CONF /
_NO_SYSTEMCTL) puntando a una dir temporanea.

## Test dopo una modifica
| Modifica | Test |
|---|---|
| backend.py | `python3 tools/test_backend.py` |
| no-reverse (marker/publisher, issue 28/37) | `python3 tools/test_backend.py` (blocco 9b) + su VM: `systemctl status cockpit-avahi-noreverse` e `avahi-resolve -n <nome>`; riavvio automatico del processo -R se muore: `journalctl -u cockpit-avahi-noreverse` deve mostrare "exited (rc=N), retrying" e poi di nuovo la pubblicazione (issue 37) |
| main.js / index.html / manifest | `node --check package/main.js` (solo sintassi) + `node tools/test_theme.js` se tocca il blocco tema (issue 32) + aprire https://localhost:9090/cockpit-avahi/ su una VM con cockpit (niente test DOM) |
| units / install | su VM: `bash dist/install.sh` poi `systemctl status cockpit-avahi-restore` e `systemctl status cockpit-avahi-noreverse`. Attenzione: install.sh scarica lo zip da GitHub (`.../vN/cockpit-avahi-vN.zip`), quindi per test locali generare con `-V <versione già pubblicata>`; l'installazione di una versione nuova di testa si fa dalla release appena pubblicata |
| workflow release.yml | `bash tools/test_release_skip.sh` (specchia lo step Bump: LAST da API + fetch tag + skip; richiede rete/gh autenticato). La vera verifica è il run CI stesso: deve stampare `Pubblico vN (precedente: N-1)` con N coerente |

## Smoke manuale su VM
```
systemctl is-active avahi-daemon
avahi-browse _http._tcp -a          # i servizi pubblicati devono apparire
systemctl restart avahi-daemon && avahi-browse _http._tcp -a   # dopo il restore
# no-reverse (issue 28): la unit segue il daemon, i processi -R sono vivi
systemctl status cockpit-avahi-noreverse
journalctl -u cockpit-avahi-noreverse --lines 20   # OK/FAILED per entry
pgrep -af 'avahi-publish-address -R'
```

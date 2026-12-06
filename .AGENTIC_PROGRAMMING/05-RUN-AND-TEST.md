# Run & Test

## Run locale (dev)
Il backend si testa senza toccare il sistema reale:
```
python3 tools/test_backend.py          # test sandbox, nessun systemd
```
I test usano env override (AVAHI_COCKPIT_STATE / _SERVICES_DIR / _CONF /
_NO_SYSTEMCTL) puntando a una dir temporanea.

## Test dopo una modifica
| Modifica | Test |
|---|---|
| backend.py | `python3 tools/test_backend.py` |
| main.js / index.html / manifest | aprire https://localhost:9090/cockpit-avahi/ su una VM con cockpit (niente test automatico) |
| units / install | su VM: `bash dist/install.sh` poi `systemctl status cockpit-avahi-restore`. Attenzione: install.sh scarica lo zip da GitHub (`.../vN/cockpit-avahi-vN.zip`), quindi per test locali generare con `-V <versione già pubblicata>`; l'installazione di una versione nuova di testa si fa dalla release appena pubblicata |

## Smoke manuale su VM
```
systemctl is-active avahi-daemon
avahi-browse _http._tcp -a          # i servizi pubblicati devono apparire
systemctl restart avahi-daemon && avahi-browse _http._tcp -a   # dopo il restore
```

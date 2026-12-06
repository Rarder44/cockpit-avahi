# 01 — backend.py: CLI JSON per avahi (servizi + settings + restore)

## Stato: DONE

## Cosa fa
`package/backend.py` — CLI python3 (solo stdlib), una invocazione = un'operazione,
output = 1 riga JSON `{"ok": true/false, ...}` (exit 0; l'errore è nei dati).

Comandi:
- `list` → servizi dallo stato JSON + stato di avahi (running/enabled)
- `save` `{name,type,port,txt[]}` → valida, scrive `/etc/avahi/services/cockpit-avahi-<slug>.service`, aggiorna stato
- `remove` `{name}` → rimuove file + stato
- `settings` → legge `enable-ipv4/6` da `/etc/avahi/avahi-daemon.conf` (default: yes)
- `set-settings` `{ipv4,ipv6}` → riscrive le 2 righe nel conf (preserva il resto), restart avahi se attivo
- `restore` → riscrive idempotentemente tutti i file dallo stato, start/reload avahi best-effort

Percorsi overrideabili via env (per i test): `AVAHI_COCKPIT_STATE`,
`AVAHI_COCKPIT_SERVICES_DIR`, `AVAHI_COCKPIT_CONF`, `AVAHI_COCKPIT_NO_SYSTEMCTL=1`.

## Note post-completamento
- Validazione: name `^[A-Za-z0-9._-]{1,63}$`, type `^_[a-z0-9-]+\._(tcp|udp)$`,
  port 1-65535, (type,name) univoco.
- I file .service sono watchati da inotify da avahi → hot reload, nessun restart
  necessario per i singoli servizi (verificato in avahi-daemon/main.c).
- set-settings fa `systemctl restart avahi-daemon` se attivo (serve per ipv4/6).
- Test: tools/test_backend.py (sandbox, NO_SYSTEMCTL) — tutti verdi.

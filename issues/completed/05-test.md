# 05 — test

## Cosa fa
- `tools/test_backend.py`: test in sandbox (dir temporaneo +
  AVAHI_COCKPIT_* env override + NO_SYSTEMCTL) — script semplice, senza framework,
  ogni test copre UNA cosa. Esegue: round-trip save/list, duplicate rejection,
  type validation, remove, settings default, set-settings rewrite, restore
  rewrite di file cancellato.

Regola: dopo un cambiamento si esegue SOLO questo script (o la parte toccata).

---
## DONE (2025)

Risolto:
- `tools/test_backend.py`: tutti i test verdi (save/list/remove/validation/
  set-settings/restore round-trip, con AVAHI_COCKPIT_* in /tmp).
- `tools/test_install.sh`: verifica che i file base64 embeddati in
  `dist/install.sh` decodificati siano byte-identici a package/ + units/
  (9/9 OK).
- Dry-run completo di `dist/install.sh install` e `uninstall` su prefix
  temporaneo: installa 7 file in share/cockpit/cockpit-avahi/, uninstall
  lascia 0 residui.

Lasciato (verifica manuale sulla macchina target, non eseguibile qui):
- `systemctl status cockpit-avahi-restore` dopo un riavvio di avahi.
- Pagina `https://localhost:9090/cockpit-avahi/` con cockpit reale.
- `avahi-browse _http._tcp` dopo un save dalla UI.

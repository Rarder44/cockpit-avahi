# 03 — unit systemd: restore + drop-in ExecStartPost

## Cosa fa
- `units/cockpit-avahi-restore.service`: oneshot, `After=avahi-daemon.service`
  (senza Wants: se avahi non è abilitato non si tira), WantedBy=multi-user.
- `units/avahi-daemon.service.d/cockpit-avahi.conf`: drop-in con
  `ExecStartPost=/usr/local/share/cockpit/cockpit-avahi/restore.sh`
  → ogni volta che systemd (ri)avvia avahi, i nostri .service vengono riscritti.
- `package/restore.sh`: `exec python3 .../backend.py restore`.

Coperti: boot (unit multi-user), riavvio di avahi via systemd (drop-in).
Riavvio manuale del processo avahi senza systemd NON è coperto (accettabile).

#!/bin/sh
# cockpit-avahi restore-files: riscrive i .service avahi dallo stato.
# Chiamato da systemd come ExecStartPost di avahi-daemon.service.
# NON tocca systemctl (siamo dentro l'avvio di avahi stesso — issue 18).
# Deve sempre terminare con exit 0.
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH
exec python3 /usr/local/share/cockpit/cockpit-avahi/backend.py restore-files

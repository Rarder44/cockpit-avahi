#!/bin/sh
# cockpit-avahi restore: riscrive i .service avahi dallo stato e riattiva avahi.
# Chiamato dalla unit di boot cockpit-avahi-restore e da install.sh.
# (L'ExecStartPost di avahi usa restore-files.sh, senza systemctl — issue 18.)
# Deve sempre terminare con exit 0 (systemd non deve bloccarsi qui).
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH
exec python3 /usr/local/share/cockpit/cockpit-avahi/backend.py restore

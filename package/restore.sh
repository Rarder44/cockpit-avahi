#!/bin/sh
# cockpit-avahi restore: riscrive i .service avahi dallo stato e riattiva avahi.
# Chiamato da systemd (ExecStartPost di avahi e unit di boot) e da install.sh.
# Deve sempre terminare con exit 0 (systemd non deve bloccarsi qui).
exec python3 /usr/local/share/cockpit/cockpit-avahi/backend.py restore

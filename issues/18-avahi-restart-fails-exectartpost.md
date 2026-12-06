# 18 — Restart avahi fallisce: ExecStartPost ri-entra in systemctl

Stato: in lavorazione
Data: 2026-03

## Problema
Sulla VM, dopo "Save" in Settings:
`avahi: restart failed: Job for avahi-daemon.service failed because the control
process exited with error code.` → avahi resta FERM0 (il restart lo aveva
fermato). Da notare: finché il drop-in è quello vecchio, OGNI `systemctl
restart avahi-daemon` fallisce → la VM è bloccata finché non si rimuove il
drop-in o si installa il fix.

## Analisi
Il drop-in `avahi-daemon.service.d/cockpit-avahi.conf` (nostro, installato da
install.sh) mette:
  ExecStartPost=/usr/local/share/cockpit/cockpit-avahi/restore.sh
e `restore.sh` → `backend.py restore`, che alla fine chiama
`ensure_avahi()` → **`systemctl start/restart avahi-daemon` DA DENTRO il
proprio avvio di avahi-daemon** (il servizio è ancora in stato "activating").
Ri-entrata systemd: job sullo stesso unit che sta ancora partendo →
deadlock/ciclo (timeout 90s) o fallita. È un baco di DESIGN: uno script di
avvio di un servizio non deve mai toccare quel servizio con systemctl.

Nota: il messaggio systemd "control process exited" è generico (copre anche il
fallimento del main process); la conferma esatta è nel journal
(`journalctl -xeu avahi-daemon.service`). Un'altra causa possibile del
non-zero exit: `python3` non trovato nella PATH di systemd (exit 127).

## Cosa si fa
1. Nuovo comando backend `restore-files`: riscrive i .service dallo stato
   (idempotente) MA senza ensure_avahi/systemctl — per l'ExecStartPost di avahi.
2. Nuovo `restore-files.sh` (wrapper, come restore.sh) → `backend.py restore-files`.
3. Drop-in: `ExecStartPost=.../restore-files.sh` (niente systemctl dentro avahi).
   Il restore COMPLETO (con ensure_avahi) resta per: install.sh, unit di boot
   `cockpit-avahi-restore.service`, comando manuale.
4. `restore.sh`: PATH esplicito prima di exec (evita 127 se systemd ha PATH
   restritta).
5. generate_install.sh: restore-files.sh in files[] + do_install (copia + chmod).
   test_install.sh: liste aggiornate (14 file).
6. test_backend.py: test restore-files (riscrive file, no systemctl — in
   sandbox NO_SYSTEMCTL=1: si verifica almeno file+stato).

## Recovery immediato sulla VM (PRIMA di installare v18)
```
sudo systemctl reset-failed avahi-daemon
sudo mv /etc/systemd/system/avahi-daemon.service.d/cockpit-avahi.conf /tmp/
sudo systemctl daemon-reload
sudo systemctl start avahi-daemon
```
Poi installare v18 dalla pagina (ricopia il drop-in corretto) e
`sudo systemctl daemon-reload && sudo systemctl restart avahi-daemon`.

## Come è stato risolto
(da compilare)

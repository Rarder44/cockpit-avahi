# 28 — No-reverse: checkbox "no reverse" + service publish -R (segue avahi-daemon)

Decisione dell'utente (prosegue issue 26, opzione C): nella form "Add service"
una checkbox **No reverse**. Entry normali → /etc/avahi/hosts come oggi.
Entry con flag → pubblicati con `avahi-publish-address -R` (no PTR, no check
collisione inversa) da UN NUOVO SERVICE legato ad avahi-daemon, così più nomi
sullo stesso IP non collidono sul PTR del hostname.

## Design (deciso e già verificato)

**Dati (files are the state, non cambia):** tutte le entry restano una riga
l'una in /etc/avahi/hosts; quelle no-reverse come COMMENTO COMPLETO:
`#cockpit-avahi-noreverse IP nome`. IMPORTANTE: il marker NON può stare
inline (`IP nome #marker`): avahi stripa il `#...` (static-hosts.c,
`s[strcspn(s,"#\r\n")] = 0`) e lascerebbe al daemon `IP nome` → il daemon
pubblicherebbe lo STESSO nome del processo -R → collisione FORWARD tra i
due (uno molla a caso). Commento completo → il daemon non vede la riga,
può pubblicare solo il processo -R. (Progetto iniziale inline, corretto
prima del test.)

**Unit** `units/cockpit-avahi-noreverse.service`:
- Type=oneshot, RemainAfterExit=yes
- After=avahi-daemon.service, Wants=avahi-daemon.service
- **PartOf=avahi-daemon.service** → stop/restart di avahi propagati (i processi
  -R vecchi muoiono col cgroup della unit, i nuovi ripartono).
- ExecStart=/usr/local/share/cockpit/cockpit-avahi/publish-noreverse.sh

**Script** `package/publish-noreverse.sh`: legge i marker dal hosts, per ogni
riga lancia `avahi-publish-address -R nome ip` in BACKGROUND (`&` → i processi
vivono in parallelo, nel cgroup della unit, muoiono al suo stop). Dopo 2s
verifica con `kill -0` chi è morto all'avvio (es. collisione reale) e lo logga
`FAILED <nome>`. Exit sempre 0 (best effort). Log = journal della unit
(stdout/stderr); i processi -R loggano lì da soli (collision → riga nel
journal).

**Backend:**
- parse: `noreverse: bool` per entry (marker sulla riga hosts).
- save/remove: `noreverse` nel payload (True senza IP → rifiutato: la flag
  vale solo sulla mappatura nome→IP). Dopo la scrittura, se il set no-reverse
  è cambiato → `systemctl restart/start` della unit publisher (sync_publisher).
- list: per le entry -R NON si mostra l'errore collision del daemon (è
  atteso: il daemon perde sempre la collisione sul nome); si mostra invece
  l'errore dal journal della unit publisher (collision/FAILED) o, se il
  processo `avahi-publish-address -R <nome> <ip>` (pgrep -fx sulla cmdline
  esatta) non gira, "publisher not running".
- UI: checkbox con tooltip (spiegazione -R); badge "-R" nella riga della
  tabella (stessa riga, accanto al nome) con tooltip.

**Install:** generate_install.sh aggiunge script+unit; do_install li installa
+ enable; do_uninstall li toglie.

**Test (tools/test_backend.py):** marker scritto/letto/rimosso; -R senza IP
rifiutato; flag off → niente marker; marker non parsato come nome.

## Esito (v29)

Fatto: checkbox "No reverse" (form Add service, tooltip) → riga hosts
commentata `#cockpit-avahi-noreverse IP nome` + badge "-R" in tabella;
unit cockpit-avahi-noreverse (PartOf=avahi-daemon) + publish-noreverse.sh
(uno `avahi-publish-address -R` in background per riga marcata; OK/FAILED
nel journal; exit sempre 0); save/remove riavviano la unit se il set
no-reverse cambia; list mostra per le entry -R l'errore dal journal della
unit o "publisher not running" (pgrep -fx sulla cmdline esatta), NON le
collisioni del daemon. Correzione di progetto (vedi sopra): marker inline
→ commento completo, altrimenti collisione forward daemon vs processo -R.
Test 83/83 backend + test_install ok + smoke script con fake
avahi-publish-address (OK/FAILED/casi vuoti).

## Stato
Completato (v29, commit 34417d3): 83/83 test. Spostato in completed insieme a 29.

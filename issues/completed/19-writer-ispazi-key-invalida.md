# 19 — Writer settings: chiave "use-ipvN = " con spazi → avahi in crash (exit 255)

Stato: risolto (in attesa di conferma VM)
Data: 2026-03

## Problema
Sulla VM, dopo Save in Settings: `avahi-daemon` muore con
`Invalid configuration key "use-ipv6 " in group "server"` (status 255) e ogni
restart via systemd fallisce.

## Causa (verificata sui fonti avahi, master)
`avahi-daemon/ini-file-parser.c` (avahi_ini_file_load):
```c
s = ln + strspn(ln, " \t");   // trim SOLO a sinistra
e = strchr(s, '=');           // split al primo '='
pair->key = avahi_strdup(s);  // chiave = fino a '=', SENZA trim a destra
```
E `main.c` `load_config_file`: chiave confrontata con `strcasecmp`; chiave
sconosciuta in [server] → `avahi_log_error` + `goto finish` → **FATAL, exit 255**
(non ignorata!). `is_yes(value)` = primo carattere in y/Y/1/t/T (niente trim
sul valore).

Quindi `use-ipv6 = no` (spazio prima di '=') → chiave `"use-ipv6 "` → INVALIDA
→ daemon muore. La forma valida è `use-ipv6=no` (senza spazi).

Il nostro writer (v15→v17) scriveva `f"use-ipv6 = {val}"` — con gli spazi.
Il primo Save post-v15/16/17 ha guastato il conf e il restart è fallito.
(Re-entrata ExecStartPost = issue 18, problema separato già fissato.)

## Fix
- Reader (`parse_conf_bool`): semantica ESATTA di avahi — helper `_avahi_bool`:
  lstrip " \t", poi la riga deve iniziare con `chiave=` (zero spazi tra chiave
  e '='), valore = primo carattere in y/1/t (case-insensitive). Le righe "rotte"
  (con spazi) NON contano: per avahi non esistono (uccidono il daemon).
- Writer (`set_conf_bool`): sostituisce la prima riga trovata (regex sciolta,
  con o senza spazi) con la forma pulita `use-ipvN=val`; ripulisce anche righe
  duplicate rotte; se non c'è, appende `use-ipvN=val` in [server]. Normalizza
  SEMPRE alla chiave moderna `use-ipvN` (la legacy enable-ipvN è anch'essa
  FATAL sui daemon moderni: chiave sconosciuta).
- Test: forma senza spazi, self-heal del file del utente (rotto con spazi),
  reader strettissimo.

## Recovery immediata sulla VM (il conf è guasto, avahi non parte)
```
sudo cp /etc/avahi/avahi-daemon.conf /tmp/avahi-daemon.conf.bak
sudo sed -i -E '/^[ \t]*enable-ipv[46][ \t]*=/d' /etc/avahi/avahi-daemon.conf
sudo sed -i -E 's/^(use-ipv[46])[ \t]+=/\1=/' /etc/avahi/avahi-daemon.conf
sudo systemctl reset-failed avahi-daemon
sudo systemctl start avahi-daemon
```
Poi installare v19 dalla pagina (per il futuro il writer scrive la forma giusta).

## Come è stato risolto
- `_avahi_bool` + reader strettissimo, writer normalizzato a `use-ipvN=val`
  (v19). Test aggiornati.

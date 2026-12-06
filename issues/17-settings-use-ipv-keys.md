# 17 — Settings: la pagina non legge le chiavi che avahi legge (use-ipv4/6)

Stato: RISOLTO (verificare su VM con la prossima release)
Data: 2026-03

## Problema
Sulla VM: in `/etc/avahi/avahi-daemon.conf` c'è `use-ipv6 = no` (chiave moderna),
ma nella pagina Settings il checkbox "Use IPv6" resta spuntato. Stesso per ipv4.
Il problema di issue 15 (priorità righe) era un baco REALE ma non era quello che
vedeva l'utente: il baco vero è il nome chiave.

## Root cause (verificata sul sorgente avahi, avahi-daemon/main.c)
- avahi moderno legge SOLO `use-ipv4` / `use-ipv6` in `[server]`
  (main.c: `else if (strcasecmp(p->key, "use-ipv4") == 0)`). I nomi
  `enable-ipv4`/`enable-ipv6` sono legacy (avahi < 0.7) e i daemon moderni li
  IGNORANO.
- Semantica avahi: scansione top-down, ogni riga attiva sovrascrive → l'ULTIMA
  riga attiva vince; i commenti sono ignorati; default = yes.
- Il nostro backend (read E write) usava solo `enable-ipv*`:
  - read: chiave non trovata → default true → checkbox sempre spuntato;
  - write: il toggle scriveva `enable-ipvN = ...`, riga ininfluente per avahi
    moderno (il file si "sporca" di chiavi morte).
- Il fix di issue 15 (riga attiva batte commentata) resta valido ed è
  compatibile: con chiavi corrette la priorità è l'ultima riga attiva.

## Cosa si fa
1. `CONF_KEY_RE`: due regex per chiave — `use-ipvN` (moderna) ed `enable-ipvN`
   (legacy).
2. `parse_conf_bool`: ultima riga ATTIVA; se c'è una `use-ipvN` vince sempre
   (anche in presenza di `enable-ipvN`, come fa avahi moderno); altrimenti
   `enable-ipvN`; altrimenti default True. Commenti ignorati (come avahi).
3. `set_conf_bool`: sostituisce la prima riga ATTIVA esistente, chiave moderna
   prima di legacy (la chiave restituita è quella già nel file); se nessuna
   riga, appende `use-ipvN` (chiave moderna) in `[server]`. Non tocca commenti.
4. Test: scenari aggiornati (chiave moderna + esempi commentati in fondo, come
   nel file stock; moderna batte legacy in qualsiasi ordine; legacy da sola;
   default yes).

## Come è stato risolto
- `CONF_KEY_RE`: regex separate per `use-ipvN` (moderna) ed `enable-ipvN`
  (legacy), per entrambe le chiavi.
- `parse_conf_bool`: top-down, ultima riga attiva per ciascuna famiglia;
  `use-*` vince sempre su `enable-*`; default yes. Commenti ignorati.
- `set_conf_bool`: sostituisce la prima riga attiva (use prima di enable,
  chiave preservata); se assente appende `use-ipvN` in [server]; non tocca
  commenti.
- Test: `settings-priority` (scenario issue 15 con chiavi moderne),
  `settings-modern-beats-legacy`, `settings-legacy`, `setsettings-*` aggiornati
  (il writer ora scrive `use-ipv4 = no`). Tutti i test verdi.
- Nota per l'utente: se su VM un toggle precedente aveva scritto una riga
  `enable-ipvN` morta nel conf, il prossimo save della pagina la sostituisce
  con `use-ipvN` (il writer preferisce le righe esistenti, moderne o legacy).

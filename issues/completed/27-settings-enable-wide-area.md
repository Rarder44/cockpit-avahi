# 27 — Settings: toggle `enable-wide-area` (per test di issue 26)

Modifica richiesta dall'utente: nella tab Settings poter modificare
`enable-wide-area=yes/no` in /etc/avahi/avahi-daemon.conf (sezione [publish]).

Perché ora: serve per il test di issue 26 (più nomi/stesso IP, wide-area
domains) — con wide area abilitato avahi accetta domini diversi da .local.

Cosa si fa:
- backend: `get_settings`/`settings` tornano anche `wide_area`
  (lettura: ultima riga attiva `enable-wide-area=` vince, default = no,
  stessa semantica avahi dei settings ipv4/6).
- `set-settings` accetta `wide_area: bool`: scrive `enable-wide-area=yes/no`
  (SENZA spazi — issue 19) sostituendo la prima riga attiva, ripulisce le
  dupliche rotte, se assente la appende in [publish] (sezione creata se manca).
- UI: checkbox "Enable wide area" nella tab Settings, salvata con lo stesso
  Save (restart avahi già previsto).

Test: tools/test_backend.py — default no; set scrive la riga in [publish];
priorità ultima-riga-vince.

## Come è stato risolto
- backend.py: `parse_wide_area` (ultima riga attiva vince, default no) +
  `set_conf_wide_area` (stesso modello di `set_conf_bool`: forma pulita senza
  spazi — issue 19; prima riga attiva sostituita, duplicate rotte ripulite,
  altrimenti append in [publish] creato se manca). `set-settings` accetta
  `wide_area: bool`; restart avahi già previsto dai settings.
- main.js: checkbox `s-wide` nella tab Settings, letto/scritto insieme a
  ipv4/ipv6.
- Test 8f in tools/test_backend.py (default / write in [publish] /
  ultima-riga-vince): 87/87 PASS.
- Docs: README (Settings tab + usage), 03-MECHANICS (sezione conf).

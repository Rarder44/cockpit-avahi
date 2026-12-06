# 10 — Font standard cockpit, stringhe IT residue, falso negativo "cockpit non installato"

Stato: IN LAVORO

## Problemi segnalati (dopo install reale, v3/v4)
1. **Font diverso**: index.html non carica `../base1/cockpit.css` (il foglio base
   di cockpit che definisce il font standard "Cockpit Sans"/"Source Sans Pro" e la
   tipografia). Senza di esso la pagina usa il default del browser.
2. **Stringhe italiane residue** in main.js (il grep precedente non le ha prese):
   - L38: "risposta non valida dal backend:" (visibile come notice in caso di errore)
   - L99: bottone "+ Aggiungi servizio"
3. **"cockpit non sembra installato" falso negativo**: il check usa solo
   `systemctl list-unit-files | grep '^cockpit\.'` oppure `command -v cockpit`.
   Un cockpit installato in modo non standard (es. flatpak) non li ha.

## Fix
1. index.html: `<link href="../base1/cockpit.css" rel="stylesheet" />`.
2. main.js: tradurre le stringhe residue + scan completo per italiano.
3. generate_install.sh: `have_cockpit()` multi-segnale:
   binary `cockpit`, unit `cockpit.service`, dir /usr/share/cockpit,
   dir /usr/lib/cockpit, porta 9090 in ascolto (ss -ltn).
4. Test + push → la pipeline pubblica la release; l'utente testa l'auto-update.

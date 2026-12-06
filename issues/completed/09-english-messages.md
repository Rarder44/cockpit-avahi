# 09 — Messaggi utente in inglese (installer + backend + UI) + uso sudo corretto

Stato: FATTO

## Problema
- L'utente prova `sudo curl ... | bash`: il sudo applica solo al curl, il bash
  ricevente del pipe gira come utente normale → "ERRORE: esegui come root".
  Il messaggio era in italiano.
- Tutti i messaggi utente (installer, backend.py, main.js) sono in italiano;
  il prodotto è pubblico su GitHub → inglese.

## Cosa
- `tools/generate_install.sh` (HEADER/FOOTER): messaggi in inglese; il check
  root spiega l'uso corretto: `curl -fsSL <url> | sudo bash` (NON `sudo curl`).
- `package/backend.py`: tutte le stringhe err()/ok()/note in inglese.
- `package/main.js`: label UI in inglese (banner update, form, tabelle, notice).
- README: comando di installazione con `sudo bash` (il pipe classico).
- Test + push (la pipeline genera la release successiva).

## Come è stato risolto
- Causa del "sudo non funziona": `sudo curl ... | bash` applica sudo solo al curl;
  il bash del pipe gira come utente normale. Uso corretto: `curl ... | sudo bash`.
- Installer (generate_install.sh HEADER/FOOTER): messaggi in inglese; il check root
  spiega l'uso corretto e la trappola del pipe.
- backend.py: tutte le stringhe err()/ok()/note in inglese.
- main.js: label UI in inglese (banner update, form, tabelle, notice, confirm).
- README: install con `| sudo bash` + nota sulla trappola del pipe.
- Test: test_backend.py aggiornato (save-dup-rejected cerca "already exists");
  tutti passanti. Push 33ecc5a → release v3 pubblicata, install.sh live verificato.

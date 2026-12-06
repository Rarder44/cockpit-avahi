# 09 — Messaggi utente in inglese (installer + backend + UI) + uso sudo corretto

Stato: IN LAVORO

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

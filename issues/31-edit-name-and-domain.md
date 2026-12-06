# 31 — edit: cambiare anche name e domain (rename)

Data: 2026-02 — stato: IN CORSO

## Problema
In fase di edit (pulsante penna, issue 29) i campi Name e Domain sono disabled
(il nome completo è la chiave dei file). L'utente vuole poter rinominare
l'entry dall'edit.

## Approccio
- Frontend: toglie il disabled da f-name/f-domain; `formValue()` passa
  `old` = nome completo dell'entry al momento dell'apertura del form.
- Backend `cmd_save`: accetta `old` opzionale; se `old != full` → cleanup della
  chiave vecchia (PRIMA delle scritture nuove: slug(old) può coincidere con
  slug(full), es. `a-b.local` → `a.b.local`):
  - `remove_service(old)` (vecchio .service)
  - `write_hosts_line(old, None)` (vecchia riga hosts, anche marcada -R)
  - il publisher -R già si sincra via prev_nr (il set cambia → restart unit).
- Rinominare su un nome già occupato = upsert normale (il nuovo vince, come
  già oggi col save omonimo).

## Fatto
- `backend.py cmd_save`: arg `old` opzionale (chiave vecchia completa); se
  diversa da `full` → cleanup PRIMA delle scritture (remove_service(old) +
  write_hosts_line(old, None)); publisher -R già sincrato via prev_nr.
- `main.js`: f-name/f-domain sbloccati in edit; `formValue()` passa
  `old: editing` (null in add, ignorato dal backend).
- `tools/test_backend.py`: blocchi 6h1/6h2/6h3 (rename base, slug in
  collisione a-b.local → a.b.local con .service, old identico/fantasma).
  99/99 PASS.
- Docs: 03-MECHANICS (sezione upsert), README (riga edit), issue 29
  aggiornato? no — 29 resta storico; qui basta.

Nota test: il rename in 6h1/6h2/6h3 lascia `a.b.local` rimossa in coda
(remove esplicito) per non sporcare i blocchi successivi.

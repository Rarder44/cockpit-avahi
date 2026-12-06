# 29 — Pulsante edit per riga + icone (penna/quadrato e cestino)

Richiesta utente: in ogni riga della tabella servizi:
1. Pulsante **edit** con l'icona classica "quadrato con matita". Apre il form
   (stesso di Add service) **precompilato** con l'entry.
2. Pulsante **remove**: togliere la scritta "Remove", mettere l'icona cestino.

## Design (da fare, prima del codice)

- Stato UI nuovo: `editing = null` oppure il **nome completo** dell'entry in
  modifica (es. `test.local`). Il form è sempre lo stesso: `formOpen=true` +
  `editing` decise la modalità.
- **Name e Domain in modalità edit sono sbloccati NO: restano DISABLED** e
  precompilati. Motivo: il nome completo (name.domain) è la chiave unica dei
  file (riga hosts + filename .service, upsert per chiave, backend v27+).
  Rinominare via upsert creerebbe una key nuova lasciando l'orphan (riga
  hosts vecchia + eventuale .service vecchio). Rinominare = remove + add.
  (Deciso: semplicità, nessun backend nuovo.)
- Precompila: ip, type (select comune oppure custom… se non in COMMON_TYPES),
  port, txt (una riga per record), checkbox No reverse.
- Save → `api("save", formValue())` invariato: stessa key full → upsert
  naturale (write_service/write_hosts_line sovrascrivono). Dopo save/cancel/
  add/cambio tab: `editing = null`.
- Icone SVG inline 16x16 stroke=currentColor (zero dipendenze, stile pagina):
  - edit: quadrato ritagliato in alto a destra + matita (il classico
    "edit" square+pencil, tipo Material edit).
  - remove: cestino (coperchio + corpo + tacche interne).
- CSS: `.btn.icon` (padding piccolo, svg block). Remove mantiene classe
  `danger` (rosso via currentColor). `title=` per tooltip.

## Fatto

- `issues/29...` questo file.
- package/main.js: `editing` nello stato; `serviceForm()` precompila e blocca
  name/domain in edit; `servicesTable()` cella azioni con 2 icone;
  attachEvents: `[data-edit]`, add/cancel/tab/save resettano `editing`.
- package/style.css: `.btn.icon` + `.row-actions`.
- Test: `node --check package/main.js` (UI vanilla, niente test DOM nel
  progetto); test backend 83/83 invariati (nessun cambiamento backend).
- Docs: README (tab: edit/remove icon), 02-STRUCTURE (nota main.js),
  05-RUN-AND-TEST (node --check).
- Versione: niente bump manuale — la pipeline (release.yml) fa ultimo
  release+1 al push. Prossimo tag = v30.

## Risoluzione (breve, per il futuro)
- Edit = riapertura del form add con `editing` = nome completo; name/domain
  disabled (chiave dei file, rinominare = remove+add). Upsert backend
  invariato: stessa key → write_service/write_hosts_line sovrascrivono.
- Bug preso al volo: type custom (non in COMMON_TYPES) non era pre-selezionato
  (la `selected` mancava sull'option `__custom__`) e l'input custom non era
  precompilato → fix nello stesso commit.

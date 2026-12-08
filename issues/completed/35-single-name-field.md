# Issue 35 — Campo unico "name" con suffisso fisso .local

## Richiesta dell'utente

Nel form eliminare i due campi Name+Domain e avere UN solo campo editabile
seguito da un suffisso visivo NON editabile ".local" (box attaccato ma
separato). L'utente scrive solo la parte variabile ("test", "test.a.b",
"test.a.b.c"); il nome completo pubblicato è sempre `<input>.local`.
I nomi multi-label DEVONO funzionare (il backend già li pubblica; i
limiti di risoluzione client sono documentati altrove — issue 34).

## Decisioni

- Il dominio è SEMPRE "local" dalla UI: non si creano piu' entry con
  dominio diverso (scelta esplicita dell'utente: "local ci deve essere
  comunque"). Le entry legacy con dominio diverso, se editate, vengono
  rinominare in .local (accettato: caso raro).
- Il backend resta l'API name+domain (test/compat): la UI manda
  name=<parte inserita>, domain="local".
- Se l'utente digita comunque un ".local" finale nel campo (es. per
  abitudine "test.local"), la UI lo TOGLIE prima di inviare, per non
  produce "test.local.local".

## Modifiche

1. backend.py: NAME_RE deve accettare anche i punti (nome multi-label),
   stesse regole dei label di DOMAIN_RE (prima char alfanumerica,
   alfanumerici/_- , label ≤63). Messaggio d'errore aggiornato (niente
   piu' "no dots").
2. main.js: serviceForm() → un campo + suffisso statico ".local";
   formValue() → strip del ".local" finale eventuale, domain="local";
   precompilazione edit → s.name senza il ".local" finale.
3. style.css: stile del suffisso (attaccato all'input, stesso bordo).
4. test_backend.py: "domain-badname" (nome con punto rifiutato) ora è
   VALIDO → cambiarlo in caso davvero invalido + nuovo test nome
   multi-label (save → full name, list).
5. Docs: 01-OVERVIEW (descrizione pagina), 02-STRUCTURE (main.js/backend).

## Stato

- [x] backend NAME_RE + messaggio
- [x] UI (form, formValue, prefill) + CSS
- [x] test
- [x] docs
## Come e' stato risolto

- backend.py: NAME_RE = stesso shape di DOMAIN_RE (label con punti/underscore,
  prima char alfanumerica) + limite 253; messaggio d'errore aggiornato.
- main.js: il form ha un solo campo (id f-name) dentro .name-suffix con
  <span class="suffix">.local</span>; formValue() stripa il ".local" finale
  eventuale e manda domain="local"; prefill edit = nome completo - ".local".
- style.css: .name-suffix (flex) + .suffix (bordo attaccato, raggio solo a dx).
- test_backend.py: "domain-badname" ora usa "a b" (spazio); nuovo round-trip
  6i2b nome multi-label (save→hosts→list→remove). TUTTI I TEST PASSATI.
- Docs: 01-OVERVIEW, 02-STRUCTURE (main.js), 04 gotcha NAME_RE.

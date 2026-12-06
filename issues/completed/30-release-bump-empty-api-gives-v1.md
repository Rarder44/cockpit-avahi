# 30 — Pipeline: API GitHub vuota → LAST="" → v1 → collisione tag

## Problema (reportato dall'utente)
Push del commit v30 (51dabd7): la pipeline fallisce con
`a release with the same tag name already exists: v1` su `gh release create "v1"`.

## Causa (diagnosata dai log, run 47712895503)
Lo step "Bump versione" legge l'ultimo release con curl a `api.github.com/.../releases?per_page=1`.
Su quella run il curl è tornato VUOTO (transitorio — 13 min prima la stessa run di v29
aveva letto LAST=28 correttamente; il comando riprodotto a mano oggi funziona).
`LAST` vuoto → `NEW=1` → `gh release create v1` → collisione con il tag v1 antico
(l'installer puro scarica lo zip della stessa release, quindi ogni vN ha un tag).
La pipeline NON FALLIVA al bump: `|| true` + `${LAST:-0}` erano voluti per il
primo release (senza ultimo release LAST=0→v1 è corretto). Quindi il fallimento
silenzioso del curl si è trasformato in una release con la versione sbagliata.

## Fix
Nello step Bump (`.github/workflows/release.yml`):
- Retry: 3 tentativi con sleep 5 tra uno e l'altro (il curl è il passo
  non-deterministico).
- GUARD: dopo i 3 tentativi, se LAST è ancora vuoto → `exit 1` con messaggio
  chiaro. Meglio fallire la pipeline che pubblicare v1 su un tag esistente
  (che poi blocca ogni release successiva finché il tag non si toglie a mano).
  Primo release vero (repo senza release) resta possibile: l'utente crea il
  primo release a mano, come già fatto storicamente (v1-v20 esistevano prima
  che il pipeline prendesse il via con v21+).

## Test
- `tools/test_release_skip.sh` aggiornato a specchiare il blocco retry+guard
  (stesso patto: se cambi il workflow, cambia anche il test).
- Test locale del guard: `LAST="" bash -c '...'` — verificato a mano che
  il guard fa exit 1.
- Verifica a valle: il push del fix stesso (docs+workflow, package/ invariato
  rispetto a v29? NO: package/ è cambiato nel commit v30) → la pipeline del
  push del fix DEVE pubblicare v30 con LAST=29 → NEW=30. Se il bump legge 29
  e pubblica v30, il fix è confermato anche in CI.

## Note
- Non ho toccato il tag v1 antico: serve come "freno" — se un giorno LAST
  fosse ancora vuoto, il create v1 fallisce in modo VISIBLE al create, ma ora
  il guard ci arriva prima.
- Gotcha da aggiungere a 04-CONVENTIONS-GOTCHAS: "il bump legge LAST da API,
  non dai tag — se l'API risponde vuoto, il bump produce v1".

## Stato
Completato (commit 77b092c): gh api autenticato + retry 3 + guard; run 47713700546 ok, v30 pubblicata (Pubblico v30, precedente 29).

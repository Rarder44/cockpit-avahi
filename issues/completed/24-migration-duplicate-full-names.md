# 24 — Migrazione v25: entry duplicati a nome completo (test.local x2)

Stato: IN LAVORO

## Sintomo (VM utente, v25)
Nella tabella: `test.local` DUPLICATO (una riga con IP, una con dash) e
`test.local.local` mancante.

## Causa
In v24 lo stato salvava il nome com'era digitato. Lo stato della VM aveva
DUE entry: `test` (con IP) e `test.local` (solo nome). La migrazione v25
(`migrate_state`, split alla prima punto) ha ri-mappato ENTRAMBE a
nome completo `test.local` → 2 righe identiche in tabella (una senza IP →
dash), e la riga `test.local.local` è "scomparata" (era l'entry
`test.local`, rinominata).

Il dato in tabella viene dallo STATO JSON (`/etc/avahi/cockpit-avahi.json`),
non dal file hosts (che invece è generato dallo stato): comportamento
corretto, l'utente lo ha notato e va documentato meglio.

## Fix
- `migrate_state`: DOPO la migrazione, dedup per nome completo: entry con lo
  stesso name.domain si fondono, vince il primo valore non-nullo per
  ip/type/port/txt (ordine di stato). Idempotente (corre ogni load_state).
- Test: stato `[{name:test, ip:1.2.3.4}, {name:test.local, ip:null}]` →
  list = UNA sola entry test.local con ip 1.2.3.4.
- Docs: 03-MECHANICS (dedup migrazione; tabella legge stato, hosts è
  generato).

## Esito
(da compilare)

## Esito
- migrate_state: dopo la migrazione, dedup per nome completo (fusioni: primo
  valore non-nullo vince per ip/type/port/txt). Idempotente a ogni load.
- Test 6j-bis: [{test, ip:1.2.3.4}, {test.local}] → UNA entry test.local con
  IP. Tutti i test passano.
- Release v26. La riga duplicata sulla VM scompare alla prima load post-v26
  (dedup in memoria); il file stato si ripulisce al primo save/remove.
  Le righe manuali in /etc/avahi/hosts (es. test.local.local) NON appaiono
  in UI: la tabella legge lo stato JSON, il file hosts è generato da esso.

# 23 - Campo Domain (niente append .local automatico) + errori publish visibili

Stato: COMPLETATO (v25)

## Contesto (da issue 22)
Il log della VM ha mostrato:
- `Static host name test.local: avahi_server_add_address failure: Local name
  collision` → avahi RIFIUTA di pubblicare un nome già occupato in rete. Non è
  un bug del plugin; ma il plugin NON mostrava l'errore (l'utente vedevo solo
  "salvato" e il nome non risponde). → errori publish visibili in tabella.
- Il plugin appendeva `.local` in automatico (`hosts_line`: `f"{ip} {name}.local"`)
  → l'utente voleva il dominio sotto controllo manuale (anche altri domini, non
  solo .local). → campo Domain.

## Decisione (confermata dall'utente)
- UI: campo **Name** (nome corto, senza punti) + campo **Domain** (default
  `local`, liberamente modificabile: `local`, `corp`, `example.net`, ...).
- Nome completo = `name.domain`. È la chiave unica (upsert in place) e il nome
  pubblicato.
- hosts: riga `IP name.domain` (come prima, ma dominio esplicito).
- .service: `<name>` = nome CORTO (l'instance name in mDNS), filename
  `cockpit-avahi-<slug di name.domain>.service` (slug del nome completo: due
  entry con stesso nome corto ma dominio diverso non collidono).
- Migrazione stato v24→v25: entry senza `domain` → split alla prima punto
  ("test.local" → name=test domain=local; "test" → domain=local).
- Orphan: `rewrite_all_services` rimuove i .service NOSTRI (prefix) non più in
  stato (es. filename vecchio dopo il rename). Mai file altrui.
- Errori publish: `list` legge `journalctl -u avahi-daemon --lines 2000` e
  riporta per ogni nome la ULTIMA riga `Static host name <full>: ...`; la
  tabella mostra ⚠ con tooltip se contiene "failure". journalctl assente/errore
  → niente errori (non bloccante).

## Files toccati
package/backend.py (validate_entry, load_state/migr, full_name, hosts_line,
slug/file_path/write_service/remove_service, sync_entry_files,
rewrite_all_services+orphan, cmd_save/cmd_remove/cmd_list, journal_pub_errors)
package/main.js (serviceForm: Name+Domain row2; formValue; tabella ⚠)
tools/test_backend.py (nomi completi nelle attese; nuovi: dominio custom,
migrazione, orphan)
Docs: 03-MECHANICS, README.

## Test
- save con domain custom → hosts line `1.2.3.4 test.corp`, file
  `cockpit-avahi-test-corp.service`, list name `test.corp`.
- Migrazione: state v24 `{"name": "printer.local"}` → list `printer.local`
  (domain local); `{"name": "printer"}` → domain local.
- Orphan: file vecchio prefix in dir → restore-files lo rimuove.
- remove con nome completo.

## Esito
Implementato come da piano: backend (validate_entry name+domain, migrazione
v24→v25 in load_state, full_name, hosts_line `IP name.domain`, .service con
`<name>` corto e filename slug del nome completo, cleanup_orphans, 
journal_pub_errors in cmd_list), frontend (campo Domain default local, ⚠ in
tabella con tooltip), test aggiornati + nuovi (dominio custom, validazioni,
migrazione, orphan). tools/test_backend.py: TUTTI I TEST PASSATI.
RILASCIO: v25 pubblicato. NOTE: (a) il commit skip del release.yml aveva
introdotto `${{ GITHUB_REPOSITORY }}` (contesto non valido) → workflow
invalida, TUTTI i run fallivano a 0s senza log (v25 non usciva); corretto
con l'env var `${GITHUB_REPOSITORY}` (gotcha documentato in 04). (b) Il
"bug" dell'entry non pubblicata (issue 22) era una collisione mDNS, non un
bug del plugin.

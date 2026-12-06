# 25 — Source of truth = i file avahi (hosts + .service), stato JSON abolito

Stato: IN LAVORO

## Problema (ricorrente, issues 21-24)
Lo stato JSON `/etc/avahi/cockpit-avahi.json` è una seconda copia dei dati
che l'utente non vede e modifica il file hosts a mano → split brain
permanente: righe manuali invisibili in UI, duplicati, migrazioni, dedup...
L'utente ha modificato /etc/avahi/hosts (4 righe: testavahi.local,
test.local.local, test.local, ha.local) e in UI vedeva solo le 2 entry dello
stato.

## Nuovo modello (v26→)
- **list** = parse `/etc/avahi/hosts` (righe "IP nome", formato hosts(5))
  UNION dei nostri `.service` (prefix cockpit-avahi-*) → una riga per nome
  completo, con ip/type/port/txt.
- **save** = upsert riga hosts "IP full" (solo se IP) + scrivi .service se
  type (altrimenti rimuovi il file). <name> nel .service = nome COMPLETO
  (torna al comportamento pre-v25: il nome nel browser = nome entry).
- **remove** = rimuovi riga hosts + .service (idempotente).
- Entry name-only: PIÙ supportate (nulla da scrivere su disco → errore al
  save: "almeno IP o type").
- **restore / restore-files** = solo ensure_avahi / no-op (i file sono già
  la verità; niente riscrittura, niente orphan cleanup).
- Stato JSON: NON più letto né scritto (file esistente ignorato).

## Conseguenze / dettagli
- Righe hosts "nome IP" (ordine invertito) parseate (hosts(5) lo ammette?
  /etc/hosts no — ma parse difensivo: 2 token, uno IP).
- File .service vecchi (v25: <name> corto): full ricostruito dal filename
  (slug, "-"→"."), solo finché non ri-salvati.
- validate_entry: `ip is None and type is None` → errore.
- Test: riscritti file-based. Test chiave = lo scenario esatto dell'utente:
  hosts con le 4 righe → list mostra 4 entry con IP giusti.
- Frontend: invariato (list stessa forma; save senza ip E senza type →
  errore mostrato dal plugin).

## Esito (v27)
Fatto.
- backend.py: sezioni "Stato json"/sync_hosts/sync_entry_files/rewrite_all_services
  rimosse; nuove: parse_hosts_file (righe "IP nome" oppure "nome IP",
  multi-nome per riga), parse_services_dir (prefix nostri; <name> completo,
  file v25 a <name> corto ricostruiti dallo slug del filename), load_entries
  (UNION per nome completo), write_hosts_line (upsert/rimozione per nome).
  <name> nel .service torna al nome COMPLETO (comportamento pre-v25).
  validate: name-only rifiutato. restore/restore-files: no-op file
  (restore mantiene ensure_avahi).
- Test: riscritti file-based; test chiave = hosts con le 4 righe esatte
  dell'utente (testavahi.local/test.local.local/test.local/ha.local) →
  list le mostra tutte con gli IP giusti. Tutti verdi.
- Docs: 03-MECHANICS (section "File di avahi" + Restore), 01-OVERVIEW,
  README ("The files are the state", tabella file), 05 (env HOSTS).
- Conseguenza VM: dopo l'update la tabella = /etc/avahi/hosts (tutte le
  righe, incluse quelle manuali) + .service; lo stato json resta su disco
  ma è ignorato. Entry name-only → errore di save (nulla da pubblicare).

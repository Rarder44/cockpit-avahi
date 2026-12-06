# 20 — Add service: campi Name, IP address, Type (Type opzionale)

Stato: **IN LAVORO** (requisito confermato dall'utente)

## Richiesta (utente)

Form "Add service" con campi: **name, IP address, type**.
- Type di default = dash (`-`), cioè *non impostato*; Port e TXT sono **visibili ma
  disabilitati** quando Type = `-`, abilitati quando un Type è selezionato.
- Si può salvare **senza** Type.
- IP **opzionale**: se vuoto, usa l'IP della macchina (avahi pubblica sui
  hostname locali; con più IP della macchina non si controlla quale — accettato).

## Decisioni (confermate)

- **Senza type** → la riga vive in **`/etc/avahi/hosts`** (file di avahi per
  mappature statiche nome→IP, man avahi.hosts(5)). NON è una cartella hosts:
  è un singolo file. `.service` senza type non esiste (avahi lo scarta).
- **Con type** → `.service` in `/etc/avahi/services/` (come oggi).
- **Con IP e type** → entrambe le cose: riga hosts (pinna `name.local→IP`) +
  `.service` (il SRV punta sul nome, il nome su IP).
- Obbligatorietà: name sempre; **almeno uno** tra IP e type; type impostato →
  port obbligatorio (1-65535).
- **name = chiave unica** dell'entry (un nome = una riga, che può avere IP e/o
  type). Salvare di nuovo lo stesso nome = aggiornamento in place.

## Meccanica verificata (fonte: avahi-daemon, main.c)

- **SIGHUP → `reload_config()` → `static_service_load()` + `static_hosts_load()`**:
  `systemctl reload` (già usato dal backend) ricarica **entrambi** i file.
  In più l'inotify su AVAHI_CONFIG_DIR ricarica in automatico. Nessun restart
  serve per IP/hosts.
- Formato hosts (man avahi.hosts(5)): una riga `IP hostname [hostname...]`.

## Implementazione

### Backend (package/backend.py)
- `save`: args `{name, ip?, type?, port?, txt?}`; `ip`/`type` null o "" = assente.
  Validazione: name (regex di prima), ip = IPv4/IPv6 valido (`ipaddress`),
  type = TYPE_RE (se presente), port se type, txt (regole di prima).
- Stato: entry `{name, ip|null, type|null, port|null, txt, file|null}` — name
  univoco. Compat con stato vecchio (no ip → None).
- File: `sync_entry_files` (type → scrivi .service; da type a niente → rimuovi)
  + `sync_hosts` (righe no­stre = testo ESATTO `"<ip> <name>.local"`, gestite in
  state; le altre righe/commenti di /etc/avahi/hosts non si toccano;
  auto-ripristino se la riga scompare).
- `remove`: toglie .service (se type) + riga hosts (se ip).
- `restore`/`restore-files`: riscrivono .service E re-syncano hosts.
- `list`: restituisce `ip` e `type` (null se assenti).

### Frontend (package/main.js)
- Form: Name; IP (opzionale, placeholder "empty = this machine"); Type = select
  con `-` di default + COMMON_TYPES + custom…; Port e TXT sempre visibili,
  `disabled` finché Type = `-` (o custom vuoto).
- `formValue()`: `ip: "" → null`, `type: "" → null`, port/txt solo se type.
- JS: pre-check "IP o type (almeno uno)", "port se type".
- Tabella: colonna IP ("—" se assente).

### Test (tools/test_backend.py)
Sandbox esteso con `AVAHI_COCKPIT_HOSTS`: save ip-only, save type-only,
save entrambi, update ip (vecchia riga via), remove (riga via, righe altrui
intatte), validazione (ip male, name-only, type senza port), list campi.

## Versione / release

Release **v20** (tag `v20`, action come da issue 14).

## Esito

- Backend: `validate_entry` (name + ip? + type?; almeno uno dei due; type → port
  obbligatorio), `sync_entry_files` (.service solo con type), `sync_hosts`
  (righe esatte nostre in /etc/avahi/hosts, le altre non si toccano, idempotente
  → auto-ripristino), name = chiave unica (save stesso nome = update in place).
  `restore`/`restore-files` re-syncano anche i hosts. `list` restituisce ip/type.
- Frontend: form Name / IP (opz, "empty = this machine") / Type select con `-`
  di default; Port e TXT sempre visibili, disabled finché type = `-` (o custom
  vuoto). Pre-check JS: almeno uno tra ip/type; port se type. Tabella: colonna IP.
- Test: +24 (ip-only, type-only, entrambi, update ip, righe altrui intatte,
  validazioni, ip v6, update-in-place). Tutti i test backend passano.
- **Nota per l'utente (VM)**: la VM è sulla v19 senza questa feature — installare
  v20 dalla pagina (banner) DOPO aver riparatato il conf (issue 19) e avviato
  avahi-daemon. Stato vecchio (v15+): le entry esistenti hanno `type` e nessun
  `ip` → compaiono in tabella con IP "—"; tutto resta funzionante.

## Follow-up (v21, issue 21)

L'utente voleva poter salvare SOLO il nome (IP vuoto + type = dash) senza
errore. Vincolo "almeno uno di ip/type" rimosso (backend `validate_entry` +
pre-check JS): entry name-only = segnaposto nello stato, non pubblica nulla
(avahi non sa pubblicare un nome nudo — avahi/avahi#319).

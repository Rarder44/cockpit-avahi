# Conventions & Gotchas

## Invariant
- Il backend è l'UNICO posto che tocca /etc/avahi (file, conf, stato).
- Un file .service si tocca SOLO se ha il prefix `cockpit-avahi-`: mai cancellare
  altri .service presenti nella dir (sono di altri pacchetti).
- Stato JSON e file devono restare coerenti: ogni mutation valida prima,
  scrive file POI stato, poi (mai) fa le inverse senza rollback esplicito.
- `restore` deve essere sempre idempotente ed exit 0: è chiamato da systemd.

## Gotchas
- **Le entry "-R" sono righe hosts COMMENTATE** (issue 26/28):
  `#cockpit-avahi-noreverse IP nome`. È FONDAMENTALE che la riga sia un
  commento completo: avahi stripa il `#...` (static-hosts.c,
  `s[strcspn(s,"#\r\n")] = 0`) — un marker INLINE (`IP nome #marker`) lascerebbe
  al daemon `IP nome` → il daemon pubblicherebbe lo STESSO nome del processo
  -R → collisione FORWARD tra i due (uno dei due mollerebbe a caso). Commento
  completo → il daemon non vede la riga, solo il processo -R pubblica.
  Per lo stesso motivo `list` NON usa gli errori del daemon per le entry
  `noreverse` (journal della unit publisher / pgrep sul processo).
  Non cambiare la forma della riga senza rivedere
  parse_hosts_file/write_hosts_line/publish-noreverse.sh.
- avahi legge i .service in /etc/avahi/services (NON ricorsivamente, e NON da
  /usr/local/share — quella è solo la dir watchata via inotify per il reload;
  in pratica la dir "canonica" da usare è /etc/avahi/services).
- `use-ipv4/6` hanno default "yes": se le righe non esistono nel conf,
  il valore attuale è yes; per disabilitare serve APPENDARE la riga in [server].
- **MAI spazi attorno a '=' in avahi-daemon.conf** (issue 19): il parser ini di
  avahi (avahi-daemon/ini-file-parser.c) non fa trim della chiave →
  `use-ipv6 = no` significa chiave `"use-ipv6 "` = sconosciuta →
  `Invalid configuration key` → daemon in exit 255 e ogni restart di systemd
  fallisce. Scrivere SEMPRE `use-ipv6=no`. (Il nostro writer v15→v17 ha scritto
  la forma con spazi e ha guastato il conf della VM.)
- Chiave sconosciuta in un gruppo noto = FATAL per avahi (non è ignorata):
  `enable-ipvN` legacy (v15/v16) uccide i daemon moderni quanto uno spazio.
  Ripristino manuale di un conf guasto: `sed -i -E 's/^(use-ipv[46])[ \t]+=/\1=/'
  /etc/avahi/avahi-daemon.conf` (+ cancellare le righe `enable-ipvN`), poi
  `systemctl reset-failed avahi-daemon && systemctl start avahi-daemon`.
- Unicità: il backend forza **nome completo name.domain come chiave unica**
  (un nome = una entry, che può avere IP e/o type; issue 20/23) — prima era
  (type, name), poi name solo.
- /etc/avahi/hosts: si gestiscono SOLO le righe di nostra proprietà, per
  MATCH ESATTO (`"<ip> <name.domain>"` come in state); le altre righe del
  file (manuali, altri pacchetti) non si toccano mai (issue 20).
- **Le regex di parse devono accettare TUTTO ciò che validate_entry
  scrive** (issue 34): gli underscore nel nome erano leciti al save
  (NAME_RE) ma `HOSTS_NAME_RE` li scartava al parse → riga hosts scritta
  ma entry invisibile in `list` ("sparita"). Se cambi una delle regex
  (NAME_RE/DOMAIN_RE/HOSTS_NAME_RE), ricontrolla tutte e gira il
  round-trip save→list nel test. Gli underscore SONO leciti per avahi
  (avahi_normalize_name li tratta come caratteri "proper": dominio e nome
  li accettano) — il vecchio rifiuto nel campo Domain era un errore.
- **Nomi multi-label (pippo.test.local) e client Linux** (issue 34):
  avahi-daemon li pubblica senza problemi (avahi_is_valid_fqdn = ≥2 label,
  nessun limite). Ma nss-mdns SENZA /etc/mdns.allow risolve solo nomi con
  ESATTAMENTE 2 label che finiscono in .local (verify_name_allowed,
  src/util.c: `label_count == 2`) → `ping pippo.test.local` fallisce anche
  se la pubblicazione funziona. "Non funziona" su questi nomi = quasi
  sempre il client: verificare con `avahi-resolve-host-name -4 <nome>`
  (bypassa nss) e col journal `Static host name "..." successfully
  established`. Fix client: il modulo DEFAULT è `mdns4_minimal`, che NON
  legge mai /etc/mdns.allow e passa a mDNS solo i nomi di ESATTAMENTE
  2 label finiti in .local (nss.c: `#ifndef MDNS_MINIMAL`) → per i
  multi-label serve `mdns4` (non minimal) in nsswitch.conf + /etc/mdns.allow
  con `local.` dentro. I nomi a UN solo label ("test") non riguardano
  mDNS: li risolve LLMNR/NetBIOS solo se è l'hostname vero della macchina.
- **NAME_RE accetta ora i punti** (issue 35): dalla UI il campo nome e' la
  parte variabile del nome completo (suffisso ".local" fisso), quindi puo'
  essere multi-label ("test.a.b") e ha la stessa forma dei label di
  DOMAIN_RE. La UI manda sempre domain="local" e toglie un eventuale
  ".local" digitato dall'utente (no "test.local.local"). Le entry legacy
  con dominio non-local, se editate dalla UI, diventano .local (accettato).
- cockpit.spawn superuser: la prima operazione mostra la dialog polkit;
  se l'utente non può fare root, la promise rejecta con access-denied
  → mostrare messaggio chiaro.
- La shell cockpit inietta il tema CSS nell'iframe: la pagina NON deve
  caricare bootstrap di sua testa (vedi pkg/sosreport/index.html).
- Distinction boot: al boot l'unit restore gira DOPO avahi (After=), così il
  reload post-rewrite funziona.
- **Workflow release.yml: MAI `${{ GITHUB_REPOSITORY }}`** (issue v25): dentro
  i `${{ }}` è un *contesto*, e `GITHUB_REPOSITORY` non esiste → workflow
  INVALIDA, ogni run fallisce a 0s SENZA LOG (si vede solo nella pagina del
  run: "Unrecognized named-value: 'GITHUB_REPOSITORY'"). Fuori dai `${{ }}`
  è una env var normale: usare `${GITHUB_REPOSITORY}` (o
  `${{ github.repository }}` dentro).
- **Workflow release.yml — il bump legge LAST dall'API, NON dai tag** (issue 30):
  il curl anonimo a `api.github.com` può tornare VUOTO (rate limit 60 req/h per
  IP runner) senza che lo step fallisca (`|| true`) → `LAST=""` → `NEW=1` →
  `gh release create v1` = collisione con il tag v1 antico (run v30).
  Difesa: lo step usa `gh api` AUTENTICATO (GH_TOKEN=CI_PAT, 5000 req/h) con
  retry 3 e un GUARD che fa `exit 1` se LAST resta vuoto — un'API in errore
  fallisce la pipeline INVECE DI pubblicare v1. Se cambi il blocco, aggiorna
  anche lo specchietto in `tools/test_release_skip.sh`.
- `gh release create` NON usa `--clobber`: se il tag esiste, fallisce. È il
  comportamento voluto (freno contro doppi release); non "aggiustarlo".
- Identità git: la config LOCALE al repo è `Rarder44 <1337415+Rarder44@users.
  noreply.github.com>` (issue 33). Era rimasta `Luca <luca@users.noreply.
  github.com>` (lasciata alla creazione del repo) e TUTTI i 45 commit storici
  l'avevano presa: storia riscritta con filter-branch (author+committer),
  tag v1..v31 ri-puntati sui commit riscritti (mapping posizionale
  vecchia→nuova catena), force-push main + tag. Da ora: se un commit esce
  con autore sbagliato, controllare `git config user.name` DEL REPO (non la
  globale, qui vuota) PRIMA di tutto. Non fare rebase/cherry-pick su SHAs
  pre-riscrittura (es. 5c1fbe0, 47715876451...): non esistono più su main.

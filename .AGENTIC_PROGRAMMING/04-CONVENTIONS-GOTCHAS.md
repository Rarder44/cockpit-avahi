# Conventions & Gotchas

## Invariant
- Il backend è l'UNICO posto che tocca /etc/avahi (file, conf, stato).
- Un file .service si tocca SOLO se ha il prefix `cockpit-avahi-`: mai cancellare
  altri .service presenti nella dir (sono di altri pacchetti).
- Stato JSON e file devono restare coerenti: ogni mutation valida prima,
  scrive file POI stato, poi (mai) fa le inverse senza rollback esplicito.
- `restore` deve essere sempre idempotente ed exit 0: è chiamato da systemd.

## Gotchas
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

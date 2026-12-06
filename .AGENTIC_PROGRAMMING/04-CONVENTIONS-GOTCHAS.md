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
- `enable-ipv4/6` hanno default "yes": se le righe non esistono nel conf,
  il valore attuale è yes; per disabilitare serve APPENDARE la riga in [server].
- I servizi avahi richiedono unicità di (type, name): il backend la forza.
- cockpit.spawn superuser: la prima operazione mostra la dialog polkit;
  se l'utente non può fare root, la promise rejecta con access-denied
  → mostrare messaggio chiaro.
- La shell cockpit inietta il tema CSS nell'iframe: la pagina NON deve
  caricare bootstrap di sua testa (vedi pkg/sosreport/index.html).
- Distinction boot: al boot l'unit restore gira DOPO avahi (After=), così il
  reload post-rewrite funziona.

# 26 — Più nomi per lo stesso IP: la collisione è sul PTR inverso (non su rete)

## Scoperta (2026-12-14)

Tutta la saga delle "collisioni" (da issue 22 in poi) NON era un occupatore esterno sulla rete.
Il meccanismo reale, confermato da fonti:

- avahi, quando pubblica `nome → IP`, pubblica ANCHE il record inverso PTR
  `IP.in-addr.arpa → nome` (es. `240.1.168.192.in-addr.arpa → ha.local`).
- Il PTR è **unico per IP**. Il hostname della macchina stessa (es. `server` →
  192.168.1.240) già possiede il PTR di quell'IP.
- Quando si aggiunge un **secondo** nome per lo stesso IP (anche il primo nome
  aggiuntivo per l'IP della propria macchina), avahi prova il nome inverso,
  riceve risposta (dal suo stesso daemon!) → `Local name collision`.
- `avahi-publish-address -R` (in avahi 0.9: `-R | --no-reverse`, "Do not publish
  reverse entry with address") salta il PTR → niente collisione → l'A record va a
  pubblico → il nome risolve.

Spiega TUTTO:
- tutti i nomi su 192.168.1.240 collidevano, anche nomi a caso (non c'era nessuno
  in rete a occuparli: il daemon collideva con SE STESSO sul PTR);
- `ha.local` non risolveva (`avahi-resolve -n ha.local` timeout): era in collisione
  sin dall'inizio, il suo PTR era già occupato da `server`;
- `testavahi.local` su 192.168.1.50 (IP diverso da quello della macchina)
  funzionava: PTR libero;
- la caccia a mirror/squatter/AdGuard era fuorviata (scusate).

Fonti:
- man avahi-publish (avahi 0.9rc5, Arch): `-R | --no-reverse — Do not publish reverse entry with address.`
  Aggiunta da PR avahi/avahi#404, documentata in #398.
- avahi/avahi issue #40 (open dal 2015): "register host without reverse entry in
  /etc/avahi/hosts" — richiesta di feature, mai implementata.
- onmoose/os avahipublisher (Go): pubblica A record via DBus con flag NO_REVERSE
  (16) per la stessa ragione, commentata esattamente così.

## Limite chiave

**/etc/avahi/hosts NON può esprimere --no-reverse**: nessun flag per riga; il
daemon pubblica SEMPRE il PTR per gli host statici. Quindi nel file hosts:
- 1 nome per IP: ok (ma collide se l'IP è quello del hostname della macchina);
- 2+ nomi per IP: il secondo+ collide sempre.

## Opzioni per "più domini → stessa macchina"

A. **Un nome mDNS per IP** (modo avahi): uno solo, tutto qui.
B. **Domini extra via DNS normale** (dnsmasq/AdGuard: `address=/home.local/192.168.1.240`):
   non mDNS, ma funziona e coesiste.
C. **Feature plugin**: righe "alias" pubblicate con `avahi-publish-address -R`
   (o DBus + flag NO_REVERSE=16), non via hosts.
   Regola proposta: per ogni IP, il PRIMO nome si pubblica normalmente (con PTR),
   tutti i nomi successivi con -R.
   Problemi da gestire se si fa:
   - i record -R vivono solo nel daemon (niente persistenza su file) → persi al
     restart di avahi-daemon → il plugin deve ripubblicarli a startup/Reload;
     per restare dentro il modello "il file è la source of truth" (issue 25) le
     righe alias andrebbero salvate in /etc/avahi/hosts come righe marcate da
     commento (es. `# alias 192.168.1.240 home.local` — il daemon ignora i
     commenti, il plugin le parsia e le ripubblica con -R);
   - reverse lookup dell'IP restituirà solo il nome primario (accettabile);
   - collisione reale del nome forward continua a essere rilevata (ok).

## DECISIONE (aperta — chiedere all'utente)

Fare C (feature plugin con righe alias -R), o fermarsi a A (documentare il
limite: un nome per IP, extra via DNS)?

## Prossimi passi

- [ ] Decidere A/B/C con l'utente
- [ ] Se C: implementare nel plugin (parse righe `# alias`, ripubblicazione a
      startup/Reload, test)
- [ ] Aggiornare 03-MECHANICS/04-CONVENTIONS-GOTCHAS con il meccanismo PTR
      (in entrambi i casi: è il gotcha più importante del progetto)

## Esito

Scelta C (utente, 2026-12-06): implementata in issue 28 (v29) — checkbox
"No reverse" + riga hosts commentata + unit cockpit-avahi-noreverse
(`avahi-publish-address -R`, PartOf=avahi-daemon). GOTCHA PTR documentato
in 04-CONVENTIONS-GOTCHAS. In attesa del test sull'utente: più nomi per
lo stesso IP con la flag.


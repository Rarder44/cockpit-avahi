# 16 — Pagina: un fetch bloccato dal browser per MIME type

Data: 2026-12-06 — stato: in attesa di dettagli dall'utente

## Segnalazione
"the SS fetch isn't loading because the MIME type specifying the correct type
is missing, so it gets blocked by the browser" — un fetch della pagina non
carica: il browser blocca la risorsa per MIME type sbagliato/assente.

## Da chiedere
- Messaggio esatto della console (es. "Refused to apply style ... MIME type
  ('text/plain') is not a valid stylesheet").
- URL della risorsa bloccata (tab Network): style.css? cockpit.css?
  branding.css? icon.svg? main.js?
- Come e' aperto il page: https://localhost:9090/cockpit-avahi/ oppure altro
  (file://, server statico, tunnel)?

## Ipotesi iniziali
- Se si accede via cockpit (9090) i MIME sono gestiti da cockpit: ok.
- `../../static/branding.css` e' di cockpit e dipende dalla versione: se
  manca → 404 (pagina HTML) → il browser denuncia proprio "MIME type
  ('text/html') is not a valid stylesheet".
- Se il page e' servito da altro (file://, http.server, ecc.) i MIME possono
  venire text/plain/octet-stream → CSS/JS bloccati da strict MIME checking.

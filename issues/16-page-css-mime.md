# 16 — Pagina: base1/cockpit.css bloccato (MIME text/html) + font sbagliato

Data: 2026-12-06 — stato: fix fatto, da verificare su VM (release dopo la v13)

## Segnalazione
"the SS fetch isn't loading because the MIME type specifying the correct type
is missing, so it gets blocked by the browser" + font della pagina "qualche
Arial", non quello standard di cockpit.

Diagnosi confermata dall'utente: il fetch che fallisce e'
`../base1/cockpit.css` (risposta 404 → pagina HTML → il browser blocca lo
stylesheet "MIME type ('text/html') is not a valid stylesheet").

## Causa (verificata sui fonti cockpit)
- `base1/cockpit.css` **non esiste piu'** nei cockpit recenti: `files.js`
  (build) non lo include, e le pagine cockpit moderne (es. users) non lo
  caricano: ciascuna pagina compila il suo css con tema + @font-face dentro
  (font RedHatText/RedHatDisplay, file woff2 copiati da
  `@patternfly/patternfly/assets/fonts` in `/usr/share/cockpit/static/fonts`).
  Lo link a `../base1/cockpit.css` era un errore nostro gia' dall'issue 10:
  su cockpit recente 404 + HTML → fetch bloccato per MIME, font fallback
  browser (Arial-ish).
- `../../static/branding.css`: branding OS (logo/colori login), introdotto
  in cockpit ~350; la nostra pagina non usa le sue variabili → rimosso
  (evita pure il 404 su cockpit vecchi).

## Fix (come le pagine cockpit: autocontenuti)
1. `package/fonts/`: 6 woff2 — RedHatText e RedHatDisplay
   (Regular/Medium/Bold), gli stessi file che usa la build di cockpit
   (scaricati da `@patternfly/patternfly` 6.7.0, ~158 KB).
2. `style.css`: @font-face per i 6 file + `font-family` RedHatText su
   `.avahi-page`, RedHatDisplay su `h1` (stesso stack di fallback
   Helvetica Neue/Helvetica/Arial).
3. `index.html`: rimossi i link a `base1/cockpit.css` e `branding.css`
   (resta `base1/cockpit.js`, che esiste in tutte le versioni).
4. `tools/generate_install.sh`: i 6 woff2 nella lista file dello zip
   (ora 15 entry); `tools/test_install.sh` aggiornato (15 file).

## Verifica
- `bash tools/test_install.sh` → zip con i 15 file, byte-identici.
- Su VM: dopo l'update, console senza errori MIME, font = quello cockpit.

## Come e' stato risolto
(da compilare dopo verifica su VM)

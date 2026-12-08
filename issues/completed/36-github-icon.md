# Issue 36 — Icona GitHub in alto a destra → apre il repo

## Richiesta

In alto a destra della pagina (header), un'icona GitHub cliccabile che apre
in una nuova scheda la pagina del progetto su GitHub
(https://github.com/Rarder44/cockpit-avahi).

## Piano

1. main.js: costante ICON_GITHUB (SVG octicon mark-github 16x16, fill
   currentColor, stile come ICON_EDIT/ICON_TRASH) + <a class="btn icon">
   nell'header() dopo il bottone Refresh, target="_blank" rel="noopener".
2. style.css: a.btn { text-decoration:none; color:inherit } (i .btn sono
  pensati per <button>).
3. CSP del manifest: non serve nulla — la navigazione da <a href> non è
   Subresource bloccata da default-src.
4. Docs: riga main.js in 02-STRUCTURE.

## Stato

- [x] codice
- [x] node --check + docs
## Come e' stato risolto

- main.js: ICON_GITHUB (octicon mark-github 16x16, fill currentColor) +
  <a id="btn-github" class="btn icon" target="_blank" rel="noopener"> dopo
  Refresh nell'header().
- style.css: a.btn { text-decoration:none; color:inherit } +
  .page-head #btn-github { margin-left:auto } (in fondo a destra).
- node --check OK; CSP del manifest non toccata (la navigazione da <a href>
  non e' subresource). Docs: 02-STRUCTURE.

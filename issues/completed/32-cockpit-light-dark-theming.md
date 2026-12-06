# 32 — colori tema cockpit (light/dark), niente palette propria rigida

Data: 2026-02 — stato: IN CORSO

## Problema
La pagina non segue il tema dark di cockpit: palette hardcoded light
(`--fg: #151515`, input #fff, ecc.). I panel stock invece sono identici a
cockpit in entrambi i temi.

## Verifica (fatto, fonte: sorgenti cockpit master)
- Il dark mode cockpit è JS: `pkg/lib/cockpit-dark-theme.ts` gira **in ogni
  document di pagina** (importato "once per page" da ogni entry), mette la
  classe **`pf-v6-theme-dark`** su `<html>`. Driver: `localStorage["shell:style"]`
  (auto/dark/light, scritto dal switcher shell) + `prefers-color-scheme` +
  evento CustomEvent `cockpit-style` + evento `storage`. Tutto same-origin
  (shell e page = stesso origin) → replicabile da una page vanilla senza build.
- Il CSS PatternFly NON viene iniettato nelle page vanilla (ogni page built se lo
  bundla da sé) → i colori propri vanno definiti noi, MA:
  - background pagina: trasparente (già lo è: `--bg-page` è mai usato) → il
    sfondo cockpit (light/dark)passa da solo;
  - font: già venduto (issue 16, RedHatText/Display = quelli di cockpit);
  - classe `pf-v6-theme-dark` stessa di cockpit → i selettori restano
    compatibili col tema e rispondono live allo switcher (storage/event).

## Approccio
1. `main.js` (o piccolo blocco in head di index.html via main.js): replica
   minima di cockpit-dark-theme.ts (localStorage `shell:style`,
   matchMedia change, evento `cockpit-style`, evento `storage`) → classe
   `pf-v6-theme-dark` su `document.documentElement`.
2. `style.css`: palette light come oggi + override `html.pf-v6-theme-dark`
   con i valori dark PatternFly (bg card #212121, testo #fff, muted
   rgba(255,255,255,.7), border rgba(255,255,255,.3), input #151515, ...).
   `color-scheme: light`/`dark` per i controlli nativi. Icona ⚠ hardcoded
   `#c0392b` in main.js → classe CSS.
3. Zero dipendenze esterne (niente scss/webpack).

## Fatto
- `main.js`: blocco tema in cima (IIFE): replica fedele di cockpit
  `pkg/lib/cockpit-dark-theme.ts` (verificato contro il sorgente master):
  classe `pf-v6-theme-dark` su `<html>`, driver localStorage `shell:style`
  (auto/dark/light) + `prefers-color-scheme` + eventi `cockpit-style`/
  `storage`/mq-change. Lo switcher del shell lo fa seguire live.
- `style.css`: palette light invariata (aggiunte --danger/--input-bg/
  --btn-bg/--btn-hover) + blocco dark in fondo (valori PatternFly scuri,
  selettore `html.pf-v6-theme-dark`). Sfondi pagina restano trasparenti
  (il cockpit passa da solo), font invariato (già quello di cockpit).
  `color-scheme: light/dark` per i controlli nativi. ⚠ hardcoded #c0392b
  in main.js → classe `.ico-warn`.
- `tools/test_theme.js`: 9/9 (estrae l'IIFE e la gira in vm con stub DOM).
- Docs: 02/05/README aggiornati.

Nota: verifica VISIVA va fatta su una VM (tema dark dal menu di cockpit)
— qui niente browser.

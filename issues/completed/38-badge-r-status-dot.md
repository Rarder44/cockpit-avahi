# Issue 38 — Badge -R con pallino di stato (verde/rosso) nella tabella

## Richiesta (utente)

Alla pagina mDNS, accanto al badge "-R" delle entry no-reverse mostrare un
pallino: VERDE se il processo `avahi-publish-address -R` è vivo, ROSSO se
è morto. Visibile subito al refresh della pagina.

## Come

- `cmd_list` (backend.py) già calcola `publisher_alive(name, ip)` per le
  entry -R (pgrep -fx sulla cmdline esatta): esporre l'esito come campo
  `pub_alive` (true/false; null se non -R o senza IP → nessun pallino).
- main.js: pallino `<span class="dot ok|ko">` accanto al badge -R, con
  title esplicativo.
- style.css: `.dot` cerchietto 8px, `.dot.ok` verde, `.dot.ko` rosso
  (colori già nel tema light/dark via --ok-*/--err-*).
- Test: estendere il blocco 9b di test_backend.py (pub_alive presente e
  true per -R in sandbox NO_SYSTEMCTL).

## Esito

- Fatto: campo `pub_alive` in cmd_list; pallino verde/rosso nel badge -R;
  test 9b esteso. Refresh/page-open → list → pallino aggiornato.
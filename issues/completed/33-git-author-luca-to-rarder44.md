# 33 — autore commit "Luca" → Rarder44

Data: 2026-02 — stato: COMPLETATO

## Problema
Tutti i 45 commit del repo hanno autore/committer `Luca
<luca@users.noreply.github.com>` (account che non è dell'utente). Su GitHub
tutti i commit risultano di qualcun altro.

## Causa
Config git LOCALE al repo (`.git/config`, non globale — la globale era
vuota): `user.name=Luca`, `user.email=luca@users.noreply.github.com`,
lasciata probabilmente alla creazione/clone del repo. Ogni commit fatto da
questa macchina (miei e dell'utente) l'ha usata.

## Risoluzione
1. Fix config locale: `user.name=Rarder44`,
   `user.email=1337415+Rarder44@users.noreply.github.com` (email reale
   privata su GitHub → formato noreply id+login, attribuito certo).
2. Riscrittura storia (filter-branch --env-filter, tutti i 45 commit,
   author E committer), `--tag-name-filter cat` → i tag vN seguono i
   commit riscritti. Force-push main + tag.
3. CI: il force-push ripartisce la pipeline; lo skip (diff package/ units/
   vs tag ultimo release) deve stampare "Nessun cambio → niente release"
   (il contenuto spedito non cambia).

## Fatto
- `git config` locale impostato: `Rarder44 <1337415+Rarder44@users.noreply.github.com>`
  (config globale vuota: il problema era solo la config locale).
- Riscritta tutta la storia (46 commit, author+committer) con
  `git filter-branch -f --env-filter ... --tag-name-filter cat -- --all`.
- I 31 tag remoti (v1..v31) non esistevano nel clone locale: mappatura
  posizionale vecchia→nuova catena (refs/original) e `git push -f origin
  --tags`. Verificato: main remoto e v31 puntano ai nuovi SHAs
  (ac60e02 / 71b129b).
- Force-push → pipeline run 47716600298: SKIP corretto (diff package/ units/
  vs v31 = 0) → nessun nuovo release. Releases invariati (31, ultimo v31).
- Refs di backup `refs/original/*` rimossi.

Nota: `gh release create` senza `--clobber` e il comportamento della
pipeline sono invariati; solo i SHAs sono nuovi. install.sh dei vecchi
release continua a funzionare (i tag esistono ancora, ora sui nuovi commit).

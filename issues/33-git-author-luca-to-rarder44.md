# 33 — autore commit "Luca" → Rarder44

Data: 2026-02 — stato: IN CORSO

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
(da compilare)

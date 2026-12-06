# 14 — Fix: GitHub Action release fallita ("no matches found for ` --title`")

Data: 2026-12-06 — stato: fatto (commit 77b8536, run 47662151533 ok, release v11 pubblicata con install.sh + cockpit-avahi-v11.zip)

## Problema (dal log della run 47651197950)
Il passo "Pubblica GitHub Release" di `.github/workflows/release.yml` fallisce:
```
Run gh release create "v11" \ --title "v11" \ --notes "cockpit-avahi v11" \ ...
no matches found for ` --title`
```
Nessun release v11 è stato creato (l'ultimo resta v10).

## Causa
Il step usa `run: >-` (scalar YAML *folded*) con continuazioni bash `\` a fine riga.
Nel folded scalar il backslash NON è una continuazione riga: resta un carattere
letterale e il newline si "piega" in uno spazio. Il comando che arriva alla shell
è:
    gh release create "v11" \ --title "v11" \ ...
dove ogni `\ ` (backslash + spazio piegato) è uno SPAZIO ESCAPATO che bash
incolla come carattere al primo token successivo: il flag arriva come ` --title`
(spazio iniziale) e non viene riconosciuto → errore di flag.
Prova locale: `bash -c 'echo "v11" \ --title "v11"'` → `v11  --title v11`
(lo spazio extra davanti a --title è il bug).
Il primo step del workflow funziona perché usa `|` (literal block), dove
backslash+newline resta una continuazione bash vera.

## Fix
In `release.yml`, step "Pubblica GitHub Release": cambiare `run: >-` in
`run: |` (stesso testo del comando). Niente altro cambia.

## Verifica
- `bash -n` sul comando espanso (con le continuazioni).
- Push su main → la run si riattacca da sola; deve pubblicare
  `v11` con gli asset `install.sh` + `cockpit-avahi-v11.zip`
  (v11 non è mai stato creato, quindi il bump resta 10+1=11).

## Esito (fatto)
- `bash -c` con un `gh()` finto: con `|` gli argomenti arrivano puliti
  (`[--title]` senza spazio); con `>-` arrivavano ` --title` (spazio iniziale).
- Push 77b8536 → run 47662151533 success; release v11 pubblicata con
  install.sh (VERSION="11", REPO ok) + zip con i 9 file attesi.

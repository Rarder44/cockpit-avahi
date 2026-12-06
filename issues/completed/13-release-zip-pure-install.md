# 13 — Release: zip file + install.sh "puro" (niente base64)

Data: 2026-07-02 — stato: in corso

## Obiettivo (richiesta utente)
Non piace che install.sh contenga i file in base64. Nuovo layout della release:
1. **`install.sh` = installer puro**: scarica lo zip della STESSA release da cui
   viene scaricato e lo installa. Per ogni release cambia solo la riga
   VERSION (e REPO); il resto e' identico per sempre.
2. **`cockpit-avahi-vN.zip`**: tutti i file installabili (`package/*`,
   `units/*`), con `backend.py` gia' iniettato (VERSION/UPDATE_REPO).
   Serve anche a chi installa a mano, senza fidarsi dello script.
3. **README**: sezione "Automatic install" (invariata nella forma) e sezione
   "Manual install" (scarica lo zip, estrai, copia i file).

## Perché
- install.sh leggibile/verificabile dall'utente (niente blob base64).
- Installazione manuale trasparente: i file sono in chiaro nello zip.

## Piani
### tools/generate_install.sh (rigenerato)
- Stage dei 9 file in una dir temporanea; inietta VERSION/UPDATE_REPO in
  `backend.py` (copia di staging, il sorgente non cambia).
- `python3 -m zipfile -c` da staging → `dist/cockpit-avahi-v<ver>.zip`
  (entry: `package/...`, `units/...`).
- `dist/install.sh`: testata stabile con placeholder `__VERSION__`/`__REPO__`
  (sostituiti con sed), sezione "download + estrazione zip" (python3 -m zipfile
  -e, fallback unzip), coda install/uninstall invariata.
- install.sh NON scarica niente in modalità uninstall.
### .github/workflows/release.yml
- Il passo "Genera install.sh" ora produce anche lo zip; la release GitHub
  pubblica entrambi gli asset: `install.sh` + `cockpit-avahi-vN.zip`.
### tools/test_install.sh (rigenerato)
- zip: lista esatta dei 9 file; contenuto byte-identico alle sorgenti
  (backend.py: confronto con sorgente + iniezione simulata).
- stabilità: genera con due versioni diverse → install.sh identico tranne le
  righe VERSION/REPO; `bash -n` ok; URL zip coerente con la versione.
### README
- "Installation" → "Automatic install" + "Manual install" (comandi cp/chmod/
  systemd). Nota: l'installer automatico richiede internet al momento
  dell'installazione (scarica lo zip della sua release).
### Docs
- `.AGENTIC_PROGRAMMING/02-STRUCTURE.md`, `03-MECHANICS.md`: descrizione
  installer aggiornata (zip + installer puro, niente base64).

## Note / scoperte
- L'auto-update in pagina non cambia: scarica install.sh della release più
  recente (ora piccolo e stabile) e lo esegue; quello scarica lo zip della
  stessa release.
- `python3 -m zipfile -e` (stdlib) per l'estrazione: python3 e' gia'
  requisito del plugin (backend.py); fallback `unzip` se assente.
- install.sh in modalità install richiede internet (trade-off esplicito
  rispetto al vecchio self-contained offline).

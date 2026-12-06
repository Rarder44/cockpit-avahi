# cockpit-avahi

Addon per [Cockpit](https://cockpit-project.org/) per gestire **avahi-daemon** (mDNS/DNS-SD) dal browser.

## Cosa fa

- **Pagina "mDNS (Avahi)"** nel menu System di Cockpit:
  - scheda **mDNS**: elenco dei servizi mDNS pubblicati, con form per aggiungerne di nuovi (nome, tipo es. `_http._tcp`, porta, TXT records) ed eliminarli.
  - scheda **Settings**: modifica delle impostazioni di avahi — per ora **Use IPv4** e **Use IPv6** (`enable-ipv4`/`enable-ipv6` in `/etc/avahi/avahi-daemon.conf`).
- Ogni servizio viene scritto come file `.service` in `/etc/avahi/services/` (solo i file con prefix `cockpit-avahi-*` sono creati/rimossi dal plugin: i `.service` altrui non vengono mai toccati).
- **Restore automatico**: ogni riavvio di `avahi-daemon` (via systemd, hot o al boot) riapplica i `.service` dallo stato in `/etc/avahi/cockpit-avahi.json`, così le definizioni non si "perdono" se qualcosa riscrive la cartella.

## Requisiti

- Cockpit (`systemctl status cockpit`)
- avahi (`avahi-daemon`); se assente l'installer prova a installarlo (dnf/yum/apt/pacman)
- Python 3 (standard library, nessuna dipendenza extra)

## Installazione

```sh
curl -fsSL https://<host>/install.sh | bash
```

oppure:

```sh
curl -fsSL https://<host>/install.sh -o install.sh
bash install.sh            # installa
bash install.sh uninstall  # rimuove (lascia avahi-daemon.conf com'era)
```

In locale si genera l'installer self-contained (file base64 embeddati) con:

```sh
bash tools/generate_install.sh   # -> dist/install.sh
bash tools/generate_install.sh -V 5 -R owner/repo   # con versione/repo iniettati
```

## Versioni e aggiornamento automatico

- Ogni push su `main` sul repository GitHub fa partire la pipeline (`.github/workflows/release.yml`): prende l'ultimo release pubblicato, lo incrementa di 1, rigenera `install.sh` con quella versione e pubblica un **GitHub Release `vN`** con `install.sh` come asset. L'URL stabile del download è quindi sempre `.../releases/latest/download/install.sh`.
- All'apertura della pagina cockpit il plugin fa un **check versione** contro l'ultimo release GitHub. Se ne esiste una più recente appare in cima una **banner** "Nuova versione N disponibile" con il pulsante **Installa**: un click scarica l'`install.sh` dell'ultimo release ed esegue l'aggiornamento in place (i servizi e le impostazioni non si toccano).

## Uso

1. Apri `https://localhost:9090/cockpit-avahi/` (menu **System > mDNS (Avahi)**).
2. Nella scheda **mDNS** aggiungi i servizi: nome (max 63, es. `WebServer`), tipo (es. `_http._tcp`), porta, TXT records (uno per riga, `key=value`).
3. Nella scheda **Settings** spunta **Use IPv4** / **Use IPv6** e salva: il file di configurazione viene aggiornato e avahi riavviato (solo se il daemon gira).
4. Verifica dal terminale con `avahi-browse _http._tcp` o `avahi-resolve -n <nome>.local`.

## File creati

| File | Scopo |
|------|-------|
| `/usr/local/share/cockpit/cockpit-avahi/*` | pagina cockpit (manifest, UI, backend) |
| `/usr/local/share/cockpit/cockpit-avahi/backend.py` | backend JSON (chiamato da UI e da restore) |
| `/usr/local/share/cockpit/cockpit-avahi/restore.sh` | wrapper restore |
| `/etc/systemd/system/cockpit-avahi-restore.service` | oneshot di restore (al boot) |
| `/etc/systemd/system/avahi-daemon.service.d/cockpit-avahi.conf` | drop-in: `ExecStartPost` = restore dopo ogni start di avahi |
| `/etc/avahi/services/cockpit-avahi-<nome>.service` | i servizi mDNS (uno per definizione) |
| `/etc/avahi/cockpit-avahi.json` | stato: elenco servizi + mappatura file |

## Sviluppo

```sh
python3 tools/test_backend.py   # test in sandbox: list/save/remove/settings/restore
bash tools/test_install.sh      # verifica che i file embeddati in install.sh siano integri
```

Documentazione progettuale in `.AGENTIC_PROGRAMMING/`, task in `issues/`.

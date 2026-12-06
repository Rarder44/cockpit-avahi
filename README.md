# cockpit-avahi

Cockpit addon to manage **avahi-daemon** (mDNS/DNS-SD) from the browser.

Repository: <https://github.com/Rarder44/cockpit-avahi>

## What it does

- **"mDNS (Avahi)" page** in the Cockpit System menu:
  - **mDNS** tab: list of published mDNS services, with a form to add new ones (name, type such as `_http._tcp`, port, TXT records) and remove them.
  - **Settings** tab: edit avahi settings — currently **Use IPv4** and **Use IPv6** (`enable-ipv4`/`enable-ipv6` in `/etc/avahi/avahi-daemon.conf`).
- Each service is written as a `.service` file in `/etc/avahi/services/` (the addon only ever creates/removes files prefixed with `cockpit-avahi-*`: other people's `.service` files are never touched).
- **Automatic restore**: every `avahi-daemon` restart (via systemd, hot or at boot) re-applies the `.service` files from the state in `/etc/avahi/cockpit-avahi.json`, so the definitions are never lost even if something rewrites the directory.

## Requirements

- Cockpit (`systemctl status cockpit`)
- avahi (`avahi-daemon`); if missing, the installer tries to install it (dnf/yum/apt/pacman)
- Python 3 (standard library only, no extra dependencies)

## Installation

```sh
curl -fsSL https://github.com/Rarder44/cockpit-avahi/releases/latest/download/install.sh | sudo bash
```

or:

```sh
curl -fsSL https://github.com/Rarder44/cockpit-avahi/releases/latest/download/install.sh -o install.sh
sudo bash install.sh                 # install
sudo bash install.sh uninstall       # remove (leaves avahi-daemon.conf as it was)
```

Note: `sudo` must apply to **bash**, not to `curl` — `sudo curl … | bash` does not work, because the `bash` on the right of the pipe still runs as your normal user.

Locally, the self-contained installer (files embedded in base64) is generated with:

```sh
bash tools/generate_install.sh   # -> dist/install.sh
bash tools/generate_install.sh -V 5 -R owner/repo   # with version/repo injected
```

## Versions and automatic update

- Every push to `main` triggers the pipeline (`.github/workflows/release.yml`): it takes the last published release, increments it by 1, regenerates `install.sh` with that version and publishes a **GitHub Release `vN`** with `install.sh` as an asset. The stable download URL is therefore always `.../releases/latest/download/install.sh`.
- When the Cockpit page is opened, the plugin performs a **version check** against the latest GitHub release. If a newer one exists, a **"New version N available"** banner appears at the top with an **Install** button: one click downloads the latest release's `install.sh` and performs an in-place upgrade (services and settings are left untouched).

## Usage

1. Open `https://localhost:9090/cockpit-avahi/` (menu **System > mDNS (Avahi)**).
2. In the **mDNS** tab, add services: name (max 63 chars, e.g. `WebServer`), type (e.g. `_http._tcp`), port, TXT records (one per line, `key=value`).
3. In the **Settings** tab, tick **Use IPv4** / **Use IPv6** and save: the config file is updated and avahi is restarted (only if the daemon is running).
4. Verify from the terminal with `avahi-browse _http._tcp` or `avahi-resolve -n <name>.local`.

## Files created

| File | Purpose |
|------|---------|
| `/usr/local/share/cockpit/cockpit-avahi/*` | Cockpit page (manifest, UI, backend) |
| `/usr/local/share/cockpit/cockpit-avahi/backend.py` | JSON backend (called by the UI and by restore) |
| `/usr/local/share/cockpit/cockpit-avahi/restore.sh` | restore wrapper |
| `/etc/systemd/system/cockpit-avahi-restore.service` | oneshot restore service (at boot) |
| `/etc/systemd/system/avahi-daemon.service.d/cockpit-avahi.conf` | drop-in: `ExecStartPost` = restore after every avahi start |
| `/etc/avahi/services/cockpit-avahi-<name>.service` | the mDNS services (one per definition) |
| `/etc/avahi/cockpit-avahi.json` | state: service list + file mapping |

## Development

```sh
python3 tools/test_backend.py   # sandbox tests: list/save/remove/settings/restore
bash tools/test_install.sh      # verifies the files embedded in install.sh are intact
```

Project documentation in `.AGENTIC_PROGRAMMING/`, tasks in `issues/`.

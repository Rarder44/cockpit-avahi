# cockpit-avahi

Cockpit addon to manage **avahi-daemon** (mDNS/DNS-SD) from the browser.

Repository: <https://github.com/Rarder44/cockpit-avahi>

## What it does

- **"mDNS (Avahi)" page** in the Cockpit System menu:
  - **mDNS** tab: list of published mDNS entries, with a form to add new ones (name, optional IP address, optional type such as `_http._tcp`; port and TXT records only when a type is set) and remove them. Each row has an **edit** button (pencil icon) that reopens the same form prefilled — name and domain are editable too: changing them renames the entry (the old hosts line and `.service` file are cleaned up automatically) — and a **remove** button (trash icon).
    - **name + IP, no type** → publishes the `name.domain → IP` mapping (static host record in `/etc/avahi/hosts`), e.g. to expose a device that doesn't speak mDNS.
    - **No reverse** checkbox (name + IP): publishes the mapping with `avahi-publish-address -R` — no reverse (PTR) record, no reverse collision check. Use it to give several names to the same IP (the machine's hostname already owns the reverse record, and without the flag every extra name collides on it). Such entries are marked in the table with a **-R** badge, are stored in `/etc/avahi/hosts` as a fully commented line (`#cockpit-avahi-noreverse IP name`, invisible to the avahi daemon) and are published by a companion service, `cockpit-avahi-noreverse`, that starts after `avahi-daemon` and follows its start/stop/restart — you never need to touch it manually.
    - **Domain** (default `local`) is user-editable: `test` + `corp` → `test.corp`. If avahi refuses to publish (name already used on the network, "Local name collision"), a ⚠ shows up next to the entry in the table (tooltip with the journal reason).
    - **name + type** → a `.service` mDNS service; with **IP as well** it pins the name to that address.
  - **Settings** tab: edit avahi settings — **Use IPv4** / **Use IPv6** (`use-ipv4`/`use-ipv6` in the [server] section) and **Enable wide area** (`enable-wide-area` in the [publish] section, default off) in `/etc/avahi/avahi-daemon.conf`.
- Each entry with a type is written as a `.service` file in `/etc/avahi/services/` (the addon only ever creates/removes files prefixed with `cockpit-avahi-*`: other people's `.service` files are never touched). IP mappings are one exact line per entry in `/etc/avahi/hosts`; other lines in that file are never touched.
- **Follows the cockpit theme**: the page tracks light/dark exactly like cockpit's own pages (same `pf-v6-theme-dark` class on `<html>`, driven by the shell's theme switcher, `prefers-color-scheme`, or both) — no separate setting.
- **The files are the state**: there is no separate state file — the table shows exactly what is in `/etc/avahi/hosts` (one `IP name` line per entry) and the addon's `.service` files (type/port/TXT), and save/remove edit those files directly. Anything you put in `/etc/avahi/hosts` by hand shows up in the table and gets published by avahi.

## Requirements

- Cockpit (`systemctl status cockpit`)
- avahi (`avahi-daemon`); if missing, the installer tries to install it (dnf/yum/apt/pacman)
- Python 3 (standard library only, no extra dependencies)

## Installation

### Automatic install (recommended)

```sh
curl -fsSL https://github.com/Rarder44/cockpit-avahi/releases/latest/download/install.sh | sudo bash
```

or:

```sh
curl -fsSL https://github.com/Rarder44/cockpit-avahi/releases/latest/download/install.sh -o install.sh
sudo bash install.sh                 # install
sudo bash install.sh uninstall       # remove (leaves avahi-daemon.conf as it was)
```

Notes:

- `sudo` must apply to **bash**, not to `curl` — `sudo curl … | bash` does not work, because the `bash` on the right of the pipe still runs as your normal user.
- `install.sh` is a small, pure installer (no embedded data): it downloads the `cockpit-avahi-vN.zip` asset **of the same release the script was taken from** and installs it. Internet access is required at install time.

### Manual install

If you prefer to inspect the files before installing, skip the script: every release publishes `cockpit-avahi-vN.zip` with everything that gets installed, in plain sight. From the [releases](https://github.com/Rarder44/cockpit-avahi/releases) page, download the zip of the release you want (the latest) and:

```sh
python3 -m zipfile -e cockpit-avahi-vN.zip cockpit-avahi    # or: unzip cockpit-avahi-vN.zip -d cockpit-avahi
```

This gives `cockpit-avahi/package/*` (the page: manifest, UI, backend) and `cockpit-avahi/units/*` (the systemd units). The `backend.py` inside already carries the release version and the update repo. Then install the files:

```sh
sudo mkdir -p /usr/local/share/cockpit/cockpit-avahi
sudo cp cockpit-avahi/package/* /usr/local/share/cockpit/cockpit-avahi/
sudo chmod 755 /usr/local/share/cockpit/cockpit-avahi/restore.sh /usr/local/share/cockpit/cockpit-avahi/backend.py
sudo cp cockpit-avahi/units/cockpit-avahi-restore.service /etc/systemd/system/
sudo mkdir -p /etc/systemd/system/avahi-daemon.service.d
sudo cp cockpit-avahi/units/avahi-daemon.service.d/cockpit-avahi.conf /etc/systemd/system/avahi-daemon.service.d/
sudo systemctl daemon-reload
sudo systemctl enable --now cockpit-avahi-restore
```

The only requirement is `avahi-daemon`; if missing: `dnf install avahi` / `apt install avahi-daemon` / `pacman -S avahi`.

## Versions and automatic update

- Every push to `main` triggers the pipeline (`.github/workflows/release.yml`): it takes the last published release, increments it by 1 and publishes a **GitHub Release `vN`** with two assets: `install.sh` (the pure installer, with only the version line changing per release) and `cockpit-avahi-vN.zip` (all the installable files). The stable download URL is therefore always `.../releases/latest/download/install.sh`.
- When the Cockpit page is opened, the plugin performs a **version check** against the latest GitHub release. If a newer one exists, a **"New version N available"** banner appears at the top with an **Install** button: one click runs the latest release's `install.sh`, which fetches that release's zip and performs an in-place upgrade (services and settings are left untouched).

Locally, the release artifacts are generated with:

```sh
bash tools/generate_install.sh                  # -> dist/install.sh + dist/cockpit-avahi-vdev.zip
bash tools/generate_install.sh -V 5 -R owner/repo   # with version/repo injected
```

## Usage

1. Open `https://localhost:9090/cockpit-avahi/` (menu **System > mDNS (Avahi)**).
2. In the **mDNS** tab, add entries: name (max 63 chars, e.g. `WebServer`), optional IP address, optional type (e.g. `_http._tcp`); when a type is set, port (required) and TXT records (one per line, `key=value`) become enabled. An entry needs at least an IP address or a type — avahi has no way to publish a bare name, and there is nowhere to store one (the files are the state).
3. In the **Settings** tab, tick **Use IPv4** / **Use IPv6** / **Enable wide area** and save: the config file is updated and avahi is restarted (only if the daemon is running).
4. Verify from the terminal with `avahi-browse _http._tcp` or `avahi-resolve -n <name>.<domain>`.

## Files created

| File | Purpose |
|------|---------|
| `/usr/local/share/cockpit/cockpit-avahi/*` | Cockpit page (manifest, UI, backend) |
| `/usr/local/share/cockpit/cockpit-avahi/backend.py` | JSON backend (called by the UI and by restore) |
| `/usr/local/share/cockpit/cockpit-avahi/restore.sh` | restore wrapper |
| `/etc/systemd/system/cockpit-avahi-restore.service` | oneshot restore service (at boot) |
| `/etc/systemd/system/avahi-daemon.service.d/cockpit-avahi.conf` | drop-in: `ExecStartPost` = restore after every avahi start |
| `/etc/avahi/services/cockpit-avahi-<name>.service` | the mDNS services (one per definition that has a type) |
| `/etc/avahi/hosts` (our lines only) | `name.domain → IP` static mappings |
| (no state file) | the table is parsed from `/etc/avahi/hosts` + the `cockpit-avahi-*.service` files themselves (since v26; older versions wrote `/etc/avahi/cockpit-avahi.json`, now ignored) |

## Fonts
The page is self-contained: it bundles the Red Hat fonts (RedHatText /
RedHatDisplay, the same files cockpit uses) in `package/fonts/`.
License: SIL Open Font License 1.1 — text in `package/fonts/OFL.txt`.

## Development

```sh
python3 tools/test_backend.py   # sandbox tests: list/save/remove/settings/restore
bash tools/test_install.sh      # verifies the release zip contents and install.sh stability
```

Project documentation in `.AGENTIC_PROGRAMMING/`, tasks in `issues/`.

#!/usr/bin/env python3
"""cockpit-avahi backend: CLI JSON per gestire avahi (mDNS).

Chiamato dalla UI cockpit (cockpit.spawn, superuser) e da restore.sh.
Una invocazione = un'operazione. Output: UNA riga JSON su stdout.
L'exit code e' sempre 0 (anche in errore): lo stato e' nel JSON
{"ok": true, ...} / {"ok": false, "error": "..."}.

Comandi:
    list                       elenco servizi + stato avahi
    save       '{"name","type","port","txt":[]}'
    remove     '{"name": "..."}'
    settings                               legge enable-ipv4/6 da avahi-daemon.conf
    set-settings '{"ipv4": bool, "ipv6": bool}'
    restore                    riscrive i .service dallo stato (idempotente)
    update-check               confronta VERSION con l'ultimo release GitHub
    update                     scarica e esegue l'install.sh dell'ultimo release

Override env (usati solo dai test in sandbox):
    AVAHI_COCKPIT_STATE         path stato json
    AVAHI_COCKPIT_SERVICES_DIR  dir dei .service
    AVAHI_COCKPIT_CONF          path avahi-daemon.conf
    AVAHI_COCKPIT_NO_SYSTEMCTL  =1: non chiamare systemctl (test)
    AVAHI_COCKPIT_VERSION       versione installata (default: costante VERSION)
    AVAHI_COCKPIT_UPDATE_REPO   owner/repo (default: costante UPDATE_REPO)
    AVAHI_COCKPIT_UPDATE_API    url API release (default: api.github.com)
"""

import json
import os
import re
import subprocess
import sys
import urllib.request
from xml.sax.saxutils import escape

# ===== Costanti =====

STATE_FILE = os.environ.get("AVAHI_COCKPIT_STATE", "/etc/avahi/cockpit-avahi.json")
SERVICES_DIR = os.environ.get("AVAHI_COCKPIT_SERVICES_DIR", "/etc/avahi/services")
CONF_FILE = os.environ.get("AVAHI_COCKPIT_CONF", "/etc/avahi/avahi-daemon.conf")
NO_SYSTEMCTL = os.environ.get("AVAHI_COCKPIT_NO_SYSTEMCTL") == "1"

FILE_PREFIX = "cockpit-avahi-"          # solo i file con questo prefix sono nostri
UNIT = "avahi-daemon"

# VERSION/UPDATE_REPO vengono iniettate da tools/generate_install.sh (-V/-R)
# al momento della generazione di dist/install.sh. In dev restano i default.
VERSION = "dev"
UPDATE_REPO = ""

NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,63}$")
TYPE_RE = re.compile(r"^_[a-z0-9-]+\._(tcp|udp)$")
CONF_KEY_RE = {
    "ipv4": re.compile(r"^\s*#?\s*enable-ipv4\s*=\s*(\S+)\s*$"),
    "ipv6": re.compile(r"^\s*#?\s*enable-ipv6\s*=\s*(\S+)\s*$"),
}

# ===== Util base =====


def ok(**kw):
    result = {"ok": True}
    result.update(kw)
    return result


def err(message, **kw):
    result = {"ok": False, "error": message}
    result.update(kw)
    return result


def out(result):
    # Una riga JSON, sempre exit 0: l'errore e' nei dati, non nell'exit code.
    print(json.dumps(result))


def run_systemctl(args):
    # Ritorna (exit_code, output). In sandbox: (1, "systemctl disabilitato").
    if NO_SYSTEMCTL:
        return 1, "systemctl disabilitato (test)"
    try:
        p = subprocess.run(["systemctl"] + args, capture_output=True, text=True, timeout=60)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)


# ===== Stato json =====


def load_state():
    # Stato assente/rotto = elenco vuoto (sentinella).
    try:
        with open(STATE_FILE) as f:
            data = json.load(f)
        services = data.get("services")
        if isinstance(services, list):
            return {"services": services}
    except (OSError, ValueError):
        pass
    return {"services": []}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE) or ".", exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)
        f.write("\n")


# ===== File .service =====


def slug(name):
    s = re.sub(r"[^a-zA-Z0-9_-]", "-", name).strip("-") or "service"
    return FILE_PREFIX + s + ".service"


def service_xml(name, service_type, port, txt):
    lines = [
        '<?xml version="1.0" standalone=\'yes\'?>',
        '<!DOCTYPE service-group SYSTEM "avahi-service.dtd">',
        '<service-group>',
        f'  <name>{escape(name)}</name>',
        '  <service>',
        f'    <type>{service_type}</type>',
        f'    <port>{port}</port>',
    ]
    for t in txt:
        lines.append(f"    <txt-record>{escape(t)}</txt-record>")
    lines += ["  </service>", "</service-group>", ""]
    return "\n".join(lines)


def file_path(name):
    return os.path.join(SERVICES_DIR, slug(name))


def write_service(name, service_type, port, txt):
    # Write atomico: file temporaneo nella stessa dir, poi rename.
    path = file_path(name)
    os.makedirs(SERVICES_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(service_xml(name, service_type, port, txt))
    os.replace(tmp, path)
    return path


def remove_service(name):
    # Rimuovi solo file con il nostro prefix: mai toccare .service altrui.
    path = file_path(name)
    if path.startswith(SERVICES_DIR + os.sep) and os.path.basename(path).startswith(FILE_PREFIX):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    return path


# ===== Validazione =====


def validate(name, service_type, port, txt):
    if not isinstance(name, str) or not NAME_RE.match(name):
        return err("Nome non valido: usa 1-63 caratteri alfanumerici, punto, trattino o underscore.")
    if not isinstance(service_type, str) or not TYPE_RE.match(service_type):
        return err("Type non valido: formato _nome._tcp o _nome._udp (es. _http._tcp).")
    if isinstance(port, bool) or not isinstance(port, int):
        try:
            port = int(port)
        except (TypeError, ValueError):
            return err("Porta non valida.")
    if port < 1 or port > 65535:
        return err("Porta fuori intervallo (1-65535).")
    if txt is None:
        txt = []
    if not isinstance(txt, list):
        return err("TXT records: atteso un elenco.")
    for t in txt:
        if not isinstance(t, str) or not t.strip():
            return err("Ogni TXT record deve essere una stringa non vuota.")
        if "\n" in t or len(t) > 255:
            return err("TXT record troppo lungo o con a capo.")
    return {"ok": True, "name": name, "type": service_type, "port": port, "txt": txt}


# ===== Avahi (systemctl) =====


def avahi_status():
    # Ritorna {"running": bool, "enabled": bool} — dati grezzi, senza errori.
    if NO_SYSTEMCTL:
        return {"running": False, "enabled": False}
    c, _ = run_systemctl(["is-active", UNIT])
    c2, _ = run_systemctl(["is-enabled", UNIT])
    return {"running": (c == 0), "enabled": (c2 == 0)}


def ensure_avahi(status, restart=False):
    # Best-effort: porta avahi allo stato giusto dopo modifiche. Ritorna una nota.
    if NO_SYSTEMCTL:
        return None
    verb = "restart" if (restart and status["running"]) else ("start" if not status["running"] else "reload")
    if verb == "restart":
        # I file .service sono watchati via inotify (hot reload), ma i settings
        # (ipv4/ipv6) richiedono un vero restart.
        c, o = run_systemctl(["restart", UNIT])
    elif verb == "start":
        c, o = run_systemctl(["start", UNIT])
    else:
        c, o = run_systemctl(["reload", UNIT])
        if c != 0:
            c, o = run_systemctl(["restart", UNIT])
    if c != 0:
        return f"avahi: {verb} fallito: {o}"
    return None


# ===== Settings (avahi-daemon.conf) =====


def parse_conf_bool(text, which):
    # Valore corrente: riga attiva > riga commentata > default (yes).
    for line in reversed(text.splitlines()):
        m = CONF_KEY_RE[which].match(line)
        if m:
            return m.group(1).lower() != "no"
    return True


def get_settings():
    try:
        with open(CONF_FILE) as f:
            text = f.read()
    except OSError:
        return {"ipv4": True, "ipv6": True, "file_missing": True}
    return {"ipv4": parse_conf_bool(text, "ipv4"),
            "ipv6": parse_conf_bool(text, "ipv6"),
            "file_missing": False}


def set_conf_bool(text, which, value):
    # Sostituisce la riga enable-ipvN (commentata o no) oppure la appende in [server].
    lines = text.splitlines()
    new_line = f"enable-{which} = {'yes' if value else 'no'}"
    out_lines = []
    found = False
    for line in lines:
        m = CONF_KEY_RE[which].match(line)
        if m and not found:
            out_lines.append(new_line)
            found = True
        else:
            out_lines.append(line)
    if found:
        return "\n".join(out_lines) + "\n"
    # Nessuna riga: appendi dentro (o crea) la sezione [server].
    for i, line in enumerate(out_lines):
        if line.strip() == "[server]":
            out_lines.insert(i + 1, new_line)
            return "\n".join(out_lines) + "\n"
    out_lines += ["", "[server]", new_line]
    return "\n".join(out_lines) + "\n"


# ===== Comandi =====


def cmd_list():
    state = load_state()
    services = [{"name": s.get("name"), "type": s.get("type"), "port": s.get("port"),
                 "txt": s.get("txt") or [], "file": s.get("file") or slug(s.get("name", ""))}
                for s in state["services"] if isinstance(s, dict) and s.get("name")]
    return ok(services=services, avahi=avahi_status())


def cmd_save(args):
    v = validate(args.get("name"), args.get("type"), args.get("port"), args.get("txt"))
    if not v["ok"]:
        return err(v["error"])
    state = load_state()
    for s in state["services"]:
        if s.get("type") == v["type"] and s.get("name") == v["name"]:
            return err("Un servizio con lo stesso nome e type esiste gia'.")
    path = write_service(v["name"], v["type"], v["port"], v["txt"])
    state["services"].append({"name": v["name"], "type": v["type"],
                              "port": v["port"], "txt": v["txt"], "file": path})
    save_state(state)
    note = ensure_avahi(avahi_status())
    return ok(message=f"Servizio {v['name']} salvato.", note=note, avahi=avahi_status())


def cmd_remove(args):
    name = args.get("name")
    if not isinstance(name, str):
        return err("Manca 'name'.")
    state = load_state()
    for i, s in enumerate(state["services"]):
        if s.get("name") == name:
            remove_service(name)
            state["services"].pop(i)
            save_state(state)
            note = ensure_avahi(avahi_status())
            return ok(message=f"Servizio {name} rimosso.", note=note, avahi=avahi_status())
    return err("Servizio non trovato.", name=name)


def cmd_settings():
    return ok(**get_settings())


def cmd_set_settings(args):
    # Imposta SOLO le chiavi passate (l'altra chiave resta com'era).
    for key in ("ipv4", "ipv6"):
        if key in args and not isinstance(args[key], bool):
            return err(f"{key} deve essere true/false.")
    try:
        with open(CONF_FILE) as f:
            text = f.read()
        os.makedirs(os.path.dirname(CONF_FILE) or ".", exist_ok=True)
    except OSError:
        text = ""
        os.makedirs(os.path.dirname(CONF_FILE) or ".", exist_ok=True)
    if "ipv4" in args:
        text = set_conf_bool(text, "ipv4", args["ipv4"])
    if "ipv6" in args:
        text = set_conf_bool(text, "ipv6", args["ipv6"])
    with open(CONF_FILE, "w") as f:
        f.write(text)
    # ipv4/ipv6 cambiano il binding: serve un vero restart se il daemon gira.
    note = ensure_avahi(avahi_status(), restart=True)
    return ok(message="Impostazioni salvate.", note=note, **get_settings(), avahi=avahi_status())


def cmd_restore():
    # Chiamato da systemd (ExecStartPost / unit boot): idempotente, mai "in errore".
    state = load_state()
    restored = 0
    for s in state["services"]:
        name, t = s.get("name"), s.get("type")
        if not name or not t or "port" not in s:
            continue
        path = write_service(name, t, s["port"], s.get("txt") or [])
        s["file"] = path
        restored += 1
    save_state(state)
    note = ensure_avahi(avahi_status())
    return ok(message=f"{restored} servizi riapplicati.", note=note, avahi=avahi_status())


# ===== Aggiornamenti =====


def installed_version():
    return os.environ.get("AVAHI_COCKPIT_VERSION", VERSION)


def update_repo():
    return os.environ.get("AVAHI_COCKPIT_UPDATE_REPO", UPDATE_REPO)


def update_api_url():
    return os.environ.get(
        "AVAHI_COCKPIT_UPDATE_API",
        "https://api.github.com/repos/%s/releases/latest" % update_repo())


def fetch(url, timeout=30):
    # Ritorna (data_bytes, None) oppure (None, errore). HTTPS/urllib stdlib.
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read(), None
    except Exception as e:  # noqa: BLE001 — l'errore e' dati
        return None, str(e)


def latest_release():
    # Ritorna (json_release, errore). Legge l'API "releases/latest".
    data, e = fetch(update_api_url())
    if e:
        return None, e
    try:
        return json.loads(data), None
    except ValueError as ve:
        return None, f"JSON non valido: {ve}"


def latest_asset_url(release):
    # asset install.sh del release: url di download diretto.
    for a in (release.get("assets") or []):
        if a.get("name") == "install.sh" and a.get("browser_download_url"):
            return a["browser_download_url"]
    return None


def as_int(v):
    try:
        return int(str(v).strip().lstrip("v"))
    except (TypeError, ValueError):
        return None


def version_on_disk():
    # La VERSION del backend che e' su disco (dopo un update puo' essere cambiata).
    me = os.path.abspath(__file__)
    try:
        with open(me) as f:
            m = re.search(r'^VERSION = "([^"]+)"', f.read(), re.MULTILINE)
        if m:
            return m.group(1)
    except OSError:
        pass
    return installed_version()


def cmd_update_check():
    if not update_repo():
        return ok(update_available=False, configured=False, installed=installed_version())
    release, e = latest_release()
    if e:
        # Errore di rete: non un fallimento, la pagina semplicemente non mostra il banner.
        return ok(update_available=False, configured=True, installed=installed_version(), error=e)
    latest = as_int(release.get("tag_name"))
    cur = as_int(installed_version())
    # Installata "dev" (o non numerica) ⇒ se esiste un release, c'e' l'aggiornamento.
    available = True if cur is None else (latest is not None and latest > cur)
    return ok(update_available=available, configured=True,
              installed=installed_version(), latest=latest,
              download_url=latest_asset_url(release) if release else None)


def cmd_update(args):
    if not update_repo():
        return err("Aggiornamenti non configurati (manca l'owner/repo GitHub).")
    release, e = latest_release()
    if e:
        return err(f"Letto release non riuscito: {e}")
    url = latest_asset_url(release)
    if not url:
        return err("Asset install.sh non trovato nel release.")
    data, e = fetch(url, timeout=120)
    if e:
        return err(f"Download install.sh fallito: {e}")
    tmp = os.path.join("/tmp", f"cockpit-avahi-update-{os.getpid()}.sh")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o755)
        p = subprocess.run(["bash", tmp], capture_output=True, text=True, timeout=300)
        tail = (p.stdout + p.stderr).strip().splitlines()
        tail = " | ".join(tail[-3:])
        if p.returncode != 0:
            return err(f"Installer fallito (rc={p.returncode}): {tail}")
        return ok(message=f"Aggiornato a {release.get('tag_name')}. {tail}",
                  version=version_on_disk())
    except (OSError, subprocess.SubprocessError) as ex:
        return err(f"Esecuzione installer fallita: {ex}")
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


# ===== Main =====

COMMANDS = {
    "list": cmd_list,
    "save": cmd_save,
    "remove": cmd_remove,
    "settings": cmd_settings,
    "set-settings": cmd_set_settings,
    "restore": cmd_restore,
    "update-check": cmd_update_check,
    "update": cmd_update,
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        out(err("Uso: backend.py <list|save|remove|settings|set-settings|restore|update-check|update> [json]"))
        return
    cmd = sys.argv[1]
    args = {}
    if len(sys.argv) > 2:
        try:
            args = json.loads(sys.argv[2])
        except ValueError as e:
            out(err(f"Argomenti JSON non validi: {e}"))
            return
        if not isinstance(args, dict):
            out(err("Argomenti: atteso un oggetto JSON."))
            return
    handler = COMMANDS[cmd]
    try:
        if cmd in ("list", "settings", "restore", "update-check"):
            out(handler())
        else:
            out(handler(args))
    except Exception as e:  # noqa: BLE001 — l'errore e' dati, va dentro il JSON
        out(err(f"{cmd} fallito: {e}"))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""cockpit-avahi backend: CLI JSON per gestire avahi (mDNS).

Chiamato dalla UI cockpit (cockpit.spawn, superuser) e da restore.sh.
Una invocazione = un'operazione. Output: UNA riga JSON su stdout.
L'exit code e' sempre 0 (anche in errore): lo stato e' nel JSON
{"ok": true, ...} / {"ok": false, "error": "..."}.

Comandi:
    list                       elenco servizi + stato avahi
    save       '{"name","ip","type","port","txt":[]}'
                   ip e type opzionali (ma almeno uno); type => port obbligatorio
    remove     '{"name": "..."}'
    settings                               legge use-ipv4/6 da avahi-daemon.conf
    set-settings '{"ipv4": bool, "ipv6": bool}'
    restore                    riscrive i .service + hosts dallo stato (idempotente)
    update-check               confronta VERSION con l'ultimo release GitHub
    update                     scarica e esegue l'install.sh dell'ultimo release

Override env (usati solo dai test in sandbox):
    AVAHI_COCKPIT_STATE         path stato json
    AVAHI_COCKPIT_SERVICES_DIR  dir dei .service
    AVAHI_COCKPIT_CONF          path avahi-daemon.conf
    AVAHI_COCKPIT_HOSTS         path /etc/avahi/hosts
    AVAHI_COCKPIT_NO_SYSTEMCTL  =1: non chiamare systemctl (test)
    AVAHI_COCKPIT_VERSION       versione installata (default: costante VERSION)
    AVAHI_COCKPIT_UPDATE_REPO   owner/repo (default: costante UPDATE_REPO)
    AVAHI_COCKPIT_UPDATE_API    url API release (default: api.github.com)
"""

import ipaddress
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
HOSTS_FILE = os.environ.get("AVAHI_COCKPIT_HOSTS", "/etc/avahi/hosts")
NO_SYSTEMCTL = os.environ.get("AVAHI_COCKPIT_NO_SYSTEMCTL") == "1"

FILE_PREFIX = "cockpit-avahi-"          # solo i file con questo prefix sono nostri
UNIT = "avahi-daemon"

# VERSION/UPDATE_REPO vengono iniettate da tools/generate_install.sh (-V/-R)
# al momento della generazione di dist/install.sh. In dev restano i default.
VERSION = "dev"
UPDATE_REPO = ""

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,62}$")
DOMAIN_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                       r"(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
TYPE_RE = re.compile(r"^_[a-z0-9-]+\._(tcp|udp)$")
# Sintassi [server] di avahi-daemon.conf — ESATTA, da fonti avahi (issue 17/19):
# ini-file-parser.c: trim SOLO " \t" a sinistra della riga; chiave = testo fino
# al primo '=' SENZA trim -> "use-ipv6 " (con spazio) NON e' una chiave valida e
# fa CRASHARE avahi ("Invalid configuration key", exit 255). main.c: chiave
# sconosciuta in [server] = FATAL (non e' ignorata); is_yes(valore) = primo
# carattere in y/Y/1/t/T. enable-ipvN e' legacy (< 0.7) ed e' pure FATAL sui
# daemon moderni; la leggiamo comunque per mostrare l'intento del file.
CONF_KEY_LOOSE = {   # writer: deve trovare ANCHE le righe rotte (con spazi)
    "ipv4": re.compile(r"^[ \t]*(?:use|enable)-ipv4[ \t]*="),
    "ipv6": re.compile(r"^[ \t]*(?:use|enable)-ipv6[ \t]*="),
}


def _avahi_bool(line, key):
    # Stessa semantica di avahi: lstrip " \t", poi la riga deve iniziare con
    # "key=" (zero spazi tra chiave e '='), valore = primo carattere y/1/t.
    # Ritorna None se la riga non e' un assegnamento di 'key'.
    s = line.lstrip(" \t")
    if not s.startswith(key + "="):
        return None
    val = s[len(key) + 1:]
    return val[:1].lower() in ("y", "1", "t")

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
            return {"services": migrate_state(services)}
    except (OSError, ValueError):
        pass
    return {"services": []}


def migrate_state(services):
    # v25: gli entry v24 non hanno "domain" (il plugin appendeva .local da
    # solo). Ri-deriviamo: split alla prima punto ("test.local" →
    # name=test domain=local; "test" → domain=local). Issue 23.
    for s in services:
        if not isinstance(s, dict) or "domain" in s:
            continue
        name = s.get("name")
        if not isinstance(name, str) or not name:
            continue
        if "." in name:
            short, dom = name.split(".", 1)
            if short:
                s["name"], s["domain"] = short, dom
                continue
        s["domain"] = "local"
    # issue 24: la migrazione può generare DUE entry con lo stesso nome
    # completo (v24: "test" + "test.local" → entrambi test.local) → tabella
    # con righe duplicate (una con IP, una con dash). Dedup: si fondono,
    # vince il primo valore non-nullo (ordine di stato). Idempotente.
    seen = {}
    out = []
    for s in services:
        if not isinstance(s, dict) or not s.get("name"):
            continue
        fn = full_name(s)
        if fn in seen:
            for k in ("ip", "type", "port"):
                if seen[fn].get(k) is None and s.get(k) is not None:
                    seen[fn][k] = s[k]
            seen[fn]["txt"] = seen[fn].get("txt") or s.get("txt") or []
            continue
        seen[fn] = s
        out.append(s)
    return out


def full_name(entry):
    # Nome completo pubblicato = name.domain (issue 23: niente .local
    # automatico, il dominio lo sceglie l'utente, default local).
    return f"{entry['name']}.{entry.get('domain') or 'local'}"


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


def file_path(full):
    return os.path.join(SERVICES_DIR, slug(full))


def write_service(full, name, service_type, port, txt):
    # Write atomico: file temporaneo nella stessa dir, poi rename.
    path = file_path(full)
    os.makedirs(SERVICES_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(service_xml(name, service_type, port, txt))
    os.replace(tmp, path)
    return path


def remove_service(full):
    # Rimuovi solo file con il nostro prefix: mai toccare .service altrui.
    path = file_path(full)
    if path.startswith(SERVICES_DIR + os.sep) and os.path.basename(path).startswith(FILE_PREFIX):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    return path


def sync_entry_files(entry):
    # Allinea il .service all'entry: type presente → scrivi, assente →
    # rimuovi il file (anche se l'entry ha un IP: .service senza type
    # non esiste in avahi). <name> nel file è il nome CORTO (instance
    # name mDNS), il filename usa il nome completo.
    full = full_name(entry)
    if entry.get("type"):
        entry["file"] = write_service(full, entry["name"], entry["type"],
                                      entry["port"], entry.get("txt") or [])
    else:
        entry["file"] = None
        remove_service(full)


# ===== /etc/avahi/hosts (mappature name -> IP) =====


def hosts_line(ip, full):
    # Forma esatta che scriviamo: "IP nome.domain" (man avahi.hosts(5)).
    return f"{ip} {full}"


def sync_hosts(state, extra_old_lines=None):
    # Riscrive SOLO le righe nostre (testo esatto, derivato dallo stato)
    # e non tocca il resto del file (commenti, righe manuali dell'utente).
    # Idempotente: riga nostra mancante (cancellata a mano) → ri-aggiunta.
    target = [hosts_line(s["ip"], full_name(s)) for s in state["services"]
              if isinstance(s, dict) and s.get("ip")]
    target = [t.strip() for t in target]
    to_remove = set(target)
    for l in (extra_old_lines or []):
        if l:
            to_remove.add(l.strip())
    try:
        with open(HOSTS_FILE) as f:
            existing = f.readlines()
    except OSError:
        existing = []
    kept = [l for l in existing if l.strip() not in to_remove]
    kept_set = {l.strip() for l in kept}
    for t in target:
        if t not in kept_set:
            kept.append(t + "\n")
            kept_set.add(t)
    if kept == existing:
        return
    os.makedirs(os.path.dirname(HOSTS_FILE) or ".", exist_ok=True)
    with open(HOSTS_FILE, "w") as f:
        f.writelines(kept)


# ===== Validazione =====


def validate_entry(name, domain, ip, service_type, port, txt):
    # Entry = nome + dominio + (ip e/o type). Avahi non sa pubblicare una
    # .service senza type né una riga hosts senza IP: senza type l'unica
    # cosa pubblicabile è la riga hosts name.domain -> IP (man avahi.hosts(5)).
    # Entry name-only = segnaposto salvato nello stato, non pubblica nulla
    # finché non gli si aggiunge IP e/o type (issue 21).
    if not isinstance(name, str) or not NAME_RE.match(name):
        return err("Invalid name: 1-63 characters, alphanumeric, dash or underscore "
                   "(no dots: the domain has its own field).")
    if domain is None or not isinstance(domain, str):
        domain = "local"
    domain = domain.strip().lower()
    if not DOMAIN_RE.match(domain) or len(domain) > 253:
        return err("Invalid domain: letters, digits, dashes and dots only "
                   "(e.g. local, corp, example.net). Empty = local.")
    if ip is not None:
        if not isinstance(ip, str):
            return err("IP address must be a string.")
        ip = ip.strip()
        if ip:
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                return err("Invalid IP address: use a valid IPv4 or IPv6 address.")
        else:
            ip = None
    if service_type is not None and isinstance(service_type, str) and not service_type.strip():
        service_type = None
    if service_type is None:
        # Senza type niente port/txt (non avrebbe senso). IP opzionale:
        # senza IP l'entry è un segnaposto (issue 21).
        if port not in (None, "") or (txt or []):
            return err("Port and TXT records need a type.")
        return {"ok": True, "name": name, "domain": domain, "ip": ip,
                "type": None, "port": None, "txt": []}
    if not isinstance(service_type, str) or not TYPE_RE.match(service_type):
        return err("Invalid type: format _name._tcp or _name._udp (e.g. _http._tcp).")
    try:
        port = int(port)
    except (TypeError, ValueError):
        return err("Port is required when a type is set.")
    if port < 1 or port > 65535:
        return err("Port out of range (1-65535).")
    if txt is None:
        txt = []
    if not isinstance(txt, list):
        return err("TXT records: expected a list.")
    for t in txt:
        if not isinstance(t, str) or not t.strip():
            return err("Each TXT record must be a non-empty string.")
        if "\n" in t or len(t) > 255:
            return err("TXT record too long or contains a newline.")
    return {"ok": True, "name": name, "domain": domain, "ip": ip,
            "type": service_type, "port": port, "txt": txt}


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
        return f"avahi: {verb} failed: {o}"
    return None


# ===== Settings (avahi-daemon.conf) =====


def parse_conf_bool(text, which):
    # Stessa semantica di avahi-daemon: scansione top-down, l'ULTIMA riga attiva
    # vince, i commenti sono ignorati, default = yes (issue 15/17/19).
    last_use = None
    last_enable = None
    for line in text.splitlines():
        v = _avahi_bool(line, f"use-{which}")
        if v is not None:
            last_use = v
            continue
        v = _avahi_bool(line, f"enable-{which}")
        if v is not None:
            last_enable = v
    if last_use is not None:
        return last_use
    if last_enable is not None:
        return last_enable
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
    # Normalizza alla forma "use-ipvN=val" (SENZA spazi: con gli spazi avahi
    # va in crash — issue 19). Sostituisce la prima riga trovata (moderna o
    # legacy, con o senza spazi), ripulisce le altre righe duplicate rotte e,
    # se nessuna, appende in [server]. Non tocca i commenti (issue 17).
    val = f"use-{which}={'yes' if value else 'no'}"
    lines = text.splitlines()
    rx = CONF_KEY_LOOSE[which]
    replaced = False
    for i, line in enumerate(lines):
        if not rx.match(line):
            continue
        key = line.partition("=")[0]
        if not replaced:
            lines[i] = val
            replaced = True
        elif key != key.rstrip(" \t"):
            # riga duplicata ROTTA (spazio prima di '='): ripulita, altrimenti
            # avahi muore; le duplicate valide restano (avahi: ultima vince).
            lines[i] = f"use-{which}={line.partition('=')[2].strip()}"
    if not replaced:
        # Nessuna riga attiva: appendi dentro (o crea) la sezione [server].
        for i, line in enumerate(lines):
            if line.strip() == "[server]":
                lines.insert(i + 1, val)
                return "\n".join(lines) + "\n"
        lines += ["", "[server]", val]
    return "\n".join(lines) + "\n"


# ===== Comandi =====


def journal_pub_errors(fulls):
    # Ultima riga per hostname statico dal journal di avahi: rende visibili
    # i fallimenti di pubblicazione (es. "Local name collision", issue 22)
    # nella tabella. journalctl assente/errore → {} (non bloccante).
    if not fulls or NO_SYSTEMCTL:
        return {}
    try:
        p = subprocess.run(["journalctl", "-u", UNIT, "-q", "--no-pager",
                            "--lines", "2000"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return {}
    if p.returncode != 0:
        return {}
    wanted = set(fulls)
    last = {}
    for line in p.stdout.splitlines():
        m = re.match(r"^.*Static host name (\S+): (.*)$", line)
        if m and m.group(1) in wanted:
            last[m.group(1)] = m.group(2)
    return last


def cmd_list():
    state = load_state()
    entries = [s for s in state["services"] if isinstance(s, dict) and s.get("name")]
    pub_errors = journal_pub_errors([full_name(s) for s in entries])
    services = [{"name": full_name(s), "domain": s.get("domain") or "local",
                 "ip": s.get("ip"), "type": s.get("type"),
                 "port": s.get("port"), "txt": s.get("txt") or [],
                 "error": pub_errors.get(full_name(s)),
                 "file": s.get("file") or slug(full_name(s))}
                for s in entries]
    return ok(services=services, avahi=avahi_status())


def cmd_save(args):
    v = validate_entry(args.get("name"), args.get("domain"), args.get("ip"),
                       args.get("type"), args.get("port"), args.get("txt"))
    if not v["ok"]:
        return err(v["error"])
    state = load_state()
    # Nome completo (name.domain) = chiave unica: stesso nome = aggiornamento
    # in place.
    full = f"{v['name']}.{v['domain']}"
    old = next((s for s in state["services"] if full_name(s) == full), None)
    old_line = hosts_line(old["ip"], full) if old and old.get("ip") else None
    if old is None:
        entry = {"name": v["name"], "domain": v["domain"], "ip": v["ip"],
                 "type": v["type"], "port": v["port"], "txt": v["txt"], "file": None}
        state["services"].append(entry)
    else:
        entry = old
        entry.update(name=v["name"], domain=v["domain"], ip=v["ip"],
                     type=v["type"], port=v["port"], txt=v["txt"])
    sync_entry_files(entry)
    new_line = hosts_line(v["ip"], full) if v["ip"] else None
    sync_hosts(state, extra_old_lines=[l for l in (old_line, new_line) if l]
              if old_line else None)
    save_state(state)
    note = ensure_avahi(avahi_status())
    return ok(message=f"Service {full} saved.", note=note, avahi=avahi_status())


def cmd_remove(args):
    name = args.get("name")   # nome COMPLETO (name.domain)
    if not isinstance(name, str):
        return err("Missing 'name'.")
    state = load_state()
    for i, s in enumerate(state["services"]):
        if full_name(s) == name:
            if s.get("type"):
                remove_service(name)
            old_line = hosts_line(s["ip"], name) if s.get("ip") else None
            state["services"].pop(i)
            save_state(state)
            sync_hosts(state, extra_old_lines=[old_line] if old_line else None)
            note = ensure_avahi(avahi_status())
            return ok(message=f"Service {name} removed.", note=note, avahi=avahi_status())
    return err("Service not found.", name=name)


def cmd_settings():
    return ok(**get_settings())


def cmd_set_settings(args):
    # Imposta SOLO le chiavi passate (l'altra chiave resta com'era).
    for key in ("ipv4", "ipv6"):
        if key in args and not isinstance(args[key], bool):
            return err(f"{key} must be true/false.")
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
    return ok(message="Settings saved.", note=note, **get_settings(), avahi=avahi_status())


def rewrite_all_services(state):
    # Riscrive tutti i .service + sync hosts dallo stato (idempotente).
    # Ritorna il conteggio dei .service. Pulisce anche gli orphan nostri.
    restored = 0
    expected = set()
    for s in state["services"]:
        name, t = s.get("name"), s.get("type")
        if not name:
            continue
        if t and "port" in s:
            path = write_service(full_name(s), name, t, s["port"], s.get("txt") or [])
            s["file"] = path
            expected.add(os.path.basename(path))
            restored += 1
        else:
            s["file"] = None
    cleanup_orphans(expected)
    sync_hosts(state)
    return restored


def cleanup_orphans(expected):
    # Rimuove i .service NOSTRI (prefix) non più corrispondenti allo stato
    # (es. filename vecchio dopo un rename). Mai file altrui.
    try:
        files = os.listdir(SERVICES_DIR)
    except OSError:
        return
    for f in files:
        if f.startswith(FILE_PREFIX) and f.endswith(".service") and f not in expected:
            try:
                os.remove(os.path.join(SERVICES_DIR, f))
            except OSError:
                pass


def cmd_restore():
    # Install/boot/manuale: idempotente, mai "in errore". Fa anche ensure_avahi.
    state = load_state()
    restored = rewrite_all_services(state)
    save_state(state)
    note = ensure_avahi(avahi_status())
    return ok(message=f"{restored} service(s) restored.", note=note, avahi=avahi_status())


def cmd_restore_files():
    # ExecStartPost di avahi-daemon STESSO (issue 18): riscrive SOLO i file.
    # Mai ensure_avahi/systemctl: siamo dentro l'avvio del servizio che
    # systemd sta facendo partire — ri-entrare lo fa fallire/ciclarlo.
    state = load_state()
    restored = rewrite_all_services(state)
    save_state(state)
    return ok(message=f"{restored} service(s) restored.")


# ===== Aggiornamenti =====


def installed_version():
    return os.environ.get("AVAHI_COCKPIT_VERSION", VERSION)


def update_repo():
    return os.environ.get("AVAHI_COCKPIT_UPDATE_REPO", UPDATE_REPO)


def update_api_url():
    return os.environ.get(
        "AVAHI_COCKPIT_UPDATE_API",
        "https://api.github.com/repos/%s/releases/latest" % update_repo())


def cache_dir():
    # Install.sh in cache: scaricato dal check, usato dall'update. Overridable per i test.
    return os.environ.get("AVAHI_COCKPIT_UPDATE_CACHE") or \
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "updates")


def cache_path():
    return os.path.join(cache_dir(), "install-latest.sh")


def download_to_cache(url):
    # Scarica install.sh nel cache. Ritorna (path|None, errore).
    data, e = fetch(url, timeout=120)
    if e:
        return None, e
    try:
        os.makedirs(cache_dir(), exist_ok=True)
        with open(cache_path(), "wb") as f:
            f.write(data)
        os.chmod(cache_path(), 0o755)
        return cache_path(), None
    except OSError as ex:
        return None, str(ex)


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
        return None, f"Invalid JSON: {ve}"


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
        return ok(update_available=False, configured=False, installed=installed_version(),
                  error="update repo not configured")
    release, e = latest_release()
    if e:
        # Errore di rete: non un fallimento, la pagina semplicemente non mostra il banner.
        return ok(update_available=False, configured=True, installed=installed_version(), error=e)
    latest = as_int(release.get("tag_name"))
    cur = as_int(installed_version())
    # Installata "dev" (o non numerica) ⇒ se esiste un release, c'e' l'aggiornamento.
    available = True if cur is None else (latest is not None and latest > cur)
    resp = dict(update_available=available, configured=True,
                installed=installed_version(), latest=latest,
                download_url=latest_asset_url(release) if release else None,
                cached=False)
    if available and resp["download_url"]:
        # Pre-scarico nel cache: al click su Install non serve piu' la rete.
        path, e2 = download_to_cache(resp["download_url"])
        resp["cached"] = path is not None
        if e2:
            resp["cache_error"] = e2
    return ok(**resp)


def cmd_update(args):
    if not update_repo():
        return err("Updates not configured (GitHub owner/repo missing).")
    release, e = latest_release()
    if e and not os.path.exists(cache_path()):
        return err(f"Failed to read release: {e}")
    # Preferisce la copia in cache (già scaricata dal check); se non c'e', la scarica ora.
    if not os.path.exists(cache_path()):
        url = latest_asset_url(release) if release else None
        if not url:
            return err("install.sh asset not found in the release.")
        path, e2 = download_to_cache(url)
        if e2:
            return err(f"install.sh download failed: {e2}")
    try:
        p = subprocess.run(["bash", cache_path()], capture_output=True, text=True, timeout=300)
        tail = (p.stdout + p.stderr).strip().splitlines()
        tail = " | ".join(tail[-3:])
        if p.returncode != 0:
            return err(f"Installer failed (rc={p.returncode}): {tail}")
        return ok(message=f"Updated to {release.get('tag_name') if release else 'latest'}. {tail}",
                  version=version_on_disk())
    except (OSError, subprocess.SubprocessError) as ex:
        return err(f"Installer execution failed: {ex}")


# ===== Main =====

COMMANDS = {
    "list": cmd_list,
    "save": cmd_save,
    "remove": cmd_remove,
    "settings": cmd_settings,
    "set-settings": cmd_set_settings,
    "restore": cmd_restore,
    "restore-files": cmd_restore_files,
    "update-check": cmd_update_check,
    "update": cmd_update,
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        out(err("Usage: backend.py <list|save|remove|settings|set-settings|restore|restore-files|update-check|update> [json]"))
        return
    cmd = sys.argv[1]
    args = {}
    if len(sys.argv) > 2:
        try:
            args = json.loads(sys.argv[2])
        except ValueError as e:
            out(err(f"Invalid JSON arguments: {e}"))
            return
        if not isinstance(args, dict):
            out(err("Arguments: expected a JSON object."))
            return
    handler = COMMANDS[cmd]
    try:
        if cmd in ("list", "settings", "restore", "restore-files", "update-check"):
            out(handler())
        else:
            out(handler(args))
    except Exception as e:  # noqa: BLE001 — l'errore e' dati, va dentro il JSON
        out(err(f"{cmd} failed: {e}"))


if __name__ == "__main__":
    main()

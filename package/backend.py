#!/usr/bin/env python3
"""cockpit-avahi backend: CLI JSON per gestire avahi (mDNS).

Chiamato dalla UI cockpit (cockpit.spawn, superuser) e da restore.sh.
Una invocazione = un'operazione. Output: UNA riga JSON su stdout.
L'exit code e' sempre 0 (anche in errore): lo stato e' nel JSON
{"ok": true, ...} / {"ok": false, "error": "..."}.

Comandi:
    list                       elenco servizi + stato avahi
    save       '{"name","ip","type","port","txt":[]}'
                   ip e type opzionali (ma almeno uno); type => port obbligatorio;
                   'old' (nome completo precedente) opzionale = rename: rimuove
                   la riga hosts e il .service della vecchia chiave (issue 31)
    remove     '{"name": "..."}'
    settings                               legge use-ipv4/6 + enable-wide-area
    set-settings '{"ipv4": bool, "ipv6": bool, "wide_area": bool}'
    restore                    no-op (i file sono lo stato) + best-effort ensure_avahi
    update-check               confronta VERSION con l'ultimo release GitHub
    update                     scarica e esegue l'install.sh dell'ultimo release

Source of truth (issue 25): i FILE avahi, non un json. list = parse di
/etc/avahi/hosts + dei nostri .service; save/remove modificano quei file.

Override env (usati solo dai test in sandbox):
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
from xml.sax.saxutils import escape, unescape

# ===== Costanti =====

SERVICES_DIR = os.environ.get("AVAHI_COCKPIT_SERVICES_DIR", "/etc/avahi/services")
CONF_FILE = os.environ.get("AVAHI_COCKPIT_CONF", "/etc/avahi/avahi-daemon.conf")
HOSTS_FILE = os.environ.get("AVAHI_COCKPIT_HOSTS", "/etc/avahi/hosts")
NO_SYSTEMCTL = os.environ.get("AVAHI_COCKPIT_NO_SYSTEMCTL") == "1"

FILE_PREFIX = "cockpit-avahi-"          # solo i file con questo prefix sono nostri
UNIT = "avahi-daemon"
PUB_UNIT = "cockpit-avahi-noreverse"    # publisher -R (issue 28), PartOf di avahi
# Marker della riga hosts no-reverse: e' un COMMENT avahi (il daemon stripa il
# '#' prima del tokenize — static-hosts.c) quindi la riga resta valida per lui.
HOSTS_MARKER = "#cockpit-avahi-noreverse"

# VERSION/UPDATE_REPO vengono iniettate da tools/generate_install.sh (-V/-R)
# al momento della generazione di dist/install.sh. In dev restano i default.
VERSION = "dev"
UPDATE_REPO = ""

# Issue 35: il campo name della UI e' la parte variabile del nome completo
# (il suffisso .local e' fisso): puo' quindi avere PUNTI (test.a.b). Stesse
# regole dei label di DOMAIN_RE: prima char alfanumerica, poi alfanumerici/_- .
NAME_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9_-]{0,61}[A-Za-z0-9])?"
                     r"(\.[A-Za-z0-9]([A-Za-z0-9_-]{0,61}[A-Za-z0-9])?)*$")
# L'underscore è lecito (avahi: avahi_normalize_name lo tratta come carattere
# "proper", issue 34): prima char alfanumerica, poi alfanumerici/_- .
DOMAIN_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9_-]{0,61}[A-Za-z0-9])?"
                       r"(\.[A-Za-z0-9]([A-Za-z0-9_-]{0,61}[A-Za-z0-9])?)*$")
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
    "wide_area": re.compile(r"^[ \t]*enable-wide-area[ \t]*="),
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


# ===== Stato = i file avahi (issue 25) =====
# Niente json parallelo: la verità è /etc/avahi/hosts (IP per nome)
# + i nostri .service (type/port/txt). Cosa c'è nei file = cosa si vede
# in tabella = cosa pubblica avahi.

# NB: deve accettare TUTTO ciò che validate_entry scrive (issue 34: gli
# underscore nel nome erano salvati ma poi scartati dal parse → entry
# "sparite" dalla lista). Prima char alfanumerica, poi alfanumerici/_- .
HOSTS_NAME_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9_-]*[A-Za-z0-9])?"
                           r"(\.[A-Za-z0-9]([A-Za-z0-9_-]*[A-Za-z0-9])?)*$")


def _is_ip(tok):
    try:
        ipaddress.ip_address(tok)
        return True
    except ValueError:
        return False


def parse_hosts_file():
    # Righe "IP nome [nome2 ...]" (avahi.hosts(5) = formato /etc/hosts);
    # tollerato anche l'ordine "nome IP". Un entry per nome (nome completo
    # come scritto, punti inclusi). Righe senza IP o non valide → ignorate.
    entries = []
    try:
        with open(HOSTS_FILE) as f:
            lines = f.readlines()
    except OSError:
        return entries
    seen = set()
    for line in lines:
        line = line.strip()
        s = line.strip()
        if not s:
            continue
        # Riga no-reverse (issue 28): COMMENTO completo con marker — avahi la
        # ignora del tutto, la leggiamo noi per il publisher -R.
        nr = False
        if HOSTS_MARKER in s:
            nr = True
            s = s.replace(HOSTS_MARKER, "", 1).strip()
            if not s:
                continue
        elif s.startswith("#"):
            continue
        tokens = s.split()
        if len(tokens) < 2:
            continue
        if _is_ip(tokens[0]):
            ip, names = tokens[0], tokens[1:]
        elif _is_ip(tokens[-1]):
            ip, names = tokens[-1], tokens[:-1]
        else:
            continue
        for n in names:
            if n in seen or not HOSTS_NAME_RE.match(n):
                continue
            seen.add(n)
            entries.append({"name": n, "ip": ip, "noreverse": nr})
    return entries


def parse_services_dir():
    # I nostri .service (prefix) → {nome_completo: {type, port, txt}}.
    # File vecchi (v25) con <name> corto: il nome completo viene dal
    # filename (slug: "-" → "."), finché non ri-salvati.
    svc = {}
    try:
        files = os.listdir(SERVICES_DIR)
    except OSError:
        return svc
    for fn in files:
        if not (fn.startswith(FILE_PREFIX) and fn.endswith(".service")):
            continue
        try:
            with open(os.path.join(SERVICES_DIR, fn)) as f:
                text = f.read()
        except OSError:
            continue
        m = re.search(r"<name>(.*?)</name>", text, re.S)
        t = re.search(r"<type>(.*?)</type>", text, re.S)
        if not m or not t:
            continue
        name = unescape(m.group(1).strip())
        if "." not in name:
            base = fn[len(FILE_PREFIX):-len(".service")]
            if "-" in base:
                name = base.replace("-", ".")
        port_m = re.search(r"<port>(\d+)</port>", text)
        svc[name] = {
            "type": unescape(t.group(1).strip()),
            "port": int(port_m.group(1)) if port_m else None,
            "txt": [unescape(x.strip()) for x in
                    re.findall(r"<txt-record>(.*?)</txt-record>", text, re.S)],
        }
    return svc


def load_entries():
    # UNION hosts + .service, per nome completo (ordine: righe hosts,
    # poi .service senza riga hosts).
    by_full = {}
    for e in parse_hosts_file():
        by_full[e["name"]] = {"name": e["name"], "ip": e["ip"],
                              "type": None, "port": None, "txt": [],
                              "noreverse": e["noreverse"]}
    for full, s in parse_services_dir().items():
        e = by_full.setdefault(full, {"name": full, "ip": None,
                                     "type": None, "port": None, "txt": [],
                                     "noreverse": False})
        e.update(s)
    return list(by_full.values())


def write_hosts_line(full, ip, noreverse=False):
    # Upsert della riga per 'full': rimuove le righe che contengono quel
    # nome come hostname, poi aggiunge "IP full" (solo se ip), con il marker
    # no-reverse se la flag e' settata (issue 28). ip=None → semplice
    # rimozione. Il resto del file non si tocca.
    try:
        with open(HOSTS_FILE) as f:
            lines = f.readlines()
    except OSError:
        lines = []

    def line_names(l):
        t = l.replace(HOSTS_MARKER, "", 1).split()
        if len(t) >= 2 and _is_ip(t[0]):
            return t[1:]
        if len(t) >= 2 and _is_ip(t[-1]):
            return t[:-1]
        return []

    kept = [l for l in lines if full not in line_names(l)]
    if ip:
        # no-reverse: commento completo (marker + IP + nome) → avahi ignora
        # la riga, la pubblica la unit cockpit-avahi-noreverse (issue 28).
        kept.append((f"{HOSTS_MARKER} {ip} {full}" if noreverse
                    else f"{ip} {full}") + "\n")
    if kept != lines:
        os.makedirs(os.path.dirname(HOSTS_FILE) or ".", exist_ok=True)
        with open(HOSTS_FILE, "w") as f:
            f.writelines(kept)


# ===== Publisher no-reverse (issue 28) =====


def publisher_entries():
    # {nome: ip} delle righe hosts marcate no-reverse.
    return {e["name"]: e["ip"] for e in parse_hosts_file() if e["noreverse"]}


def sync_publisher(prev_nr):
    # Il set no-reverse {nome: ip} è cambiato → riavvia la unit publisher:
    # i processi vecchi muoiono col cgroup della unit, i nuovi ripartono
    # in parallelo. Confronto sulla mappa intera, NON sui soli nomi
    # (issue 37): cambiando solo l'IP la unit va riavviata comunque.
    # La unit è PartOf di avahi-daemon: segue i suoi stop/restart da sola.
    if NO_SYSTEMCTL:
        return None
    now_nr = publisher_entries()
    if now_nr == prev_nr:
        return None
    c, _ = run_systemctl(["is-active", PUB_UNIT])
    verb = "restart" if c == 0 else "start"
    c, o = run_systemctl([verb, PUB_UNIT])
    if c != 0:
        return f"no-reverse publisher: {verb} failed: {o}"
    return None


def publisher_alive(name, ip):
    # Il processo no-reverse ha cmdline ESATTA
    # "avahi-publish-address -R <nome> <ip>" → pgrep -fx sull'intera stringa.
    if NO_SYSTEMCTL:
        return True
    pat = f"avahi-publish-address -R {re.escape(name)} {re.escape(ip)}"
    try:
        p = subprocess.run(["pgrep", "-fx", pat],
                           capture_output=True, text=True, timeout=10)
        return p.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return True   # non verificabile: meglio non mostrare errore


def journal_noreverse_errors(fulls):
    # Ultima riga "collision/FAILED" per nome dal journal della unit publisher
    # (i processi avahi-publish-address loggano lì via stderr). journalctl
    # assente/errore → {}.
    if not fulls or NO_SYSTEMCTL:
        return {}
    try:
        p = subprocess.run(["journalctl", "-u", PUB_UNIT, "-q", "--no-pager",
                            "--lines", "2000"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return {}
    if p.returncode != 0:
        return {}
    wanted = set(fulls)
    last = {}
    for line in p.stdout.splitlines():
        for n in wanted:
            if n in line and re.search(r"collision|FAILED", line, re.I):
                last[n] = line.strip()
    return last


# ===== File .service =====


def slug(name):
    s = re.sub(r"[^a-zA-Z0-9_-]", "-", name).strip("-") or "service"
    return FILE_PREFIX + s + ".service"


def service_xml(name, service_type, port, txt):
    # name = nome COMPLETO (issue 25: i file sono lo stato, <name> deve
    # reggere il join con la riga hosts; pre-v25 faceva già così).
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


def write_service(full, service_type, port, txt):
    # Write atomico: file temporaneo nella stessa dir, poi rename.
    path = file_path(full)
    os.makedirs(SERVICES_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(service_xml(full, service_type, port, txt))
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


# ===== Validazione =====


def validate_entry(name, domain, ip, service_type, port, txt, noreverse=False):
    # Entry = nome + dominio + (ip E/O type). I file avahi sono lo stato
    # (issue 25): senza type né IP non c'è NIENTE da scrivere su disco,
    # quindi entry name-only = rifiutato (era il "segnaposto" del vecchio
    # stato json, issue 21).
    if not isinstance(name, str) or not NAME_RE.match(name) or len(name) > 253:
        return err("Invalid name: letters, digits, dashes, underscores and dots only "
                   "(e.g. webserver, test.a.b). The .local suffix is added automatically.")
    if domain is None or not isinstance(domain, str):
        domain = "local"
    domain = domain.strip().lower()
    if not DOMAIN_RE.match(domain) or len(domain) > 253:
        return err("Invalid domain: letters, digits, dashes, underscores and dots only "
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
    if noreverse is not False and noreverse is not True:
        noreverse = bool(noreverse)
    if noreverse and ip is None:
        return err("No reverse needs an IP address "
                   "(it applies to the name → IP mapping).")
    if service_type is None:
        # Senza type niente port/txt (non avrebbe senso).
        if port not in (None, "") or (txt or []):
            return err("Port and TXT records need a type.")
        if ip is None:
            return err("Specify at least an IP address or a type "
                       "(a name alone has nothing to publish).")
        return {"ok": True, "name": name, "domain": domain, "ip": ip,
                "type": None, "port": None, "txt": [],
                "noreverse": noreverse}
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
            "type": service_type, "port": port, "txt": txt,
            "noreverse": noreverse}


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


def parse_wide_area(text):
    # [publish] enable-wide-area: ultima riga ATTIVA vince (commenti
    # ignorati, stessa semantica di parse_conf_bool), default = no
    # (avahi-daemon.conf man page). issue 27.
    val = False
    for line in text.splitlines():
        v = _avahi_bool(line, "enable-wide-area")
        if v is not None:
            val = v
    return val


def get_settings():
    try:
        with open(CONF_FILE) as f:
            text = f.read()
    except OSError:
        return {"ipv4": True, "ipv6": True, "wide_area": False,
                "file_missing": True}
    return {"ipv4": parse_conf_bool(text, "ipv4"),
            "ipv6": parse_conf_bool(text, "ipv6"),
            "wide_area": parse_wide_area(text),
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


def set_conf_wide_area(text, value):
    # Stesse regole di set_conf_bool (forma pulita SENZA spazi — issue 19),
    # ma la chiave e' [publish] enable-wide-area (issue 27).
    val = f"enable-wide-area={'yes' if value else 'no'}"
    lines = text.splitlines()
    rx = CONF_KEY_LOOSE["wide_area"]
    replaced = False
    for i, line in enumerate(lines):
        if not rx.match(line):
            continue
        key = line.partition("=")[0]
        if not replaced:
            lines[i] = val
            replaced = True
        elif key != key.rstrip(" \t"):
            # riga duplicata ROTTA (spazio prima di '='): ripulita.
            lines[i] = f"enable-wide-area={line.partition('=')[2].strip()}"
    if not replaced:
        # Nessuna riga attiva: appendi dentro (o crea) la sezione [publish].
        for i, line in enumerate(lines):
            if line.strip() == "[publish]":
                lines.insert(i + 1, val)
                return "\n".join(lines) + "\n"
        lines += ["", "[publish]", val]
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
    # I file sono lo stato (issue 25): niente merge, niente migrazioni.
    entries = load_entries()
    plain = [e["name"] for e in entries if not e["noreverse"]]
    norev = [e["name"] for e in entries if e["noreverse"]]
    # Entry normali: collisioni del daemon. Entry -R: il collision del daemon
    # è ATTESO (il daemon perde sempre sul nome) → si mostra l'errore del
    # publisher invece (journal della unit / processo vivo) — issue 28.
    pub_errors = journal_pub_errors(plain)
    nr_errors = journal_noreverse_errors(norev)
    services = []
    for e in entries:
        name = e["name"]
        # pub_alive: stato del processo -R per il pallino del badge (issue 38).
        # null = non verificabile (non -R, o entry -R senza IP) → nessun pallino.
        pub_alive = None
        if e["noreverse"]:
            error = nr_errors.get(name)
            if e["ip"]:
                pub_alive = publisher_alive(name, e["ip"])
                if error is None and not pub_alive:
                    error = (f"no-reverse publisher not running "
                             f"(journalctl -u {PUB_UNIT})")
            else:
                error = nr_errors.get(name)   # niente pgrep senza IP
        else:
            error = pub_errors.get(name)
        services.append({
            "name": name,
            "domain": name.split(".", 1)[1] if "." in name else "local",
            "ip": e["ip"], "type": e["type"],
            "port": e["port"], "txt": e["txt"] or [],
            "error": error,
            "noreverse": e["noreverse"],
            "pub_alive": pub_alive,
            "file": slug(name),
        })
    return ok(services=services, avahi=avahi_status())


def cmd_save(args):
    v = validate_entry(args.get("name"), args.get("domain"), args.get("ip"),
                       args.get("type"), args.get("port"), args.get("txt"),
                       args.get("noreverse"))
    if not v["ok"]:
        return err(v["error"])
    # Nome completo (name.domain) = chiave unica: la riga hosts e il
    # filename .service sono già per-nome, quindi upsert naturale.
    full = f"{v['name']}.{v['domain']}"
    old = args.get("old")   # rename (issue 31): chiave vecchia, opzionale
    prev_nr = publisher_entries()
    if isinstance(old, str) and old.strip() and old.strip() != full:
        # Cleanup della chiave vecchia PRIMA delle scritture nuove: lo slug di
        # 'old' può coincidere con quello di 'full' (es. a-b.local → a.b.local)
        # e remove_service dopo write_service cancellerebbe il file nuovo.
        old = old.strip()
        remove_service(old)
        write_hosts_line(old, None)
    if v["type"]:
        write_service(full, v["type"], v["port"], v["txt"])
    else:
        remove_service(full)
    write_hosts_line(full, v["ip"], v["noreverse"])
    # ensure_avahi (reload) + publisher -R se il set no-reverse e' cambiato.
    notes = [n for n in (ensure_avahi(avahi_status()),
                         sync_publisher(prev_nr)) if n]
    return ok(message=f"Service {full} saved.",
              note="; ".join(notes) if notes else None, avahi=avahi_status())


def cmd_remove(args):
    name = args.get("name")   # nome COMPLETO (name.domain)
    if not isinstance(name, str):
        return err("Missing 'name'.")
    if not any(e["name"] == name for e in load_entries()):
        return err("Service not found.", name=name)
    prev_nr = publisher_entries()
    remove_service(name)          # idempotente: file assente ok
    write_hosts_line(name, None)  # rimuove la riga hosts, se c'è
    notes = [n for n in (ensure_avahi(avahi_status()),
                         sync_publisher(prev_nr)) if n]
    return ok(message=f"Service {name} removed.",
              note="; ".join(notes) if notes else None, avahi=avahi_status())


def cmd_settings():
    return ok(**get_settings())


def cmd_set_settings(args):
    # Imposta SOLO le chiavi passate (le altre restano com'erano).
    for key in ("ipv4", "ipv6", "wide_area"):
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
    if "wide_area" in args:
        text = set_conf_wide_area(text, args["wide_area"])
    with open(CONF_FILE, "w") as f:
        f.write(text)
    # ipv4/ipv6 cambiano il binding, wide-area la policy di publish:
    # serve un vero restart se il daemon gira.
    note = ensure_avahi(avahi_status(), restart=True)
    return ok(message="Settings saved.", note=note, **get_settings(), avahi=avahi_status())


def cmd_restore():
    # Install/boot/manuale. issue 25: i file SONO lo stato → niente da
    # riscrivere; resta il best-effort ensure_avahi (chiama gli install/update).
    note = ensure_avahi(avahi_status())
    return ok(message="Nothing to restore (files are the source of truth).",
              note=note, avahi=avahi_status())


def cmd_restore_files():
    # ExecStartPost di avahi-daemon STESSO (issue 18): no-op (issue 25: i
    # file sono la verità). Mai ensure_avahi/systemctl: siamo dentro
    # l'avvio del servizio che systemd sta facendo partire.
    return ok(message="Nothing to restore.")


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

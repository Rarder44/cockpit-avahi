#!/usr/bin/env python3
"""Test di backend.py in sandbox (dir temporanea, no systemd).

Ogni test copre UNA cosa. Esegue:
  python3 tools/test_backend.py
"""

import json
import os
import subprocess
import sys
import tempfile

BACKEND = os.path.join(os.path.dirname(__file__), "..", "package", "backend.py")

FAILS = []
HOSTS = None  # percorso /etc/avahi/hosts in sandbox (lo imposta main())


def run(state, services_dir, conf, *extra, env_extra=None):
    # NB: 'state' è un vestigio della firma vecchia (stato json abolito,
    # issue 25): i dati sono in HOSTS + services_dir.
    env = dict(os.environ,
               AVAHI_COCKPIT_SERVICES_DIR=services_dir,
               AVAHI_COCKPIT_CONF=conf,
               AVAHI_COCKPIT_NO_SYSTEMCTL="1")
    if HOSTS:
        env["AVAHI_COCKPIT_HOSTS"] = HOSTS
    if env_extra:
        env.update(env_extra)
    p = subprocess.run([sys.executable, BACKEND] + list(extra),
                       capture_output=True, text=True, env=env)
    # Una riga JSON su stdout, sempre.
    line = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else "{}"
    return json.loads(line), p


def check(name, cond, detail=""):
    if cond:
        print(f"PASS {name}")
    else:
        print(f"FAIL {name} {detail}")
        FAILS.append(name)


def main():
    global HOSTS
    with tempfile.TemporaryDirectory() as d:
        state = os.path.join(d, "state.json")
        svcs = os.path.join(d, "services")
        conf = os.path.join(d, "avahi-daemon.conf")
        HOSTS = os.path.join(d, "hosts")
        open(conf, "w").write("[server]\n# un po' di roba\nhost-name = test\n")

        # 1) list iniziale: vuoto
        r, _ = run(state, svcs, conf, "list")
        check("list-empty", r["ok"] and r["services"] == [])

        # 2) save + list round-trip
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "Web", "type": "_http._tcp", "port": 8080, "txt": ["a=b", "path=/"]}))
        check("save-ok", r["ok"], str(r))
        fname = os.path.join(svcs, "cockpit-avahi-Web-local.service")
        check("save-file", os.path.exists(fname))
        content = open(fname).read() if os.path.exists(fname) else ""
        check("save-file-xml", "_http._tcp" in content and "<port>8080</port>" in content
              and "<txt-record>a=b</txt-record>" in content and "<name>Web.local</name>" in content)
        r, _ = run(state, svcs, conf, "list")
        check("save-list", r["ok"] and len(r["services"]) == 1 and r["services"][0]["name"] == "Web.local"
              and r["services"][0]["domain"] == "local" and r["services"][0].get("error") is None)

        # 3) stesso nome salvato di nuovo = aggiornamento in place
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "Web", "type": "_http._tcp", "port": 1}))
        check("save-update-ok", r["ok"], str(r))
        r, _ = run(state, svcs, conf, "list")
        webs = [s for s in r["services"] if s["name"] == "Web.local"]
        check("save-update-one-entry", len(webs) == 1 and webs[0]["port"] == 1, str(r))
        check("save-update-file", "<port>1</port>" in open(fname).read())

        # 4) type invalido rifiutato
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "X", "type": "http", "port": 80}))
        check("save-badtype", not r["ok"])
        # 5) port fuori range rifiutato
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "X", "type": "_x._tcp", "port": 99999}))
        check("save-badport", not r["ok"])

        # 6) remove (con nome completo)
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "Web.local"}))
        check("remove-ok", r["ok"])
        check("remove-file", not os.path.exists(fname))
        r, _ = run(state, svcs, conf, "list")
        check("remove-list", r["ok"] and r["services"] == [])

        # 6b) save con SOLO ip (nessun type): riga in /etc/avahi/hosts, nessun .service
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "printer", "ip": "192.168.1.50"}))
        check("iponly-ok", r["ok"], str(r))
        check("iponly-no-service",
              not os.path.exists(os.path.join(svcs, "cockpit-avahi-printer.service")))
        check("iponly-hosts-line", "192.168.1.50 printer.local" in open(HOSTS).read(),
              open(HOSTS).read() if os.path.exists(HOSTS) else "no hosts file")
        r, _ = run(state, svcs, conf, "list")
        s0 = [s for s in r["services"] if s["name"] == "printer.local"][0]
        check("iponly-list", s0["ip"] == "192.168.1.50" and s0["type"] is None, str(r))

        # 6c) save con SOLO type (nessun ip): .service, hosts non creato/intatto
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "Web2", "type": "_http._tcp", "port": 80}))
        check("typeonly-ok", r["ok"], str(r))
        check("typeonly-service", os.path.exists(os.path.join(svcs, "cockpit-avahi-Web2-local.service")))
        check("typeonly-hosts-untouched",
              open(HOSTS).read() == "192.168.1.50 printer.local\n", open(HOSTS).read())

        # 6d) stesso nome con ip E type: entrambe le cose (aggiornamento in place)
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "printer", "ip": "192.168.1.50", "type": "_ipp._tcp", "port": 631}))
        check("both-ok", r["ok"], str(r))
        check("both-service", os.path.exists(os.path.join(svcs, "cockpit-avahi-printer-local.service")))
        check("both-hosts", "192.168.1.50 printer.local" in open(HOSTS).read(), open(HOSTS).read())

        # 6e) aggiornamento: cambio ip → vecchia riga via, nuova presente
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "printer", "ip": "10.0.0.9", "type": "_ipp._tcp", "port": 631}))
        htext = open(HOSTS).read()
        check("ipupdate-old-gone", "192.168.1.50" not in htext, htext)
        check("ipupdate-new", "10.0.0.9 printer.local" in htext, htext)

        # 6f) righe altrui in /etc/avahi/hosts non si toccano; remove pulisce la riga
        with open(HOSTS, "a") as f:
            f.write("192.168.1.99 other.local\n")
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "printer.local"}))
        htext = open(HOSTS).read()
        check("hosts-foreign-kept", "192.168.1.99 other.local" in htext, htext)
        check("hosts-line-removed", "printer.local" not in htext, htext)
        check("remove-service-gone", not os.path.exists(os.path.join(svcs, "cockpit-avahi-printer-local.service")))

        # 6g) issue 25: name-only = rifiutato (i file sono lo stato: senza
        # IP né type non c'è nulla da scrivere su disco).
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "A"}))
        check("save-nameonly-rejected", not r["ok"], str(r))
        check("save-nameonly-no-service",
              not os.path.exists(os.path.join(svcs, "cockpit-avahi-A-local.service")))
        check("save-nameonly-no-hosts", not os.path.exists(HOSTS)
              or "A.local" not in open(HOSTS).read())

        # 6h) validazione: ip male / type senza port / port+txt senza type
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "A", "ip": "999.1.1.1"}))
        check("save-badip", not r["ok"], str(r))
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "A", "type": "_http._tcp"}))
        check("save-type-no-port", not r["ok"], str(r))
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "A", "ip": "1.2.3.4", "port": 80, "txt": ["x=y"]}))
        check("save-port-no-type", not r["ok"], str(r))
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "B", "ip": "::1"}))
        check("save-ipv6-ok", r["ok"], str(r))
        run(state, svcs, conf, "remove", json.dumps({"name": "B.local"}))
        run(state, svcs, conf, "remove", json.dumps({"name": "Web2.local"}))

        # 6h1) rename (issue 31): save con 'old' = vecchia chiave completa →
        # la riga hosts e il .service vecchi vanno via, i nuovi ci sono.
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "old", "ip": "10.1.1.1", "type": "_http._tcp", "port": 80}))
        check("rename-setup-ok", r["ok"], str(r))
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "new", "ip": "10.1.1.2", "type": "_http._tcp", "port": 81,
             "old": "old.local"}))
        check("rename-ok", r["ok"], str(r))
        htext = open(HOSTS).read()
        check("rename-old-line-gone", "old.local" not in htext, htext)
        check("rename-new-line", "10.1.1.2 new.local" in htext, htext)
        check("rename-old-service-gone",
              not os.path.exists(os.path.join(svcs, "cockpit-avahi-old-local.service")))
        check("rename-new-service",
              os.path.exists(os.path.join(svcs, "cockpit-avahi-new-local.service")))
        r, _ = run(state, svcs, conf, "list")
        names = [s["name"] for s in r["services"]]
        check("rename-list-one", "new.local" in names and "old.local" not in names, str(r))

        # 6h2) rename con slug in collisione: a-b.local → a.b.local
        # (STESSO file .service: il cleanup deve precedere la scrittura nuova,
        # altrimenti remove_service(old) cancella il file appena scritto).
        fcol = os.path.join(svcs, "cockpit-avahi-a-b-local.service")
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "a-b", "ip": "10.1.1.3", "type": "_ftp._tcp", "port": 21}))
        check("rename2-setup", r["ok"] and os.path.exists(fcol), str(r))
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "a", "domain": "b.local", "ip": "10.1.1.4",
             "type": "_ftp._tcp", "port": 22, "old": "a-b.local"}))
        check("rename2-ok", r["ok"], str(r))
        htext = open(HOSTS).read()
        check("rename2-old-gone", "a-b.local" not in htext, htext)
        check("rename2-new", "10.1.1.4 a.b.local" in htext, htext)
        ftext = open(fcol).read() if os.path.exists(fcol) else ""
        check("rename2-service-survives",
              "<name>a.b.local</name>" in ftext and "<port>22</port>" in ftext, ftext)

        # 6h3) 'old' identico o fantasma = non è un errore (no-op)
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "a", "domain": "b.local", "ip": "10.1.1.5", "old": "a.b.local"}))
        check("rename-same-old-ok", r["ok"], str(r))
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "a", "domain": "b.local", "ip": "10.1.1.6", "old": "ghost.nowhere"}))
        check("rename-ghost-old-ok", r["ok"], str(r))
        htext = open(HOSTS).read()
        check("rename-final", "10.1.1.6 a.b.local" in htext
              and "ghost.nowhere" not in htext, htext)
        run(state, svcs, conf, "remove", json.dumps({"name": "new.local"}))
        run(state, svcs, conf, "remove", json.dumps({"name": "a.b.local"}))

        # 6i) issue 23: campo Domain — nome completo = name.domain
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "test", "domain": "corp", "ip": "1.2.3.4"}))
        check("domain-ok", r["ok"], str(r))
        htext = open(HOSTS).read()
        check("domain-hosts-line", "1.2.3.4 test.corp" in htext, htext)
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "test", "domain": "corp", "ip": "1.2.3.4",
             "type": "_http._tcp", "port": 80}))
        dfile = os.path.join(svcs, "cockpit-avahi-test-corp.service")
        check("domain-service-file", os.path.exists(dfile))
        check("domain-service-xml", os.path.exists(dfile)
              and "<name>test.corp</name>" in open(dfile).read())
        r, _ = run(state, svcs, conf, "list")
        tc = [s for s in r["services"] if s["name"] == "test.corp"]
        check("domain-list", len(tc) == 1 and tc[0]["domain"] == "corp", str(r))
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "test.corp"}))
        check("domain-remove", r["ok"] and "test.corp" not in open(HOSTS).read())
        # validazioni: nome con caratteri davvero invalidi rifiutato (punti
        # e underscore sono invece leciti: issue 34/35)
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "a b"}))
        check("domain-badname", not r["ok"], str(r))
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "x", "domain": "bad domain"}))
        check("domain-baddomain", not r["ok"], str(r))

        # 6i2b) issue 35: nome multi-label (la UI manda name=test.a.b,
        # domain=local) → nome completo test.a.b.local su hosts e list.
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "web.a.b", "domain": "local", "ip": "192.168.1.88"}))
        check("multilabel-save", r["ok"], str(r))
        check("multilabel-hosts-line",
              "192.168.1.88 web.a.b.local" in open(HOSTS).read(), open(HOSTS).read())
        r, _ = run(state, svcs, conf, "list")
        m = [s for s in r["services"] if s["name"] == "web.a.b.local"]
        check("multilabel-list", len(m) == 1 and m[0]["ip"] == "192.168.1.88", str(r))
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "web.a.b.local"}))
        check("multilabel-remove",
              r["ok"] and "web.a.b.local" not in open(HOSTS).read())

        # 6i2) issue 34: underscore nel nome e nel dominio → salvati E
        # rilette da list (prima: la riga hosts con '_' era scritta ma il
        # parse la scartava → entry "sparita" dalla lista).
        r, _ = run(state, svcs, conf, "save", json.dumps(
            {"name": "my_host", "domain": "my_net", "ip": "192.168.1.77"}))
        check("underscore-save", r["ok"], str(r))
        check("underscore-hosts-line",
              "192.168.1.77 my_host.my_net" in open(HOSTS).read(), open(HOSTS).read())
        r, _ = run(state, svcs, conf, "list")
        u = [s for s in r["services"] if s["name"] == "my_host.my_net"]
        check("underscore-list",
              len(u) == 1 and u[0]["ip"] == "192.168.1.77" and u[0]["domain"] == "my_net",
              str(r))
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "my_host.my_net"}))
        check("underscore-remove",
              r["ok"] and "my_host.my_net" not in open(HOSTS).read())

        # 6j) issue 25: scenario esatto dell'utente — hosts editato a mano
        # con 4 righe (una per dominio diverso) → list mostra TUTTE e 4,
        # con gli IP giusti. Niente stato json.
        with open(HOSTS, "w") as f:
            f.write("192.168.1.50 testavahi.local\n"
                    "192.168.1.240 test.local.local\n"
                    "192.168.1.240 test.local\n"
                    "192.168.1.240 ha.local\n")
        r, _ = run(state, svcs, conf, "list")
        names = {s["name"]: s["ip"] for s in r["services"]}
        check("hosts-scenario",
              names == {"testavahi.local": "192.168.1.50",
                        "test.local.local": "192.168.1.240",
                        "test.local": "192.168.1.240",
                        "ha.local": "192.168.1.240"}, str(r))
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "ha.local"}))
        check("hosts-scenario-remove", r["ok"] and "ha.local" not in open(HOSTS).read())
        run(state, svcs, conf, "remove", json.dumps({"name": "testavahi.local"}))
        run(state, svcs, conf, "remove", json.dumps({"name": "test.local.local"}))
        run(state, svcs, conf, "remove", json.dumps({"name": "test.local"}))
        # remove di nome inesistente → errore
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "ghost.local"}))
        check("hosts-scenario-remove-missing", not r["ok"], str(r))

        # 6k) .service VECCHIO (v25, <name> corto) → nome completo
        # ricostruito dal filename ("-" → "."); file altrui (senza prefix)
        # ignorati. Issue 25.
        legacy = os.path.join(svcs, "cockpit-avahi-Leg-local.service")
        open(legacy, "w").write("<service-group><name>Leg</name><service>"
                                "<type>_http._tcp</type><port>8081</port>"
                                "</service></service-group>\n")
        foreign = os.path.join(svcs, "foreign.service")
        open(foreign, "w").write("<service>altrui</service>")
        r, _ = run(state, svcs, conf, "list")
        leg = [s for s in r["services"] if s["name"] == "Leg.local"]
        check("legacy-service-list",
              len(leg) == 1 and leg[0]["type"] == "_http._tcp" and leg[0]["port"] == 8081,
              str(r))
        check("foreign-service-hidden",
              all(s["name"] != "foreign" for s in r["services"]), str(r))
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "Leg.local"}))
        check("legacy-service-remove", r["ok"] and not os.path.exists(legacy), str(r))
        os.remove(foreign)

        # 7) settings: default quando righe assenti = yes
        r, _ = run(state, svcs, conf, "settings")
        check("settings-default", r["ok"] and r["ipv4"] is True and r["ipv6"] is True)

        # 8) set-settings scrive le righe e preserva il resto
        r, _ = run(state, svcs, conf, "set-settings", json.dumps({"ipv4": False}))
        check("setsettings-ok", r["ok"], str(r))
        text = open(conf).read()
        check("setsettings-line", "use-ipv4=no" in text)
        check("setsettings-keep", "host-name = test" in text)
        r, _ = run(state, svcs, conf, "settings")
        check("setsettings-read", r["ok"] and r["ipv4"] is False and r["ipv6"] is True)

        # 8b) settings-priority: l'ultima riga ATTIVA vince e gli esempi
        # commentati in fondo (come nel file stock) non contano (issue 15/17).
        # Attenzione: forma SENZA spazi ("use-ipv4=yes"): con uno spazio prima
        # di '=' la chiave non esiste per avahi (daemon in crash, issue 19).
        with open(conf, "w") as f:
            f.write("[server]\n"
                    "use-ipv4=yes\n"
                    "use-ipv6=no\n"
                    "#host-name=\n"
                    "#use-ipv4=yes\n"
                    "#use-ipv6=yes\n")
        r, _ = run(state, svcs, conf, "settings")
        check("settings-priority", r["ok"] and r["ipv4"] is True and r["ipv6"] is False, str(r))

        # 8c) la chiave moderna use-ipvN vince sulla legacy enable-ipvN,
        # in qualsiasi ordine (come fa avahi moderno)
        with open(conf, "w") as f:
            f.write("[server]\n"
                    "enable-ipv4=no\n"
                    "enable-ipv6=yes\n"
                    "use-ipv4=yes\n"
                    "use-ipv6=no\n")
        r, _ = run(state, svcs, conf, "settings")
        check("settings-modern-beats-legacy",
              r["ok"] and r["ipv4"] is True and r["ipv6"] is False, str(r))

        # 8d) senza chiave moderna: fallback alla legacy
        with open(conf, "w") as f:
            f.write("[server]\n"
                    "enable-ipv4=no\n"
                    "enable-ipv6=yes\n")
        r, _ = run(state, svcs, conf, "settings")
        check("settings-legacy", r["ok"] and r["ipv4"] is False and r["ipv6"] is True, str(r))

        # 8e) issue 19: il file "rotto" scritto dalle vecchie versioni
        # ("use-ipvN = val" con spazi) — per avahi quelle chiavi non esistono
        # (daemon in crash); il reader le ignora (default) e il writer le
        # ripulisce alla forma valida al primo Save.
        with open(conf, "w") as f:
            f.write("[server]\n"
                    "use-ipv4 = yes\n"
                    "use-ipv6 = no\n")
        r, _ = run(state, svcs, conf, "settings")
        check("settings-broken-line",
              r["ok"] and r["ipv4"] is True and r["ipv6"] is True, str(r))
        r, _ = run(state, svcs, conf, "set-settings",
                   json.dumps({"ipv4": True, "ipv6": True}))
        text = open(conf).read()
        check("setsettings-heal", "use-ipv4=yes" in text and "use-ipv6=yes" in text
              and "use-ipv4 =" not in text and "use-ipv6 =" not in text, text)

        # 8f) enable-wide-area ([publish], issue 27): default = no; set
        # scrive la riga pulita in [publish]; ultima riga attiva vince.
        r, _ = run(state, svcs, conf, "settings")
        check("settings-widearea-default", r["ok"] and r["wide_area"] is False, str(r))
        r, _ = run(state, svcs, conf, "set-settings", json.dumps({"wide_area": True}))
        check("setsettings-widearea",
              r["ok"] and r["wide_area"] is True
              and r["ipv4"] is True and r["ipv6"] is True, str(r))
        text = open(conf).read()
        check("setsettings-widearea-line",
              "[publish]\nenable-wide-area=yes" in text, text)
        with open(conf, "w") as f:
            f.write("[server]\n"
                    "use-ipv4=yes\n"
                    "[publish]\n"
                    "enable-wide-area=no\n"
                    "enable-wide-area=yes\n")
        r, _ = run(state, svcs, conf, "settings")
        check("settings-widearea-priority",
              r["ok"] and r["wide_area"] is True, str(r))

        # 9) issue 25: restore è no-op (i file sono lo stato): file
        # cancellato a mano NON viene ri-scritto; solo ensure_avahi.
        run(state, svcs, conf, "save", json.dumps({"name": "Ssh", "type": "_ssh._tcp", "port": 22}))
        ssh = os.path.join(svcs, "cockpit-avahi-Ssh-local.service")
        os.remove(ssh)
        r, _ = run(state, svcs, conf, "restore-files")
        check("restore-files-ok", r["ok"] and "avahi" not in r and r.get("note") is None, str(r))
        check("restore-files-no-rewrite", not os.path.exists(ssh))
        r, _ = run(state, svcs, conf, "restore")
        check("restore-ok", r["ok"], str(r))
        check("restore-no-rewrite", not os.path.exists(ssh))

        # 9b) issue 28: no-reverse — marker nella riga hosts, flag in list,
        # rifiuto senza IP, niente marker con flag off, rimozione.
        r, _ = run(state, svcs, conf, "save",
                   json.dumps({"name": "Norev", "domain": "local",
                               "ip": "192.168.1.50", "noreverse": True}))
        check("noreverse-save", r["ok"], str(r))
        h = open(HOSTS).read()
        # riga = commento completo (avahi la ignora; la legge il publisher)
        check("noreverse-marker",
              "#cockpit-avahi-noreverse 192.168.1.50 Norev.local" in h, h)
        r, _ = run(state, svcs, conf, "list")
        e = [s for s in r["services"] if s["name"] == "Norev.local"]
        check("noreverse-list", r["ok"] and len(e) == 1
              and e[0]["noreverse"] is True and e[0]["ip"] == "192.168.1.50",
              str(r))
        # issue 38: pub_alive per il pallino del badge -R (sandbox senza
        # systemctl: publisher_alive → True per le -R con IP, None per le altre)
        check("noreverse-pub-alive", e[0].get("pub_alive") is True, str(r))
        check("plain-no-pub-alive",
              all(s.get("pub_alive") is None for s in r["services"]
                  if not s["noreverse"]), str(r["services"]))
        check("noreverse-no-marker-name",
              not any("#" in s["name"] for s in r["services"]), str(r["services"]))
        r, _ = run(state, svcs, conf, "save",
                   json.dumps({"name": "Norev2", "domain": "local",
                               "ip": "192.168.1.51", "noreverse": False}))
        h = open(HOSTS).read()
        check("noreverse-off-no-marker", "192.168.1.51 Norev2.local\n" in h, h)
        r, _ = run(state, svcs, conf, "save",
                   json.dumps({"name": "Norev3", "domain": "local",
                               "noreverse": True}))
        check("noreverse-noip-rejected", not r["ok"] and "IP" in r["error"], str(r))
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "Norev.local"}))
        h = open(HOSTS).read()
        check("noreverse-remove", "Norev.local" not in h and "192.168.1.50" not in h, h)

        # 10) auto-update: API release finta (file://) + install.sh finto
        marker = os.path.join(d, "marker_updated")
        fake_inst = os.path.join(d, "install_new.sh")
        open(fake_inst, "w").write(f"#!/bin/sh\ntouch {marker}\nexit 0\n")
        api_json = os.path.join(d, "latest.json")
        open(api_json, "w").write(json.dumps(
            {"tag_name": "v9",
             "assets": [{"name": "install.sh", "browser_download_url": "file://" + fake_inst}]}))
        upd = {"AVAHI_COCKPIT_UPDATE_REPO": "x/y",
               "AVAHI_COCKPIT_UPDATE_API": "file://" + api_json,
               "AVAHI_COCKPIT_UPDATE_CACHE": os.path.join(d, "cache")}
        r, _ = run(state, svcs, conf, "update-check", env_extra=upd)
        check("update-check-available",
              r["ok"] and r["update_available"] is True and r["latest"] == 9
              and r["installed"] == "dev", str(r))
        # Il check pre-scarica install.sh nel cache.
        cache_file = os.path.join(d, "cache", "install-latest.sh")
        check("update-check-cached", r.get("cached") is True, str(r))
        check("cache-file", os.path.exists(cache_file))
        same = dict(upd, AVAHI_COCKPIT_VERSION="9")
        r, _ = run(state, svcs, conf, "update-check", env_extra=same)
        check("update-check-same",
              r["ok"] and r["update_available"] is False, str(r))
        r, _ = run(state, svcs, conf, "update-check", env_extra={"AVAHI_COCKPIT_UPDATE_REPO": ""})
        check("update-check-unconfigured", r["ok"] and r["configured"] is False, str(r))
        # Con l'asset scaricabile rimosso: l'update deve andare a buon fine lo stesso,
        # usando la copia in cache (prova che non dipende dalla rete al click).
        os.remove(fake_inst)
        r, _ = run(state, svcs, conf, "update", env_extra=upd)
        check("update-ok", r["ok"] and "v9" in r.get("message", ""), str(r))
        check("update-ran-from-cache", os.path.exists(marker), str(r))
        # Senza cache (dir nuovo): l'update scarica da solo e poi esegue.
        marker2 = os.path.join(d, "marker_updated2")
        fake_inst2 = os.path.join(d, "install_new2.sh")
        open(fake_inst2, "w").write(f"#!/bin/sh\ntouch {marker2}\nexit 0\n")
        api_json2 = os.path.join(d, "latest2.json")
        open(api_json2, "w").write(json.dumps(
            {"tag_name": "v9",
             "assets": [{"name": "install.sh", "browser_download_url": "file://" + fake_inst2}]}))
        upd2 = {"AVAHI_COCKPIT_UPDATE_REPO": "x/y",
                "AVAHI_COCKPIT_UPDATE_API": "file://" + api_json2,
                "AVAHI_COCKPIT_UPDATE_CACHE": os.path.join(d, "cache2")}
        r, _ = run(state, svcs, conf, "update", env_extra=upd2)
        check("update-download-ok", r["ok"], str(r))
        check("update-download-ran", os.path.exists(marker2))

    print()
    if FAILS:
        print(f"FAIL: {len(FAILS)} test falliti: {FAILS}")
        return 1
    print("TUTTI I TEST PASSATI")
    return 0


if __name__ == "__main__":
    sys.exit(main())

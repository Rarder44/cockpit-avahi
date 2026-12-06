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
    env = dict(os.environ,
               AVAHI_COCKPIT_STATE=state,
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
              and "<txt-record>a=b</txt-record>" in content and "<name>Web</name>" in content)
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

        # 6g) name-only = segnaposto: si salva, non pubblica nulla (issue 21)
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "A"}))
        check("save-nameonly-ok", r["ok"], str(r))
        check("save-nameonly-no-service",
              not os.path.exists(os.path.join(svcs, "cockpit-avahi-A.service")))
        hosts_before = open(HOSTS).read()
        r, _ = run(state, svcs, conf, "list")
        a = [s for s in r["services"] if s["name"] == "A.local"][0]
        check("save-nameonly-list",
              a["ip"] is None and a["type"] is None and a["port"] is None, str(r))
        check("save-nameonly-hosts-untouched", open(HOSTS).read() == hosts_before)
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "A.local"}))
        check("save-nameonly-remove", r["ok"], str(r))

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
              and "<name>test</name>" in open(dfile).read())
        r, _ = run(state, svcs, conf, "list")
        tc = [s for s in r["services"] if s["name"] == "test.corp"]
        check("domain-list", len(tc) == 1 and tc[0]["domain"] == "corp", str(r))
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "test.corp"}))
        check("domain-remove", r["ok"] and "test.corp" not in open(HOSTS).read())
        # validazioni: nome con punto rifiutato, dominio con underscore rifiutato
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "a.b"}))
        check("domain-badname", not r["ok"], str(r))
        r, _ = run(state, svcs, conf, "save", json.dumps({"name": "x", "domain": "bad_domain"}))
        check("domain-baddomain", not r["ok"], str(r))

        # 6j) issue 23: migrazione stato v24 (entry senza "domain")
        with open(state, "w") as f:
            json.dump({"services": [
                {"name": "printer.local", "ip": "10.1.1.1", "type": None, "port": None, "txt": []},
                {"name": "nas", "ip": None, "type": None, "port": None, "txt": []},
            ]}, f)
        r, _ = run(state, svcs, conf, "list")
        names = {s["name"]: s.get("domain") for s in r["services"]}
        check("migrate-state",
              names == {"printer.local": "local", "nas.local": "local"}, str(r))
        r, _ = run(state, svcs, conf, "remove", json.dumps({"name": "printer.local"}))
        check("migrate-remove", r["ok"])
        run(state, svcs, conf, "remove", json.dumps({"name": "nas.local"}))

        # 6j-bis) issue 24: migrazione che genera DOPPIO nome completo
        # (v24: "test" con IP + "test.local" solo-nome → entrambi test.local)
        # deve produrre UNA sola entry fusa (vince il primo IP non-nullo).
        with open(state, "w") as f:
            json.dump({"services": [
                {"name": "test", "ip": "1.2.3.4", "type": None, "port": None, "txt": []},
                {"name": "test.local", "ip": None, "type": None, "port": None, "txt": []},
            ]}, f)
        r, _ = run(state, svcs, conf, "list")
        dup = [s for s in r["services"] if s["name"] == "test.local"]
        check("migrate-dedup-one", len(dup) == 1, str(r))
        check("migrate-dedup-ip", len(dup) == 1 and dup[0]["ip"] == "1.2.3.4", str(r))
        run(state, svcs, conf, "remove", json.dumps({"name": "test.local"}))

        # 6k) issue 23: orphan .service nostro (vecchio filename) → rimosso
        # da restore-files; file altrui intatti.
        orphan = os.path.join(svcs, "cockpit-avahi-old-name.service")
        foreign = os.path.join(svcs, "foreign.service")
        open(orphan, "w").write("<service>vecchio</service>")
        open(foreign, "w").write("<service>altrui</service>")
        r, _ = run(state, svcs, conf, "restore-files")
        check("orphan-removed", r["ok"] and not os.path.exists(orphan), str(r))
        check("orphan-foreign-kept", os.path.exists(foreign))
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

        # 9) restore riscrive file cancellato
        run(state, svcs, conf, "save", json.dumps({"name": "Ssh", "type": "_ssh._tcp", "port": 22}))
        os.remove(os.path.join(svcs, "cockpit-avahi-Ssh-local.service"))
        # 9a) restore-files (ExecStartPost di avahi, issue 18): stesso riscrivo,
        # MA senza ensure_avahi → in sandbox: ok e nessun campo "avahi"/note.
        r, _ = run(state, svcs, conf, "restore-files")
        check("restore-files-ok", r["ok"] and "avahi" not in r and r.get("note") is None, str(r))
        check("restore-files-file", os.path.exists(os.path.join(svcs, "cockpit-avahi-Ssh-local.service")))
        r, _ = run(state, svcs, conf, "restore")
        check("restore-ok", r["ok"] and r.get("message", "").startswith("1"), str(r))
        check("restore-file", os.path.exists(os.path.join(svcs, "cockpit-avahi-Ssh-local.service")))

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

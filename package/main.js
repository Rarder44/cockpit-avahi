/* mDNS (Avahi) — pagina cockpit. Vanilla JS, senza build.
 * Parla con backend.py tramite cockpit.spawn (superuser).
 */
"use strict";

const BACKEND = "/usr/local/share/cockpit/cockpit-avahi/backend.py";

const COMMON_TYPES = [
    "_http._tcp", "_https._tcp", "_ssh._tcp", "_ip6-sshp._tcp",
    "_ipp._tcp", "_ipps._tcp", "_smb._tcp", "_sftp._tcp", "_ftp._tcp",
    "_print._tcp", "_printers._tcp", "_screen-share._tcp",
    "_gnome-remote-desktop._tcp", "_workstation._tcp", "_info._tcp",
];

let services = [];
let avahi = { running: false, enabled: false };
let settings = { ipv4: true, ipv6: true, wide_area: false };
let tab = "mdns";
let formOpen = false;
let editing = null;     // nome completo (name.domain) dell'entry in modifica, o null = add
let busy = false;
let update = null;        // {available, installed, latest} — banner aggiornamento
let checkStatus = null;  // {text|error} — stato del check versione (visibile in pagina)
let ver = { installed: "?" }; // versione installata (pulsante in alto a destra)

// ===== Tema light/dark (issue 32) =====
// Replica minimale di cockpit pkg/lib/cockpit-dark-theme.ts, che gira in
// OGNI document di pagina (le page built lo importano "once per page"): la
// classe pf-v6-theme-dark su <html> è driver del CSS dark qui sotto. Driver:
// localStorage "shell:style" (auto/dark/light, scritto dallo switcher shell)
// + prefers-color-scheme + CustomEvent cockpit-style (switcher shell)
// + evento storage. Shell e page sono same-origin, quindi funziona così.
(function theme() {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    function dark() {
        const style = localStorage.getItem("shell:style") || "auto";
        if (style === "dark") return true;
        if (style === "light") return false;
        return mq.matches;
    }
    function apply() {
        document.documentElement.classList.toggle("pf-v6-theme-dark", dark());
    }
    apply();
    window.addEventListener("storage", e => {
        if (e.key === "shell:style") apply();
    });
    // Come cockpit: CustomEvent dall'event bus del shell (detail.style può
    // anche mancare → rileggiamo localStorage, che è lo stesso fallback loro).
    window.addEventListener("cockpit-style", e => {
        if (e instanceof CustomEvent) apply();
    });
    mq.addEventListener("change", apply);
})();

// ===== Backend =====

function api(cmd, args) {
    const argv = ["python3", BACKEND, cmd];
    if (args !== undefined)
        argv.push(JSON.stringify(args));
    // L'API cockpit.spawn non ha onmessage: lo stdout arriva in then(data).
    // err:"message" mette lo stderr nel messaggio d'errore (non mescolato a stdout).
    return cockpit.spawn(argv, { superuser: "require", err: "message" })
        .then(data => {
            try {
                return JSON.parse(data);
            } catch (e) {
                const raw = String(data).trim();
                throw new Error("invalid response from backend: " + (raw ? raw.slice(0, 300) : "(empty)"));
            }
        })
        .catch(e => {
            // e.message contiene lo stderr del backend (err:"message"); i miei errori di parse passano intatti.
            if (e && e.message && e.message.startsWith("invalid response from backend"))
                throw e;
            throw new Error((e && e.message) || String(e));
        });
}

// ===== Stato UI =====

let notice = null; // {kind, text}

function setNotice(kind, text) {
    notice = { kind, text };
}

function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;")
        .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

// ===== Rendering =====

function render() {
    const app = document.getElementById("app");
    app.innerHTML = updateBanner() + header() + checkStatusLine() + tabBar()
        + (tab === "mdns" ? mdnsPanel() : settingsPanel()) + noticeBox();
    attachEvents();
}

function updateBanner() {
    if (!update || !update.available)
        return "";
    return `<div class="update-banner">
        <span><b>New version ${esc(update.latest)} available</b> <span class="muted">(installed: ${esc(update.installed)})</span></span>
        <span class="spacer"></span>
        <button id="btn-install-update" class="btn primary" ${busy ? "disabled" : ""}>Install</button>
        <button id="btn-dismiss-update" class="btn" ${busy ? "disabled" : ""}>Later</button>
    </div>`;
}

function header() {
    const badge = avahi.running
        ? '<span class="badge on">avahi running</span>'
        : '<span class="badge off">avahi stopped</span>';
    const enabled = avahi.enabled ? "enabled" : "disabled";
    return `<header class="page-head">
        <h1>mDNS (Avahi)</h1>
        ${badge}<span class="muted">${enabled}</span>
        <button id="btn-check-ver" class="btn ver-btn" title="Check for updates now"
                ${busy ? "disabled" : ""}>v${esc(ver.installed)}</button>
        <button id="btn-refresh" class="btn" ${busy ? "disabled" : ""}>Refresh</button>
        <a id="btn-github" class="btn icon" href="https://github.com/Rarder44/cockpit-avahi"
           target="_blank" rel="noopener" title="Project on GitHub">${ICON_GITHUB}</a>
    </header>`;
}

function tabBar() {
    return `<nav class="tabs">
        <button class="tab ${tab === "mdns" ? "active" : ""}" data-tab="mdns">mDNS</button>
        <button class="tab ${tab === "settings" ? "active" : ""}" data-tab="settings">Settings</button>
    </nav>`;
}

function mdnsPanel() {
    return `<section class="panel">
        ${formOpen ? serviceForm() : ""}
        <button id="btn-add" class="btn primary" ${busy ? "disabled" : ""}>+ Add service</button>
        ${servicesTable()}
    </section>`;
}

// Icone inline 16x16, stroke=currentColor (zero dipendenze esterne).
const ICON_EDIT = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.1 2.1 0 0 1 3 3L12 15l-4 1 1-4z"/></svg>';
const ICON_TRASH = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>';
// Octicon mark-github 16x16 (fill, non stroke: è un logo)
const ICON_GITHUB = '<svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>';

function serviceForm() {
    // Type di default = "-" (non impostato): solo name+IP va in /etc/avahi/hosts,
    // il .service (port/TXT) esiste solo con un type (avahi non sa fare l'altro).
    // Modalità edit (editing != null): il form si precompila dall'entry.
    // Name/domain sono modificabili (issue 31): rinominare cambia la chiave
    // (riga hosts + filename .service) → save passa 'old' e il backend
    // pulisce la vecchia chiave.
    const e = editing ? services.find(s => s.name === editing) : null;
    const curType = e ? e.type : null;
    const selType = curType && !COMMON_TYPES.includes(curType) ? "__custom__" : (curType || "");
    const typeOpts = `<option value="" ${selType === "" ? "selected" : ""}>-</option>` +
        COMMON_TYPES.map(t => `<option value="${t}" ${selType === t ? "selected" : ""}>${t}</option>`).join("");
    // Issue 35: campo unico — la parte variabile del nome (il suffisso .local
    // è fisso, fuori dall'input). In edit: il nome completo meno il .local.
    const shortName = e ? (e.name.toLowerCase().endsWith(".local") ? e.name.slice(0, -6) : e.name) : "";
    return `<div class="card form-card">
        <h3>${e ? "Edit service" : "New mDNS service"}</h3>
        <label>Name <span class="muted">(the name always ends in .local — added automatically)</span>
            <span class="name-suffix">
                <input id="f-name" type="text" placeholder="e.g. webserver, or test.a.b" maxlength="247"
                    value="${esc(shortName)}" />
                <span class="suffix">.local</span>
            </span>
        </label>
        <label>IP address <span class="muted">(optional — empty: this machine)</span>
            <input id="f-ip" type="text" placeholder="e.g. 192.168.1.50"
                value="${esc(e && e.ip ? e.ip : "")}" />
        </label>
        <label class="check" title="Publishes the name → IP mapping with avahi-publish-address -R: no reverse (PTR) record is published and no reverse collision check is done. Use it to give several names to the same IP (the default machine hostname already owns the reverse record). Needs an IP address. Handled by the cockpit-avahi-noreverse service, which starts after avahi-daemon and follows its restarts.">
            <input id="f-noreverse" type="checkbox" ${e && e.noreverse ? "checked" : ""} />
            No reverse <span class="muted">(-R, needs an IP address)</span>
        </label>
        <div class="row2">
            <label>Type
                <select id="f-type">
                    ${typeOpts}
                    <option value="__custom__" ${selType === "__custom__" ? "selected" : ""}>custom…</option>
                </select>
            </label>
            <label>Port
                <input id="f-port" type="number" min="1" max="65535" placeholder="8080"
                    value="${e && e.port != null ? esc(e.port) : ""}" disabled />
            </label>
        </div>
        <label id="f-type-custom-wrap" class="hidden">
            Type custom
            <input id="f-type-custom" type="text" placeholder="_name._tcp" value="${esc(selType === "__custom__" ? curType : "")}" />
        </label>
        <label>TXT records <span class="muted">(one per line, key=value)</span>
            <textarea id="f-txt" rows="3" placeholder="path=/&#10;ext=1" disabled>${esc(e ? (e.txt || []).join("\n") : "")}</textarea>
        </label>
        <div class="form-actions">
            <button id="f-save" class="btn primary" ${busy ? "disabled" : ""}>Save</button>
            <button id="f-cancel" class="btn">Cancel</button>
        </div>
    </div>`;
}

function servicesTable() {
    if (!services.length)
        return `<p class="empty">No mDNS services defined.</p>`;
    const rows = services.map(s => `
        <tr>
            <td>${s.error ? `<span title="${esc(s.error)}" class="ico-warn">&#9888; </span>` : ""}${esc(s.name)}${s.noreverse ? ` <span class="badge nr" title="No reverse: published by the cockpit-avahi-noreverse service (avahi-publish-address -R), not by avahi-daemon">-R</span>` : ""}${s.pub_alive != null ? ` <span class="dot ${s.pub_alive ? "ok" : "ko"}" title="${s.pub_alive ? "Publisher -R process is running" : "Publisher -R process NOT running (restart the cockpit-avahi-noreverse service)"}"></span>` : ""}</td>
            <td>${s.ip ? esc(s.ip) : "<i>—</i>"}</td>
            <td>${s.type ? esc(s.type) : "<i>—</i>"}</td>
            <td>${s.port != null ? esc(s.port) : "<i>—</i>"}</td>
            <td class="txt">${(s.txt || []).map(esc).join(", ") || "<i>—</i>"}</td>
            <td class="row-actions">
                <button class="btn icon" data-edit="${esc(s.name)}" title="Edit">${ICON_EDIT}</button>
                <button class="btn icon danger" data-del="${esc(s.name)}" title="Remove">${ICON_TRASH}</button>
            </td>
        </tr>`).join("");
    return `<table class="svc-table">
        <thead><tr><th>Name</th><th>IP</th><th>Type</th><th>Port</th><th>TXT</th><th></th></tr></thead>
        <tbody>${rows}</tbody>
    </table>`;
}

function settingsPanel() {
    return `<section class="panel">
        <div class="card form-card">
            <h3>avahi-daemon</h3>
            <p class="muted">Edits /etc/avahi/avahi-daemon.conf ([server] and [publish] sections). Changing this restarts avahi (done automatically).</p>
            <label class="check">
                <input id="s-ipv4" type="checkbox" ${settings.ipv4 ? "checked" : ""} />
                Use IPv4
            </label>
            <label class="check">
                <input id="s-ipv6" type="checkbox" ${settings.ipv6 ? "checked" : ""} />
                Use IPv6
            </label>
            <label class="check">
                <input id="s-wide" type="checkbox" ${settings.wide_area ? "checked" : ""} />
                Enable wide area (publish in wide area domains, not just .local)
            </label>
            <div class="form-actions">
                <button id="btn-save-settings" class="btn primary" ${busy ? "disabled" : ""}>Save</button>
            </div>
        </div>
    </section>`;
}

function noticeBox() {
    if (!notice)
        return "";
    return `<div class="notice ${notice.kind}">${esc(notice.text)}</div>`;
}

// ===== Eventi =====

function attachEvents() {
    document.querySelectorAll(".tab").forEach(b => {
        b.onclick = () => { tab = b.dataset.tab; formOpen = false; editing = null; render(); };
    });
    document.getElementById("btn-refresh").onclick = refresh;
    document.getElementById("btn-check-ver").onclick = checkUpdate;

    const inst = document.getElementById("btn-install-update");
    if (inst)
        inst.onclick = installUpdate;
    const dis = document.getElementById("btn-dismiss-update");
    if (dis)
        dis.onclick = () => { update = null; render(); };

    const add = document.getElementById("btn-add");
    if (add)
        add.onclick = () => { editing = null; formOpen = true; render(); };

    document.querySelectorAll("[data-edit]").forEach(b => {
        b.onclick = () => { editing = b.dataset.edit; formOpen = true; render(); };
    });

    const fType = document.getElementById("f-type");
    if (fType) {
        const fCustom = document.getElementById("f-type-custom");
        const toggleCustom = () => {
            const w = document.getElementById("f-type-custom-wrap");
            w.classList.toggle("hidden", fType.value !== "__custom__");
            syncFormEnabled();
        };
        fType.onchange = toggleCustom;
        fCustom.oninput = syncFormEnabled;   // type custom digitato → abilita port/TXT
        toggleCustom();
        document.getElementById("f-save").onclick = saveService;
        document.getElementById("f-cancel").onclick = () => { formOpen = false; editing = null; render(); };
    }

    document.querySelectorAll("[data-del]").forEach(b => {
        b.onclick = () => removeService(b.dataset.del);
    });

    const saveSettings = document.getElementById("btn-save-settings");
    if (saveSettings)
        saveSettings.onclick = saveSettingsCmd;
}

// ===== Azioni =====

function setBusy(v) {
    busy = v;
    render();
}

async function refresh() {
    setBusy(true);
    try {
        const [list, st] = await Promise.all([api("list"), api("settings")]);
        if (!list.ok) throw new Error(list.error);
        services = list.services;
        avahi = list.avahi;
        if (!st.ok) throw new Error(st.error);
        settings.ipv4 = st.ipv4;
        settings.ipv6 = st.ipv6;
        settings.wide_area = st.wide_area;
        setNotice("ok", "Data updated.");
    } catch (e) {
        setNotice("err", String(e.message || e));
    }
    setBusy(false);
}

// Type effettivo: "" = dash (non impostato); con custom… = quello digitato.
function effectiveType() {
    const sel = document.getElementById("f-type").value;
    if (sel === "__custom__")
        return (document.getElementById("f-type-custom").value || "").trim();
    return sel;
}

// Port e TXT: sempre visibili, abilitati solo quando il type è impostato.
function syncFormEnabled() {
    const hasType = effectiveType().length > 0;
    document.getElementById("f-port").disabled = !hasType;
    document.getElementById("f-txt").disabled = !hasType;
}

function formValue() {
    const type = effectiveType() || null;
    const portRaw = document.getElementById("f-port").value.trim();
    const txt = type
        ? document.getElementById("f-txt").value.split("\n").map(l => l.trim()).filter(l => l.length > 0)
        : [];
    // Issue 35: il campo è la parte variabile; il dominio è sempre "local".
    // Se l'utente ha digitato comunque un ".local" finale lo togliamo (no
    // "test.local.local").
    let nameRaw = document.getElementById("f-name").value.trim();
    if (/\.local$/i.test(nameRaw))
        nameRaw = nameRaw.slice(0, -6);
    return {
        // old = chiave al momento dell'apertura del form: il backend la usa
        // per il rename (issue 31); in add è null e viene ignorata.
        old: editing,
        name: nameRaw,
        domain: "local",
        ip: document.getElementById("f-ip").value.trim() || null,
        type,
        port: type && portRaw !== "" ? parseInt(portRaw, 10) : null,
        txt,
        noreverse: document.getElementById("f-noreverse").checked,
    };
}

async function saveService() {
    const args = formValue();
    if (!args.name) { setNotice("err", "Enter a name."); render(); return; }
    if (args.type && (args.port == null || isNaN(args.port))) {
        setNotice("err", "Port is required when a type is set."); render(); return;
    }
    setBusy(true);
    try {
        const r = await api("save", args);
        if (!r.ok) throw new Error(r.error);
        if (r.note) setNotice("err", r.note);
        else setNotice("ok", r.message);
        formOpen = false;
        editing = null;
        await reloadLists();
    } catch (e) {
        setNotice("err", String(e.message || e));
    }
    setBusy(false);
}

async function removeService(name) {
    if (!window.confirm("Remove mDNS service " + name + "?"))
        return;
    setBusy(true);
    try {
        const r = await api("remove", { name });
        if (!r.ok) throw new Error(r.error);
        setNotice("ok", r.message);
        await reloadLists();
    } catch (e) {
        setNotice("err", String(e.message || e));
    }
    setBusy(false);
}

async function saveSettingsCmd() {
    const args = {
        ipv4: document.getElementById("s-ipv4").checked,
        ipv6: document.getElementById("s-ipv6").checked,
        wide_area: document.getElementById("s-wide").checked,
    };
    setBusy(true);
    try {
        const r = await api("set-settings", args);
        if (!r.ok) throw new Error(r.error);
        settings.ipv4 = r.ipv4;
        settings.ipv6 = r.ipv6;
        settings.wide_area = r.wide_area;
        setNotice(r.note ? "err" : "ok", r.note || r.message);
        await reloadLists();
    } catch (e) {
        setNotice("err", String(e.message || e));
    }
    setBusy(false);
}

async function reloadLists() {
    try {
        const list = await api("list");
        if (list.ok) {
            services = list.services;
            avahi = list.avahi;
        }
    } catch (e) {
        // Non bloccante: lo stato mostrera' l'errore al prossimo refresh.
    }
}

// ===== Aggiornamento =====

async function checkUpdate() {
    checkStatus = { text: "Checking for updates…" };
    render();
    try {
        const r = await api("update-check");
        if (r && r.installed)
            ver.installed = String(r.installed);
        if (r && r.ok && r.update_available) {
            update = { available: true, installed: r.installed, latest: r.latest };
            checkStatus = null;
        } else if (r && r.ok && r.error) {
            update = null;
            checkStatus = { error: "Update check failed: " + r.error };
        } else if (r && r.ok) {
            update = null;
            checkStatus = { text: "Up to date (v" + r.installed + ")" };
        } else {
            update = null;
            checkStatus = { error: "Update check failed: invalid response from backend" };
        }
        render();
    } catch (e) {
        // Non bloccante: niente banner, ma la ragione resta visibile sotto l'header.
        update = null;
        checkStatus = { error: "Update check failed: " + (e.message || e) };
        console.warn("update-check failed: " + (e.message || e));
        render();
    }
}

function checkStatusLine() {
    if (!checkStatus)
        return "";
    const cls = checkStatus.error ? "check-status err" : "check-status";
    return `<p class="${cls}">${esc(checkStatus.error || checkStatus.text)}</p>`;
}

async function installUpdate() {
    setBusy(true);
    try {
        const r = await api("update");
        if (!r.ok) throw new Error(r.error);
        setNotice("ok", r.message);
        update = null;
        await reloadLists();
    } catch (e) {
        setNotice("err", String(e.message || e));
    }
    setBusy(false);
}

// ===== Start =====

function main() {
    render();
    refresh();
    checkUpdate();
}

document.addEventListener("DOMContentLoaded", main);

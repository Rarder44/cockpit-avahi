#!/usr/bin/env node
/* Test del blocco tema (issue 32): decisione auto/dark/light + re-apply su
 * eventi (storage, cockpit-style, mq change). Estrae il blocco
 * "(function theme() {...})();" da package/main.js e lo gira in un contesto
 * vm con stub minimi di window/document/localStorage/matchMedia.
 *
 * Esegue: node tools/test_theme.js
 */
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const SRC = fs.readFileSync(path.join(__dirname, "..", "package", "main.js"), "utf8");
const M = SRC.match(/\(function theme\(\) \{[\s\S]*?\n\}\)\(\);/);

const FAILS = [];
function check(name, cond, detail) {
    if (cond) console.log("PASS " + name);
    else { console.log("FAIL " + name + (detail ? " " + detail : "")); FAILS.push(name); }
}

if (!M) { console.log("FAIL theme-block-not-found"); process.exit(1); }

// Un contesto per caso: style = valore localStorage ("shell:style") o null.
function makeCtx(style, prefers) {
    const store = {};
    if (style !== null) store["shell:style"] = style;
    const classes = new Set();
    const listeners = { storage: [], "cockpit-style": [] };
    const mq = {
        matches: prefers,
        addEventListener(type, f) { if (type === "change") listeners.mq = f; },
    };
    const win = {
        matchMedia: () => mq,
        addEventListener(type, f) { (listeners[type] = listeners[type] || []).push(f); },
    };
    const ctx = {
        CustomEvent: class CustomEvent {
            constructor(type, opts) { this.type = type; this.detail = opts && opts.detail; }
        },
        localStorage: {
            getItem: k => (k in store ? store[k] : null),
            setItem: (k, v) => { store[k] = String(v); },
        },
        document: {
            documentElement: {
                classList: {
                    toggle(c, on) { on ? classes.add(c) : classes.delete(c); },
                },
            },
        },
        window: win,
    };
    return { ctx, classes, listeners, store, mq };
}

function hasDark(t) { return t.classes.has("pf-v6-theme-dark"); }

// 1) auto + sistema dark → dark
let t = makeCtx(null, true);
vm.createContext(t.ctx); vm.runInContext(M[0], t.ctx);
check("auto-dark", hasDark(t));

// 2) auto + sistema light → light
t = makeCtx(null, false);
vm.createContext(t.ctx); vm.runInContext(M[0], t.ctx);
check("auto-light", !hasDark(t));

// 3) esplicito dark + sistema light → dark
t = makeCtx("dark", false);
vm.createContext(t.ctx); vm.runInContext(M[0], t.ctx);
check("explicit-dark", hasDark(t));

// 4) esplicito light + sistema dark → light
t = makeCtx("light", true);
vm.createContext(t.ctx); vm.runInContext(M[0], t.ctx);
check("explicit-light", !hasDark(t));

// 5) evento storage (switcher shell) → re-apply
t = makeCtx(null, false);
vm.createContext(t.ctx); vm.runInContext(M[0], t.ctx);
check("pre-storage-light", !hasDark(t));
t.store["shell:style"] = "dark";
t.listeners.storage[0]({ key: "shell:style" });
check("storage-event-dark", hasDark(t));

// 6) evento cockpit-style (switcher shell, stessa pagina) → re-apply
t = makeCtx(null, false);
vm.createContext(t.ctx); vm.runInContext(M[0], t.ctx);
t.store["shell:style"] = "dark";
t.listeners["cockpit-style"][0](new t.ctx.CustomEvent("cockpit-style", { detail: { style: "dark" } }));
check("cockpit-style-event-dark", hasDark(t));

// 7) change di prefers-color-scheme (auto) → re-apply
t = makeCtx(null, false);
vm.createContext(t.ctx); vm.runInContext(M[0], t.ctx);
check("pre-mq-light", !hasDark(t));
t.mq.matches = true;
t.listeners.mq();
check("mq-change-dark", hasDark(t));

process.exit(FAILS.length ? 1 : 0);

// Visual front end for sighted viewers. All logic lives in the Python
// assistant; this page only renders state and forwards key presses.
const $ = (s) => document.querySelector(s);
let state = null;
let lastLogLen = 0;

const PRESETS = [
  { label: "📧 Gmail", app: "Google Chrome", title: "Inbox (12) - Gmail", site: "Gmail" },
  { label: "💬 WhatsApp", app: "WhatsApp", title: "WhatsApp" },
  { label: "💬 Google Chat", app: "Google Chrome", title: "Google Chat - Lab group", site: "Google Chat" },
  { label: "📊 Google Sheets (grades)", app: "Google Chrome", title: "EECS 495 Grades - Google Sheets", site: "Google Sheets" },
  { label: "💼 Slack", app: "Slack", title: "Slack - #course-staff" },
  { label: "📅 Calendar", app: "Calendar", title: "Calendar - Office hours" },
  { label: "📽 PowerPoint", app: "Microsoft PowerPoint", title: "Lecture 13 - Trees.pptx" },
  { label: "🧑‍💻 Terminal demo", app: "Terminal", title: "python3 live_demo.py" },
  { label: "🌐 Python docs", app: "Google Chrome", title: "functools - Python docs", site: "Python docs" },
];

const COLORS = [
  [/gmail/i, "#d93025"], [/whatsapp/i, "#25d366"], [/google chat/i, "#00897b"], [/sheets/i, "#188038"],
  [/slack/i, "#4a154b"], [/powerpoint/i, "#c43e1c"], [/visual studio code|vs code/i, "#1f6feb"],
  [/terminal/i, "#333"], [/calendar/i, "#e8710a"], [/chrome/i, "#4285f4"],
];
const colorFor = (w) => {
  const hay = `${w.site || ""} ${w.app} ${w.title}`;
  for (const [re, c] of COLORS) if (re.test(hay)) return c;
  let h = 0; for (const ch of w.app) h = (h * 31 + ch.charCodeAt(0)) % 360;
  return `hsl(${h} 55% 42%)`;
};
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function post(path, body) {
  await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
}

// ---------- keyboard -----------------------------------------------------
function modText() {
  const m = state?.modifier || { ctrl: true, alt: true };
  const mac = /Mac/.test(navigator.platform);
  return [m.ctrl && "Ctrl", m.alt && (mac ? "⌥ Option" : "Alt"), m.shift && "Shift", m.meta && "⌘"].filter(Boolean).join(" + ");
}
function keyFromEvent(e) {
  if (e.code.startsWith("Key")) return e.code.slice(3);
  if (e.code.startsWith("Digit")) return e.code.slice(5);
  if (/^Numpad\d$/.test(e.code)) return e.code.slice(-1);
  return null;
}
document.addEventListener("keydown", (e) => {
  if (!state) return;
  if (e.key === "Escape" && state.help_mode) { e.preventDefault(); post("/api/key", { key: "ESC" }); return; }
  const m = state.modifier;
  if (e.ctrlKey !== !!m.ctrl || e.altKey !== !!m.alt || e.metaKey !== !!m.meta) return;
  if (m.shift && !e.shiftKey) return;
  const key = keyFromEvent(e);
  if (!key) return;
  e.preventDefault();
  const shift = !m.shift && e.shiftKey;
  press(key, shift);
});
function press(key, shift = false) {
  post("/api/key", { key, shift });
}
// The keycap is driven by server state, so it also shows presses made
// while another app was in front (global shortcuts).
let lastKeyN = null;
function renderKeycap() {
  const lk = state.last_key;
  const n = lk ? lk.n : 0;
  const first = lastKeyN === null;
  if (n === lastKeyN) return;
  lastKeyN = n;
  if (first || !lk) return; // don't replay an old key press on page load
  showKeycap(`${modText()}${lk.shift ? " + Shift" : ""} + ${lk.key}`);
  flashShortcut(lk.key);
}
let capTimer;
function showKeycap(text) {
  const k = $("#keycap"); k.textContent = text; k.classList.add("show");
  clearTimeout(capTimer); capTimer = setTimeout(() => k.classList.remove("show"), 1400);
}
function flashShortcut(key) {
  const b = document.querySelector(`.shortcuts button[data-key="${key}"]`);
  if (!b) return; b.classList.add("hit"); setTimeout(() => b.classList.remove("hit"), 600);
}

// ---------- rendering ----------------------------------------------------
function render() {
  document.title = state.title || "Classroom AV Assistant";
  document.body.classList.toggle("help", state.help_mode);
  $("#helpBanner").hidden = !state.help_mode;
  $("#helpKey").textContent = `${modText()} + H`;
  $("#liveBadge").hidden = !state.live;
  document.querySelectorAll("kbd.mod").forEach((k) => (k.textContent = modText()));

  // remember focus so re-rendering doesn't lose keyboard / screen-reader position
  const focusKey = document.activeElement?.dataset?.focus;

  renderSpoken();
  renderScreens();
  renderWindows();
  renderShortcuts();
  renderBlocklist();
  renderKeycap();
  $("#globalBadge").hidden = !state.global_hotkeys;
  $("#localBadge").hidden = !!state.global_hotkeys;

  if (focusKey) document.querySelector(`[data-focus="${CSS.escape(focusKey)}"]`)?.focus();
}

function renderSpoken() {
  const spoken = state.log.filter((l) => l.spoken);
  const latest = spoken[spoken.length - 1];
  const el = $("#latest");
  if (latest && state.log.length !== lastLogLen) {
    el.textContent = latest.text;
    el.className = `latest ${latest.kind}`;
  }
  lastLogLen = state.log.length;
  $("#log").innerHTML = state.log.slice().reverse().map((l) => {
    const t = new Date(l.t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    return `<li class="${l.spoken ? "spoken" : ""}"><time>${t}</time>${l.spoken ? "🔊 " : ""}${esc(l.text)}</li>`;
  }).join("");
}

const prevScreens = {};
function renderScreens() {
  for (const s of state.screens) {
    const slot = document.querySelector(`.slot[data-screen="${s.number}"]`);
    if (!slot) continue;
    const sig = JSON.stringify([s.state, s.window?.id, s.pinned, s.reason]);
    const changed = prevScreens[s.number] && prevScreens[s.number] !== sig;
    prevScreens[s.number] = sig;

    let body, label;
    if (s.state === "on") {
      const w = s.window;
      body = `<div class="body"><div class="bar" style="background:${colorFor(w)}">${esc(w.app)}</div>
        <div class="content"><b>${esc(w.title)}</b><i></i><i></i><i></i></div></div>`;
      label = `showing ${w.spoken}`;
    } else if (s.state === "off") {
      const why = s.reason === "manual" ? "blocked by instructor" : esc(s.reason);
      body = `<div class="body"><strong>OUTPUT OFF</strong><span>${why}</span></div>`;
      label = `output off, ${s.reason === "manual" ? "blocked by instructor" : s.reason}`;
    } else {
      body = `<div class="body">No input</div>`;
      label = "no input";
    }
    slot.innerHTML = `
      <div class="screen ${s.kind} ${s.state}${changed ? " flash" : ""}" role="img"
           aria-label="Screen ${s.number}, ${esc(s.name)}: ${esc(label)}${s.pinned ? ", pinned" : ", mirroring laptop"}">
        <header><b>${s.number}</b><span class="tag ${s.pinned ? "pin" : ""}">${s.pinned ? "PINNED" : "MIRROR"}</span></header>
        ${body}
      </div>
      <div class="loc">${esc(s.name)}</div>`;
    if (changed) setTimeout(() => slot.querySelector(".screen")?.classList.remove("flash"), 250);
  }
}

function renderWindows() {
  $("#windows").innerHTML = state.windows.map((w) => {
    const flags = [];
    if (w.active) flags.push(`<span class="flag act">ACTIVE</span>`);
    if (w.blocked) flags.push(`<span class="flag block">BLOCKED${w.manual_blocked ? " (manual)" : ""}</span>`);
    else if (w.risky) flags.push(`<span class="flag warn">SENSITIVE?</span>`);
    const where = w.screens.length ? `on screens ${w.screens.join(", ")}` : "not on any screen";
    return `<li>
      <button class="win ${w.active ? "active" : ""}" data-focus="win-${w.id}" data-act="focus" data-id="${w.id}"
        aria-label="${esc(w.spoken)}${w.active ? ", active" : ""}${w.blocked ? ", blocked" : ""}, ${where}">
        <span class="sw" style="background:${colorFor(w)}"></span>
        <span class="t">${esc(w.app)}<span>${esc(w.title)} · ${where}</span></span>${flags.join("")}
      </button>
      <button data-focus="close-${w.id}" data-act="close" data-id="${w.id}" aria-label="Close ${esc(w.spoken)}">✕</button>
    </li>`;
  }).join("") || `<li class="hint">No windows open.</li>`;
}

function renderShortcuts() {
  const mt = modText();
  const sc = state.shortcuts;
  const order = [...sc.filter((s) => !/\d/.test(s.key)), ...sc.filter((s) => /\d/.test(s.key))];
  const html = order.map((s) => `<li><button data-focus="sc-${s.key}" data-key="${s.key}"
      aria-label="${mt} ${s.key}: ${esc(s.name)}. ${esc(s.description)}">
      <span><kbd>${mt.replace(/ \+ /g, "+")}+${s.key}</kbd></span>
      <span>${esc(s.name)}<small>${esc(s.description)}</small></span></button></li>`).join("");
  if ($("#shortcuts").dataset.sig !== html) { $("#shortcuts").innerHTML = html; $("#shortcuts").dataset.sig = html; }
}

function renderBlocklist() {
  $("#blocklist").innerHTML = state.blocklist.map((e) =>
    `<li>${esc(e)}<button data-focus="bl-${esc(e)}" data-remove="${esc(e)}" aria-label="Remove ${esc(e)} from block list">✕</button></li>`
  ).join("") || `<li>empty</li>`;
  $("#undo").innerHTML = state.undo.slice().reverse().map((d) => `<li>${esc(d)}</li>`).join("") || `<li>nothing yet</li>`;
}

// ---------- clicks ------------------------------------------------------------
document.addEventListener("click", (e) => {
  const t = e.target.closest("button");
  if (!t) return;
  if (t.dataset.act === "focus") post("/api/focus", { id: +t.dataset.id });
  else if (t.dataset.act === "close") post("/api/close", { id: +t.dataset.id });
  else if (t.dataset.key) press(t.dataset.key);
  else if (t.dataset.remove) post("/api/blocklist", { remove: t.dataset.remove });
  else if (t.dataset.preset) {
    const p = PRESETS[+t.dataset.preset];
    post("/api/open", { app: p.app, title: p.title, site: p.site });
  }
});
$("#presets").innerHTML = PRESETS.map((p, i) => `<button data-preset="${i}">${p.label}</button>`).join("");
$("#customForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  post("/api/open", { app: f.get("app"), title: f.get("title") });
  e.target.reset();
});
$("#blockForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const v = new FormData(e.target).get("entry");
  if (v) post("/api/blocklist", { add: v });
  e.target.reset();
});

// ---------- live updates -----------------------------------------------------
function connect() {
  const es = new EventSource("/api/events");
  es.onmessage = (e) => { state = JSON.parse(e.data); render(); };
  es.onerror = () => { es.close(); setTimeout(connect, 1500); };
}
connect();

"use strict";
// ---------- helpers: DOM is built with textContent only (Discord names are never parsed as HTML)
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k.startsWith("aria-")) el.setAttribute(k, String(v));
    else if (v === true) el.setAttribute(k, "");
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return el;
}
const SVGNS = "http://www.w3.org/2000/svg";
function svg(paths, props) {
  const el = document.createElementNS(SVGNS, "svg");
  el.setAttribute("viewBox", "0 0 24 24"); el.setAttribute("aria-hidden", "true");
  for (const [k, v] of Object.entries(props || {})) el.setAttribute(k, v);
  for (const d of [].concat(paths)) { const p = document.createElementNS(SVGNS, "path"); p.setAttribute("d", d); el.append(p); }
  return el;
}
// brand mark: a radar (the same idea as the status light on the control tab)
const logo = () => {
  const el = document.createElementNS(SVGNS, "svg");
  el.setAttribute("viewBox", "0 0 32 32"); el.setAttribute("aria-hidden", "true");
  const add = (tag, attrs) => { const n = document.createElementNS(SVGNS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); el.append(n); };
  add("circle", { cx: 16, cy: 16, r: 14, fill: "none", stroke: "#22e07a", "stroke-opacity": ".35", "stroke-width": "1.5" });
  add("circle", { cx: 16, cy: 16, r: 8, fill: "none", stroke: "#22e07a", "stroke-opacity": ".6", "stroke-width": "1.5" });
  add("circle", { cx: 16, cy: 16, r: 2.6, fill: "#8dffc0" });
  add("path", { class: "arc", d: "M16 16 L16 2 A14 14 0 0 1 28.1 9z", fill: "#22e07a", "fill-opacity": ".35" });
  return el;
};
const $app = document.getElementById("app");
const fmt = n => Number(n).toLocaleString("en-US");

function toast(msg, bad) {
  const t = h("div", { class: "toast" + (bad ? " bad" : "") }, msg);
  document.getElementById("toasts").append(t);
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 250); }, bad ? 6000 : 3000);
}

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  let r;
  try { r = await fetch(path, opt); } catch { throw new Error("ما قدرت أوصل للوحة. تأكد انها شغالة بالتيرمنال"); }
  let data = {};
  try { data = await r.json(); } catch {}
  if (r.status === 401 && path !== "/api/login") { showLogin(); throw new Error("انتهت الجلسة، سجّل دخول من جديد"); }
  if (!r.ok) { const err = new Error(data.error || "صار خطأ"); err.data = data; throw err; }
  return data;
}
const bot = (path, body) => api("/api/b" + path, body);
async function act(fn, okMsg) {
  try { const r = await fn(); if (okMsg) toast(okMsg); return r; }
  catch (e) { toast(e.message, true); return null; }
}

// ---------- state
const S = { tab: "control", state: null, since: 0, lines: [], eco: null, admins: null, members: null, channels: null, selected: null, mode: "msg",
  sort: { key: "balance", dir: -1 }, limit: 100, pendingRestart: false, leave: null };
const RENDERERS = {};   // tab id -> function that draws it (pages.js adds the other tabs)
// small per-device settings (text size, last channel). Never needed: every read is guarded.
const pref = {
  get(k, d) { try { const v = localStorage.getItem("panel." + k); return v == null ? d : v; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("panel." + k, v); } catch {} },
};
function applyTextSize() { document.body.style.fontSize = ({ s: "15px", m: "17px", l: "20px" })[pref.get("size", "m")] || "17px"; }
applyTextSize();
let pollTimer = null;

// ---------- login
function showLogin() {
  clearInterval(pollTimer);
  const pw = h("input", { type: "password", autocomplete: "current-password", dir: "ltr", placeholder: "الباسوورد" });
  const err = h("p", { class: "muted", style: "color:var(--bad);min-height:1.5em" });
  const go = async () => {
    try { await api("/api/login", { password: pw.value }); startApp(); }
    catch (e) { err.textContent = e.message; }
  };
  pw.addEventListener("keydown", e => e.key === "Enter" && go());
  $app.replaceChildren(h("div", { class: "loginstage", "aria-hidden": "true" }, h("i"), h("i"), h("i"), h("i")),
    h("div", { class: "login" }, h("div", { class: "section" },
    h("div", { class: "brand" }, logo(), "لوحة تحكم البوت"),
    h("p", { class: "muted" }, "الباسوورد يظهر بالتيرمنال وموجود بملف panel_config.json"),
    h("div", { class: "field" }, pw), err,
    h("button", { class: "btn primary", style: "width:100%", onclick: go }, "دخول"))));
  pw.focus();
}

// ---------- shell
const TABS = [["control", "التحكم"], ["money", "الفلوس"], ["admins", "الأدمنز"], ["msgs", "الرسائل"], ["voice", "الصوت"],
  ["words", "الكلمات"], ["files", "الملفات"], ["settings", "الإعدادات"]];
const TAB_ICON = {
  control: "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6",
  money: ["M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0", "M14.5 9.2c-.5-.8-1.4-1.2-2.5-1.2-1.4 0-2.5.8-2.5 2s1.1 1.7 2.5 2 2.5.8 2.5 2-1.1 2-2.5 2c-1.1 0-2-.4-2.5-1.2M12 6.5V8M12 16v1.5"],
  admins: "M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z",
  msgs: "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z",
  voice: ["M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z", "M5 11a7 7 0 0 0 14 0M12 18v3"],
  words: "M4 6V4h16v2M12 4v16M9 20h6",
  files: "M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  settings: ["M9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0", "M12 2.5v3M12 18.5v3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M2.5 12h3M18.5 12h3M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1"],
};
const rail$ = {};
let $main;
function startApp() {
  S.since = 0; S.lines = [];
  const rail = h("nav", { class: "rail", role: "tablist" },
    h("div", { class: "brand" }, logo(), "لوحة البوت"),
    h("div", { class: "railstat" }, rail$.dot = h("span", { class: "dot" }), rail$.text = h("span", null, "...")),
    rail$.restart = h("button", { class: "btn small hidden restartnote", onclick: () => { setTab("control"); doBot("restart", "انعاد تشغيل البوت"); } }, "أعد التشغيل لتطبيق التعديل"),
    TABS.map(([id, label]) => h("button", { class: "tab", role: "tab", "data-tab": id, "aria-selected": id === S.tab, onclick: () => setTab(id) }, svg(TAB_ICON[id]), h("span", null, label))),
    h("div", { class: "spacer" }),
    h("button", { class: "btn small logout", onclick: async () => { await act(() => api("/api/logout", {})); showLogin(); } }, "خروج"));
  $main = h("main");
  $app.replaceChildren(h("div", { class: "shell" }, rail, $main));
  render();
  poll();
  clearInterval(pollTimer);
  pollTimer = setInterval(poll, 2000);
}
function setTab(id) {
  if (id !== S.tab && S.leave && !S.leave()) return;   // unsaved work in the file editor
  S.leave = null;
  S.tab = id;
  document.querySelectorAll(".rail .tab").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === id));
  render();
}
const online = () => !!(S.state && S.state.api_online);

async function poll() {
  try {
    const st = await api("/api/state?since=" + S.since);
    const was = online();
    S.state = st; S.since = st.next;
    if (st.lines.length) { S.lines.push(...st.lines.map(l => l.t)); S.lines = S.lines.slice(-1500); }
    if (S.tab === "control") updateControl();
    updateRail();
    if (online() !== was && ["money", "admins", "msgs"].includes(S.tab)) render();   // bot went up/down: reload the data tabs
  } catch (e) { /* login screen or panel down is handled in api() */ }
}

function updateRail() {
  const st = S.state; if (!st || !rail$.dot) return;
  const ready = st.bot && st.bot.ready;
  const state = st.api_online && ready ? "on" : st.running || st.api_online ? "mid" : "off";
  rail$.dot.className = "dot " + state;
  rail$.text.textContent = state === "on" ? "البوت شغال" : state === "mid" ? (st.waiting_input ? "ينتظر جوابك" : "يشتغل...") : "البوت واقف";
  if (state === "off") S.pendingRestart = false;
  rail$.restart.classList.toggle("hidden", !(S.pendingRestart && (st.running || st.api_online)));
}
function render() {
  if (!$main) return;
  $main.replaceChildren();
  $main.classList.remove("enter"); void $main.offsetWidth; $main.classList.add("enter");   // restarts the short entrance animation
  (RENDERERS[S.tab] || RENDERERS.control)();
}
function offline(what) {
  return h("div", { class: "empty" }, `شغّل البوت حتى تظهر ${what} هنا`,
    h("div", { style: "margin-top:12px" }, h("button", { class: "btn primary", onclick: () => { setTab("control"); } }, "روح للتحكم")));
}

// ---------- control tab
let ui = {};
const lineClass = t => t.startsWith("[panel]") || / PANEL /.test(t) ? "panel-line" : /error|traceback|FAILED/i.test(t) ? "err" : "";
RENDERERS.control = renderControl;
function renderControl() {
  ui = { rendered: 0, mode: "live", askFocused: false };
  ui.lamp = h("div", { class: "lamp" });
  ui.title = h("h1"); ui.sub = h("div", { class: "muted" }); ui.facts = h("div", { class: "facts" });
  ui.start = h("button", { class: "btn primary big", onclick: () => doBot("start", "انشغّل البوت") }, "شغّل البوت");
  ui.restart = h("button", { class: "btn", onclick: () => doBot("restart", "انعاد تشغيل البوت") }, "أعد التشغيل");
  ui.stop = h("button", { class: "btn danger", onclick: () => doBot("stop", "وقف البوت") }, "أوقف البوت");
  ui.console = h("div", { class: "console", role: "log", tabindex: "0" });
  ui.filter = h("input", { type: "search", placeholder: "ابحث بالكونسول", class: "grow" });
  ui.paused = h("input", { type: "checkbox" });
  ui.modeSeg = h("div", { class: "seg", style: "margin:0" },
    [["live", "مباشر"], ["log", "log.log"]].map(([id, label]) => h("button", { "data-m": id, "aria-pressed": id === "live", onclick: () => setConsoleMode(id) }, label)));
  ui.input = h("input", { dir: "ltr", class: "grow", autocomplete: "off", placeholder: "اكتب جواب للبوت هنا" });
  ui.sendBtn = h("button", { class: "btn primary", onclick: sendInput }, "إرسال");
  ui.input.addEventListener("keydown", e => e.key === "Enter" && sendInput());
  ui.askNote = h("div", { class: "asknote hidden" }, "البوت يسألك سؤال (أول تشغيل). اكتب الجواب هنا واضغط إرسال.");
  ui.inputBar = h("div", { class: "inputbar hidden" }, ui.askNote, h("div", { class: "row" }, ui.input, ui.sendBtn));
  ui.filter.addEventListener("input", () => { ui.mode === "log" ? loadLog() : redrawConsole(); });
  $main.append(
    h("section", { class: "section" }, h("div", { class: "hero" }, ui.lamp, h("div", { class: "grow" }, ui.title, ui.sub, ui.facts)),
      h("div", { class: "row", style: "margin-top:16px" }, ui.start, ui.restart, ui.stop)),
    h("section", { class: "section" },
      h("div", { class: "row", style: "justify-content:space-between;margin-bottom:10px" }, h("h2", null, "الكونسول"), ui.modeSeg),
      h("div", { class: "row toolbar" }, ui.filter,
        h("label", { class: "check" }, ui.paused, "وقّف النزول"),
        h("button", { class: "btn small", title: "ينزّل الكونسول كملف نصي", onclick: downloadConsole }, "تنزيل"),
        h("button", { class: "btn small", onclick: () => { if (ui.mode === "log") loadLog(); else { S.lines = []; ui.rendered = 0; ui.console.replaceChildren(); } } }, "مسح / تحديث")),
      ui.console, ui.inputBar));
  redrawConsole();
  updateControl();
}
async function doBot(what, msg) {
  [ui.start, ui.restart, ui.stop].forEach(b => b && (b.disabled = true));
  if (what === "restart") S.pendingRestart = false;
  await act(() => api("/api/bot/" + what, {}), msg);
  await poll();
}
function setConsoleMode(mode) {
  ui.mode = mode;
  ui.modeSeg.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.m === mode));
  if (mode === "log") loadLog(); else redrawConsole();
}
async function loadLog() {
  const r = await act(() => api("/api/log?lines=600&q=" + encodeURIComponent(ui.filter.value.trim())));
  if (!r) return;
  ui.console.replaceChildren(...(r.exists ? r.lines.map(t => h("div", { class: lineClass(t) }, t || " ")) : [h("div", { class: "muted" }, "ما فيه log.log بعد")]));
  ui.console.scrollTop = ui.console.scrollHeight;
}
const lineVisible = t => { const q = ui.filter.value.trim().toLowerCase(); return !q || t.toLowerCase().includes(q); };
function redrawConsole() {
  if (ui.mode !== "live") return;
  ui.console.replaceChildren(...S.lines.filter(lineVisible).map(t => h("div", { class: lineClass(t) }, t || " ")));
  ui.rendered = S.lines.length;
  ui.console.scrollTop = ui.console.scrollHeight;
}
function downloadConsole() {
  const text = (ui.mode === "log" ? [...ui.console.children].map(d => d.textContent) : S.lines).join("\n");
  const a = h("a", { href: URL.createObjectURL(new Blob([text], { type: "text/plain" })), download: "console.txt" });
  document.body.append(a); a.click(); a.remove();
}
// the secret answer (token) is typed hidden
const askingSecret = () => S.lines.slice(-6).some(t => /token/i.test(t) && !/\(y\/n\)/i.test(t));
async function sendInput() {
  const text = ui.input.value;
  if (!text.trim()) return toast("اكتب الجواب أول", true);
  const secret = ui.input.type === "password";
  ui.input.value = "";
  await act(() => api("/api/bot/input", { text, secret }));
  await poll();
}
function duration(sec) {
  sec = Math.max(0, Math.floor(sec));
  const d = Math.floor(sec / 86400), hh = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60);
  return d ? `${d} يوم ${hh} ساعة` : hh ? `${hh} ساعة ${m} دقيقة` : m ? `${m} دقيقة` : `${sec} ثانية`;
}
function updateControl() {
  const st = S.state; if (!st || !ui.lamp) return;
  const ready = st.bot && st.bot.ready;
  const state = st.api_online && ready ? "on" : st.running || st.api_online ? "mid" : "off";
  ui.lamp.className = "lamp " + state;
  ui.title.textContent = state === "on" ? "البوت شغال" : state === "mid" ? (st.waiting_input ? "البوت ينتظر جوابك" : "البوت يشتغل...") : "البوت واقف";
  ui.sub.textContent = st.external ? "هذا البوت شغال برا اللوحة" : state === "off" && st.exit_code ? `وقف برمز خروج ${st.exit_code}، شوف الكونسول تحت` : (st.bot && st.bot.name) || "";
  const facts = [];
  if (st.bot && st.bot.ready) {
    facts.push(["الاسم", st.bot.name], ["السيرفرات", st.bot.guilds], ["البنغ", st.bot.latency_ms == null ? "-" : st.bot.latency_ms + "ms"],
      ["الكومندات", `${st.bot.prefix_commands} + ${st.bot.slash_commands} slash`]);
    if (st.bot.started_at) facts.push(["مدة التشغيل", duration(st.server_time - st.bot.started_at)]);
  }
  ui.facts.replaceChildren(...facts.map(([k, v]) => h("div", null, h("span", { class: "muted" }, k), h("b", null, v))));
  const up = st.running || st.api_online;
  ui.start.classList.toggle("hidden", up); ui.restart.classList.toggle("hidden", !up); ui.stop.classList.toggle("hidden", !up);
  ui.start.disabled = ui.restart.disabled = ui.stop.disabled = false;
  // answer box: only for a bot started from the panel (the panel owns its keyboard)
  ui.inputBar.classList.toggle("hidden", !st.running);
  ui.inputBar.classList.toggle("ask", !!st.waiting_input);
  ui.askNote.classList.toggle("hidden", !st.waiting_input);
  if (st.waiting_input) {
    ui.input.type = askingSecret() ? "password" : "text";
    if (!ui.askFocused) { ui.askFocused = true; ui.input.focus(); }
  } else { ui.askFocused = false; ui.input.type = "text"; }
  if (ui.mode !== "live") return;
  const box = ui.console, atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  for (; ui.rendered < S.lines.length; ui.rendered++) {
    const t = S.lines[ui.rendered];
    if (lineVisible(t)) box.append(h("div", { class: lineClass(t) }, t || " "));
  }
  while (box.childElementCount > 1500) box.firstChild.remove();
  if (atEnd && !ui.paused.checked) box.scrollTop = box.scrollHeight;
}

// ---------- money tab
RENDERERS.money = renderMoney;
async function loadEco() { S.eco = await bot("/economy"); }
async function renderMoney() {
  if (!online()) return $main.append(offline("الفلوس"));
  const box = h("div"); $main.append(box);
  try { await loadEco(); } catch (e) { box.append(h("div", { class: "empty" }, e.message)); return; }
  drawMoney(box);
}
const csvCell = v => { let t = String(v ?? ""); if (/^[=+\-@]/.test(t)) t = "'" + t; return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t; };
function exportPlayers(users) {
  const rows = [["id", "name", "balance", "work_level", "luck_level", "extra_flips"], ...users.map(u => [u.id, u.name || "", u.balance, u.work_level, u.luck_level, u.cf_bonus])];
  const a = h("a", { href: URL.createObjectURL(new Blob(["\ufeff" + rows.map(r => r.map(csvCell).join(",")).join("\n")], { type: "text/csv" })), download: "players.csv" });
  document.body.append(a); a.click(); a.remove();
}
function drawMoney(box) {
  const e = S.eco, sel = e.users.find(u => u.id === S.selected);
  const luck = h("input", { class: "num", type: "number", min: "0", max: "100", step: "any", value: e.luck_percent });
  const filter = h("input", { type: "search", placeholder: "ابحث باسم أو ID", value: S.filterText || "" });
  const amount = h("input", { class: "num", type: "number", min: "0", placeholder: "المبلغ" });
  const flips = h("input", { class: "num", type: "number", min: "0", placeholder: "عدد المحاولات" });
  const manual = h("input", { class: "num", inputmode: "numeric", placeholder: "ID الشخص" });
  const quick = h("div", { class: "row field" }, [100, 500, 1000, 10000, 100000, 1000000].map(n => h("button", { class: "btn small", onclick: () => { amount.value = n; } }, fmt(n))));
  const luckQuick = h("div", { class: "row", style: "margin-top:10px" }, [25, 50, 60, 75, 100].map(n => h("button", { class: "btn small", onclick: () => { luck.value = n; } }, n + "%")));
  const target = () => sel ? sel.id : manual.value.trim();
  const refresh = async () => { await loadEco(); drawMoney(box); };
  const money = mode => async () => {
    if (!target()) return toast("اختر شخص من القائمة أول", true);
    if (mode === "set" && !amount.value) return toast("اكتب المبلغ", true);
    if (await act(() => bot("/economy/money", { user_id: target(), mode, amount: amount.value }), "تم")) refresh();
  };
  const flipAct = mode => async () => {
    if (!target()) return toast("اختر شخص من القائمة أول", true);
    if (await act(() => bot("/economy/flips", { user_id: target(), mode, amount: flips.value }), "تم")) refresh();
  };
  const levelOptions = cur => Array.from({ length: e.max_level + 1 }, (_, i) => h("option", { value: i, selected: i === cur }, i === 0 ? "0 (بدون)" : "لفل " + i));
  const workSel = h("select", null, levelOptions(sel ? sel.work_level : 0));
  const luckSel = h("select", null, levelOptions(sel ? sel.luck_level : 0));
  const tbody = h("tbody"), more = h("div", { class: "row", style: "justify-content:center;margin-top:10px" });
  const cols = [["name", "الاسم"], ["balance", "الرصيد"], ["work_level", "العمل"], ["luck_level", "الحظ"], ["cf_used", "مراهنات"]];
  const sortBy = key => { S.sort = { key, dir: S.sort.key === key ? -S.sort.dir : (key === "name" ? 1 : -1) }; fill(); drawHead(); };
  const head = h("tr");
  const drawHead = () => head.replaceChildren(...cols.map(([key, label]) => h("th", null,
    h("button", { class: "thbtn", "aria-label": "رتّب حسب " + label, onclick: () => sortBy(key) }, label + (S.sort.key === key ? (S.sort.dir > 0 ? " ▲" : " ▼") : "")))));
  const fill = () => {
    S.filterText = filter.value;
    const q = filter.value.trim().toLowerCase(), { key, dir } = S.sort;
    const list = e.users.filter(u => !q || (u.name || "").toLowerCase().includes(q) || u.id.includes(q));
    list.sort((a, b) => (key === "name" ? (a.name || "~").localeCompare(b.name || "~") : (a[key] - b[key])) * dir);
    tbody.replaceChildren(...list.slice(0, S.limit).map(u =>
      h("tr", { class: u.id === S.selected ? "sel" : "", tabindex: "0", onclick: () => { S.selected = u.id === S.selected ? null : u.id; drawMoney(box); if (S.selected) box.querySelector("[data-editor]").scrollIntoView({ behavior: "smooth", block: "start" }); },
        onkeydown: ev => ev.key === "Enter" && ev.target.click() },
        h("td", null, u.name || ("ID " + u.id)), h("td", { class: "num" }, fmt(u.balance)), h("td", { class: "num" }, u.work_level), h("td", { class: "num" }, u.luck_level),
        h("td", { class: "num" }, `${u.cf_used}/${e.flips_max}` + (u.cf_bonus ? ` +${u.cf_bonus}` : "")))));
    more.replaceChildren(list.length > S.limit ? h("button", { class: "btn small", onclick: () => { S.limit += 200; fill(); } }, `اعرض أكثر (${S.limit} من ${list.length})`) : h("span", { class: "muted" }, list.length ? `${list.length} لاعب` : "لا نتيجة"));
  };
  filter.addEventListener("input", () => { S.limit = 100; fill(); }); fill(); drawHead();
  box.replaceChildren(
    h("section", { class: "section" },
      h("div", { class: "stats" }, h("div", null, h("span", { class: "muted" }, "اللاعبين"), h("b", null, e.users.length)),
        h("div", null, h("span", { class: "muted" }, "مجموع الفلوس"), h("b", { class: "num" }, fmt(e.total))),
        h("div", null, h("span", { class: "muted" }, "الأغنى"), h("b", null, e.users.length ? (e.users.reduce((a, b) => b.balance > a.balance ? b : a).name || "ID") : "-"))),
      h("label", null, "نسبة الحظ بالمراهنة (%)"),
      h("div", { class: "row" }, h("div", { class: "grow" }, luck),
        h("button", { class: "btn primary", onclick: async () => { if (await act(() => bot("/economy/luck", { percent: luck.value }), "انحفظت النسبة")) refresh(); } }, "حفظ"),
        h("button", { class: "btn", onclick: () => { luck.value = e.luck_default; } }, `الافتراضي ${e.luck_default}%`)), luckQuick),
    h("section", { class: "section" },
      h("div", { class: "row", style: "justify-content:space-between;margin-bottom:10px" }, h("h2", null, "اللاعبين"),
        h("div", { class: "row" }, h("button", { class: "btn small", onclick: refresh }, "تحديث"), h("button", { class: "btn small", onclick: () => exportPlayers(e.users) }, "تصدير CSV"))),
      h("div", { class: "field" }, filter),
      e.users.length ? h("div", { class: "tablewrap" }, h("table", null, h("thead", null, head), tbody), more)
        : h("div", { class: "empty" }, "ما أحد استخدم نظام الفلوس للحين")),
    h("section", { class: "section", "data-editor": "1" }, h("h2", null, sel ? `تعديل: ${sel.name || sel.id}` : "تعديل لاعب"),
      sel ? h("p", { class: "muted num" }, `الرصيد ${fmt(sel.balance)} · لفل العمل ${sel.work_level} · لفل الحظ ${sel.luck_level} · محاولات إضافية ${sel.cf_bonus}`)
        : h("div", { class: "empty", style: "margin-bottom:12px" }, "اضغط على اسم لاعب من القائمة فوق", h("details", { style: "margin-top:8px" }, h("summary", null, "أو اكتب ID شخص ما يظهر بالقائمة"), h("div", { style: "margin-top:8px" }, manual))),
      h("div", { class: "field" }, h("label", null, "المبلغ"), amount), quick,
      h("div", { class: "row field" }, h("button", { class: "btn primary", onclick: money("add") }, "أعطِ"),
        h("button", { class: "btn", onclick: money("remove") }, "اسحب"), h("button", { class: "btn", onclick: money("set") }, "حدد الرصيد")),
      h("details", { style: "margin-top:6px" }, h("summary", null, "اللفلات (العمل والحظ)"),
        h("div", { class: "row", style: "margin-top:10px" }, h("div", { class: "grow" }, h("label", null, "لفل العمل"), workSel), h("div", { class: "grow" }, h("label", null, "لفل الحظ"), luckSel),
          h("button", { class: "btn primary", onclick: async () => {
            if (!target()) return toast("اختر شخص من القائمة أول", true);
            if (await act(() => bot("/economy/levels", { user_id: target(), work_level: workSel.value, luck_level: luckSel.value }), "انحفظت اللفلات")) refresh();
          } }, "حفظ اللفلات"))),
      h("details", { style: "margin-top:6px" }, h("summary", null, "محاولات مراهنة إضافية"),
        h("div", { class: "field", style: "margin-top:10px" }, flips),
        h("div", { class: "row" }, h("button", { class: "btn primary", onclick: flipAct("add") }, "إضافة"),
          h("button", { class: "btn", onclick: flipAct("remove") }, "إنقاص"), h("button", { class: "btn", onclick: flipAct("set") }, "تحديد"))),
      sel ? h("details", { style: "margin-top:6px" }, h("summary", { style: "color:var(--bad)" }, "تصفير اللاعب"),
        h("p", { class: "muted" }, "يمسح الرصيد واللفلات والمحاولات. يرجع كأنه لاعب جديد."),
        h("button", { class: "btn danger", onclick: async () => {
          if (!confirm(`تصفير ${sel.name || sel.id} بالكامل؟`)) return;
          if (await act(() => bot("/economy/reset", { user_id: sel.id }), "انصفّر")) { S.selected = null; refresh(); }
        } }, "صفّر اللاعب")) : null),
    h("section", { class: "section" }, h("h2", null, "القرعات الشغالة"),
      e.lotteries.length ? h("div", { class: "tablewrap" }, h("table", null, h("tbody", null, e.lotteries.map(l =>
        h("tr", { style: "cursor:default" }, h("td", null, "رسوم " + fmt(l.fee)), h("td", null, l.players + " لاعب"), h("td", null, "الجائزة " + fmt(l.pot)))))))
        : h("div", { class: "empty" }, "ما فيه قرعة شغالة هسة")));
}

// ---------- admins tab
const TIER_INFO = [["owner", "اونرز", "var(--t-owner)"], ["high", "أدمن عالي", "var(--t-high)"], ["mid", "أدمن متوسط", "var(--t-mid)"], ["low", "أدمن عادي", "var(--t-low)"]];
RENDERERS.admins = renderAdmins;
async function loadMembers() { if (!S.members) S.members = (await bot("/members")).members; }
async function renderAdmins() {
  if (!online()) return $main.append(offline("الأدمنز"));
  const box = h("div"); $main.append(box);
  try { S.admins = await bot("/admins"); await loadMembers(); } catch (e) { box.append(h("div", { class: "empty" }, e.message)); return; }
  drawAdmins(box);
}
function drawAdmins(box) {
  const manual = h("input", { class: "num", inputmode: "numeric", placeholder: "أو اكتب ID" });
  const picker = h("select", null, h("option", { value: "" }, "اختر شخص من السيرفر"), S.members.map(m => h("option", { value: m.id }, `${m.name} (${m.user})`)));
  const tierSel = h("select", null, TIER_INFO.map(([id, label]) => h("option", { value: id }, label)));
  const refresh = async () => { S.admins = await bot("/admins"); drawAdmins(box); };
  const add = async () => {
    const id = picker.value || manual.value.trim();
    if (!id) return toast("اختر شخص أو اكتب ID", true);
    if (await act(() => bot("/admins/add", { user_id: id, tier: tierSel.value }), "انضاف")) refresh();
  };
  box.replaceChildren(
    h("section", { class: "section" }, h("h2", null, "إضافة"),
      h("div", { class: "row" }, h("div", { class: "grow" }, picker), h("div", { class: "grow" }, tierSel),
        h("button", { class: "btn primary", onclick: add }, "إضافة")),
      h("details", { style: "margin-top:10px" }, h("summary", null, "الشخص مو بالقائمة؟ اكتب ID"), h("div", { style: "margin-top:8px" }, manual))),
    h("section", { class: "section" }, TIER_INFO.map(([id, label, color]) => {
      const list = S.admins[id] || [];
      return h("div", { class: "tier", style: `--tc:${color}` }, h("h3", null, `${label} (${list.length})`),
        list.length ? h("div", { class: "chips" }, list.map(p => h("span", { class: "chip" }, p.name || ("ID " + p.id),
          h("button", { title: "إزالة", "aria-label": "إزالة " + (p.name || p.id), onclick: async () => {
            if (!confirm(`إزالة ${p.name || p.id} من ${label}؟`)) return;
            if (await act(() => bot("/admins/remove", { user_id: p.id, tier: id }), "انشال")) refresh();
          } }, "×"))))
          : h("p", { class: "muted" }, "ما فيه أحد"));
    })));
}

// ---------- messages tab
RENDERERS.msgs = renderMsgs;
async function renderMsgs() {
  if (!online()) return $main.append(offline("القنوات"));
  const box = h("div"); $main.append(box);
  try { if (!S.channels) S.channels = (await bot("/channels")).guilds; } catch (e) { box.append(h("div", { class: "empty" }, e.message)); return; }
  const chan = h("select", null, S.channels.map(g => h("optgroup", { label: g.name }, g.channels.map(c => h("option", { value: c.id }, "# " + c.name)))));
  chan.value = pref.get("channel", "") || chan.value;
  chan.addEventListener("change", () => pref.set("channel", chan.value));
  const text = h("textarea", { maxlength: "2000", placeholder: "اكتب الرسالة" });
  const etitle = h("input", { maxlength: "256", placeholder: "العنوان" });
  const edesc = h("textarea", { maxlength: "4096", placeholder: "الوصف" });
  const eurl = h("input", { dir: "ltr", placeholder: "https://..." });
  const ecolor = h("input", { type: "color", value: "#22e07a", style: "padding:2px;width:70px" });
  const ebox = h("div", { class: S.mode === "embed" ? "" : "hidden" },
    h("div", { class: "field" }, h("label", null, "العنوان"), etitle), h("div", { class: "field" }, h("label", null, "الوصف"), edesc),
    h("div", { class: "row" }, h("div", { class: "grow" }, h("label", null, "رابط (اختياري)"), eurl), h("div", null, h("label", null, "اللون"), ecolor)));
  const pm = h("div", { class: "pmsg" }), pe = h("div", { class: "pembed" }, h("b"), h("span"));
  const preview = h("div", { class: "preview" }, pm, pe);
  const upd = () => {
    pm.textContent = text.value; pm.classList.toggle("hidden", !text.value);
    const emb = S.mode === "embed" && (etitle.value || edesc.value);
    pe.classList.toggle("hidden", !emb);
    pe.firstChild.textContent = etitle.value; pe.lastChild.textContent = edesc.value; pe.style.setProperty("--ec", ecolor.value);
    if (!text.value && !emb) pm.classList.remove("hidden"), pm.textContent = "هنا تظهر معاينة الرسالة";
  };
  [text, etitle, edesc, ecolor].forEach(i => i.addEventListener("input", upd));
  const seg = h("div", { class: "seg" });
  const segBtn = (id, label) => h("button", { "aria-pressed": S.mode === id, onclick: () => { S.mode = id; ebox.classList.toggle("hidden", id !== "embed"); seg.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.m === id)); upd(); } }, label);
  seg.append(...[["msg", "رسالة"], ["embed", "Embed"]].map(([id, l]) => { const b = segBtn(id, l); b.dataset.m = id; return b; }));
  const send = h("button", { class: "btn primary", onclick: async () => {
    send.disabled = true;
    const r = S.mode === "embed"
      ? await act(() => bot("/embed", { channel_id: chan.value, text: text.value, title: etitle.value, description: edesc.value, url: eurl.value, color: ecolor.value }), "انرسل")
      : await act(() => bot("/send", { channel_id: chan.value, content: text.value }), "انرسلت");
    send.disabled = false;
    if (r) { text.value = ""; etitle.value = ""; edesc.value = ""; upd(); }
  } }, "إرسال");
  box.append(h("section", { class: "section" }, seg, h("div", { class: "field" }, h("label", null, "القناة"), chan),
    h("div", { class: "field" }, h("label", null, S.mode === "embed" ? "نص قبل الـ embed (اختياري)" : "الرسالة"), text), ebox,
    h("div", { class: "field" }, h("label", null, "المعاينة"), preview), send));
  if (!S.channels.length) box.prepend(h("div", { class: "empty" }, "البوت مو موجود بأي سيرفر"));
  upd();
}

// ---------- boot
api("/api/state?since=0").then(startApp).catch(() => showLogin());

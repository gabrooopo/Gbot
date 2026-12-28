"use strict";
// Users website. All text from Discord (names, messages) is added with textContent only, never innerHTML.
const SVGNS = "http://www.w3.org/2000/svg";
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
function svg(paths) {
  const el = document.createElementNS(SVGNS, "svg");
  el.setAttribute("viewBox", "0 0 24 24"); el.setAttribute("aria-hidden", "true");
  for (const d of [].concat(paths)) { const p = document.createElementNS(SVGNS, "path"); p.setAttribute("d", d); el.append(p); }
  return el;
}
function logo() {
  const el = document.createElementNS(SVGNS, "svg");
  el.setAttribute("viewBox", "0 0 32 32"); el.setAttribute("aria-hidden", "true");
  const add = (tag, attrs) => { const n = document.createElementNS(SVGNS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); el.append(n); };
  add("circle", { cx: 16, cy: 16, r: 14, fill: "none", stroke: "#22e07a", "stroke-opacity": ".35", "stroke-width": "1.5" });
  add("circle", { cx: 16, cy: 16, r: 8, fill: "none", stroke: "#22e07a", "stroke-opacity": ".6", "stroke-width": "1.5" });
  add("circle", { cx: 16, cy: 16, r: 2.6, fill: "#8dffc0" });
  add("path", { class: "arc", d: "M16 16 L16 2 A14 14 0 0 1 28.1 9z", fill: "#22e07a", "fill-opacity": ".35" });
  return el;
}
const $app = document.getElementById("app");
const fmt = n => Number(n).toLocaleString("en-US");
const kb = n => n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(1) + " KB" : (n / 1048576).toFixed(1) + " MB";
function toast(msg, bad) {
  const t = h("div", { class: "toast" + (bad ? " bad" : "") }, msg);
  document.getElementById("toasts").append(t);
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 250); }, bad ? 6000 : 3500);
}
async function request(path, body, raw) {
  let r;
  try { r = await fetch(path, body === undefined ? {} : { method: "POST", headers: raw ? {} : { "Content-Type": "application/json" }, body: raw ? body : JSON.stringify(body) }); }
  catch { throw new Error("ما قدرت أوصل للموقع"); }
  let data = {}; try { data = await r.json(); } catch {}
  if (r.status === 401 && path !== "/api/login") { showLogin(); throw new Error("انتهت الجلسة، سجّل دخول من جديد"); }
  if (!r.ok) throw Object.assign(new Error(data.error || "صار خطأ"), { status: r.status });
  return data;
}
const op = (name, body) => request("/api/u/" + name, body || {});
async function act(fn, okMsg) {
  try { const r = await fn(); if (okMsg) toast(okMsg); return r; } catch (e) { toast(e.message, true); return null; }
}
const pref = {
  get(k, d) { try { const v = localStorage.getItem("site." + k); return v == null ? d : v; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("site." + k, v); } catch {} },
};

// ---------- state
const S = { tab: "home", me: null, meAt: 0, voice: null, members: null, rankLoaded: false, timer: null, tick: null, refs: {} };
const rank = () => (S.me && S.me.rank) || "user";
const isAdmin = () => rank() !== "user";
const isOwner = () => rank() === "owner";

// ---------- login
function showLogin(msg) {
  clearInterval(S.timer); clearInterval(S.tick); S.me = null;
  const user = h("input", { dir: "ltr", autocomplete: "username", placeholder: "اليوزر نيم (اسمك بديسكورد)", autocapitalize: "none", spellcheck: "false" });
  const pw = h("input", { type: "password", dir: "ltr", autocomplete: "current-password", placeholder: "الباسوورد" });
  const err = h("p", { class: "muted", style: "color:var(--bad);min-height:1.5em" }, msg || "");
  const go = async () => {
    err.textContent = "";
    try { await request("/api/login", { username: user.value, password: pw.value }); start(); }
    catch (e) { err.textContent = e.message; }
  };
  pw.addEventListener("keydown", e => e.key === "Enter" && go());
  user.addEventListener("keydown", e => e.key === "Enter" && pw.focus());
  $app.replaceChildren(h("div", { class: "loginstage", "aria-hidden": "true" }, h("i"), h("i"), h("i"), h("i")),
    h("div", { class: "login" }, h("div", { class: "section" },
      h("div", { class: "brand" }, logo(), "موقع الأعضاء"),
      h("p", { class: "muted" }, "اليوزر نيم هو اسمك بديسكورد (username). الباسوورد تسويه بكتابة الأمر ", h("code", { dir: "ltr" }, "/set password"), " بأي شات أو برسائل البوت الخاصة، والرد يظهر لك بس."),
      h("div", { class: "field" }, user), h("div", { class: "field" }, pw), err,
      h("button", { class: "btn primary", style: "width:100%", onclick: go }, "دخول"))));
  user.focus();
}

// ---------- shell
const TABS = [["home", "الرئيسية", ["M3 11l9-8 9 8", "M5 10v10h14V10"]], ["money", "الفلوس", ["M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0", "M14.5 9.2c-.5-.8-1.4-1.2-2.5-1.2-1.4 0-2.5.8-2.5 2s1.1 1.7 2.5 2 2.5.8 2.5 2-1.1 2-2.5 2c-1.1 0-2-.4-2.5-1.2M12 6.5V8M12 16v1.5"]],
  ["voice", "الصوت", ["M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z", "M5 11a7 7 0 0 0 14 0M12 18v3"]], ["admin", "الإدارة", "M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"]];
let $main, rail$ = {};
function start() {
  const rail = h("nav", { class: "rail", role: "tablist" },
    h("div", { class: "brand" }, logo(), "موقع الأعضاء"),
    rail$.chip = h("div", { class: "me-chip hidden" }, rail$.name = h("b"), rail$.bal = h("span")),
    h("div", { class: "railstat" }, rail$.dot = h("span", { class: "dot" }), rail$.text = h("span", null, "...")),
    TABS.map(([id, label, icon]) => h("button", { class: "tab" + (id === "admin" ? " hidden" : ""), role: "tab", "data-tab": id, "aria-selected": id === S.tab, onclick: () => setTab(id) }, svg(icon), h("span", null, label))),
    h("div", { class: "spacer" }),
    h("button", { class: "btn small logout", onclick: async () => { await act(() => request("/api/logout", {})); showLogin(); } }, "خروج"));
  $main = h("main");
  $app.replaceChildren(h("div", { class: "shell" }, rail, $main));
  S.meAt = 0;
  refreshMe().then(() => render());
  clearInterval(S.timer); S.timer = setInterval(() => refreshMe(), 6000);
  clearInterval(S.tick); S.tick = setInterval(tick, 1000);
}
function setTab(id) {
  S.tab = id;
  document.querySelectorAll(".rail .tab").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === id));
  render();
}
async function refreshMe() {
  try {
    const me = await op("me");
    S.me = me; S.meAt = Date.now();
    rail$.dot.className = "dot on"; rail$.text.textContent = "البوت شغال";
    rail$.chip.classList.remove("hidden"); rail$.name.textContent = me.name || me.username || ""; rail$.bal.textContent = fmt(me.balance) + " " + me.currency;
    document.querySelector('.rail .tab[data-tab="admin"]').classList.toggle("hidden", !isAdmin());
    if (S.tab === "home" && S.refs.home) fillHome();
    return true;
  } catch (e) {
    if (e.status === 503) { rail$.dot.className = "dot"; rail$.text.textContent = "البوت واقف"; }
    return false;
  }
}
function render() {
  if (!$main) return;
  clearInterval(S.voiceTimer);
  S.refs = {};
  $main.replaceChildren();
  $main.classList.remove("enter"); void $main.offsetWidth; $main.classList.add("enter");
  if (!S.me) return $main.append(h("div", { class: "empty" }, "البوت مو شغال الحين، أو ما لقيتك بسيرفر فيه البوت. جرّب بعد شوي.", h("div", { style: "margin-top:12px" }, h("button", { class: "btn primary", onclick: async () => { await refreshMe(); render(); } }, "حاول من جديد"))));
  ({ home: renderHome, money: renderMoney, voice: renderVoice, admin: renderAdmin })[S.tab]();
}
const left = key => S.me ? Math.max(0, S.me[key].left - (Date.now() - S.meAt) / 1000) : 0;
function dur(sec) {
  sec = Math.ceil(sec); const hh = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60;
  return hh ? `${hh}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}
function tick() {
  const r = S.refs;
  if (r.daily) { const l = left("daily"); r.daily.disabled = l > 0; r.daily.firstChild.textContent = l > 0 ? "الراتب اليومي بعد " : "استلم الراتب اليومي"; r.dailyT.textContent = l > 0 ? dur(l) : ""; }
  if (r.work) { const l = left("work"); r.work.disabled = l > 0; r.work.firstChild.textContent = l > 0 ? "العمل بعد " : "اشتغل"; r.workT.textContent = l > 0 ? dur(l) : ""; }
}
const levelBar = (lvl, max) => h("div", { class: "lvl", "aria-label": `لفل ${lvl} من ${max}` }, Array.from({ length: max }, (_, i) => h("i", { class: i < lvl ? "on" : "" })));
const rankTag = () => h("span", { class: "who-tag" + (isOwner() ? " owner" : "") }, isOwner() ? "اونر" : isAdmin() ? "أدمن" : "عضو");
async function doAct(btn, fn, onDone) {
  btn.disabled = true;
  const r = await act(fn);
  if (r && r.text) toast(r.text, r.ok === false);
  await refreshMe();
  btn.disabled = false;
  if (r && onDone) onDone(r);
  return r;
}

// ====================================================================== home
function renderHome() {
  const r = S.refs.home = { bal: h("div", { class: "bal num" }), facts: h("div", { class: "facts" }) };
  r.facts.style.marginTop = "10px";
  S.refs.daily = h("button", { class: "btn primary big" }, h("span"), S.refs.dailyT = h("span", { class: "cool num" }));
  S.refs.work = h("button", { class: "btn big" }, h("span"), S.refs.workT = h("span", { class: "cool num" }));
  S.refs.daily.addEventListener("click", () => doAct(S.refs.daily, () => op("daily")));
  S.refs.work.addEventListener("click", () => doAct(S.refs.work, () => op("work")));
  r.store = h("div", { class: "cards" });
  $main.append(
    h("section", { class: "section" }, h("div", { class: "hero" }, h("div", { class: "grow" }, h("div", { class: "muted" }, "رصيدك"), r.bal, r.facts)),
      h("div", { class: "row", style: "margin-top:16px" }, S.refs.daily, S.refs.work)),
    h("section", { class: "section" }, h("h2", null, "المتجر"), h("p", { class: "muted" }, "ارفع لفل العمل لتكسب أكثر وتشتغل أسرع، ولفل الحظ لتزيد فرصتك بالعملة والقرعة."), r.store));
  fillHome(); tick();
}
function fillHome() {
  const me = S.me, r = S.refs.home; if (!r) return;
  r.bal.textContent = fmt(me.balance) + " " + me.currency;
  const fact = (k, v) => h("div", null, h("span", { class: "muted" }, k), h("b", null, v));
  r.facts.replaceChildren(fact("الرتبة", rankTag()), fact("اليوزر", me.username || "-"), fact("الراتب القادم", "≈ " + fmt(me.daily.amount)), fact("فرصة العملة", me.luck.chance + "%"));
  const buy = (kind, price) => h("button", { class: "btn primary", disabled: me.balance < price, onclick: e => doAct(e.currentTarget, () => op("buy", { kind })) }, `ارفع بـ ${fmt(price)} ${me.currency}`);
  const w = me.work, l = me.luck;
  r.store.replaceChildren(
    h("div", { class: "card" }, h("h3", null, "💼 لفل العمل"), levelBar(w.level, me.max_level),
      h("p", { class: "muted" }, `الحين: ${fmt(w.low)} - ${fmt(w.high)} كل ${Math.round(w.cooldown / 3600 * 10) / 10} ساعة`),
      w.next ? [h("p", { class: "muted" }, `الجاي (لفل ${w.next.level}): ${fmt(w.next.low)} - ${fmt(w.next.high)} كل ${Math.round(w.next.cooldown / 3600 * 10) / 10} ساعة`), buy("work", w.next.price)] : h("p", null, "وصلت للحد الأعلى 🎉")),
    h("div", { class: "card" }, h("h3", null, "🍀 لفل الحظ"), levelBar(l.level, me.max_level),
      h("p", { class: "muted" }, `الحين: فرصة العملة ${l.chance}% وقوة القرعة ×${l.weight}`),
      l.next ? [h("p", { class: "muted" }, `الجاي (لفل ${l.next.level}): ${l.next.chance}% و ×${l.next.weight}`), buy("luck", l.next.price)] : h("p", null, "وصلت للحد الأعلى 🎉")));
}

// ====================================================================== money
async function loadMembers() { if (!S.members) S.members = (await op("members")).guilds; return S.members; }
function memberSelect(opts = {}) {
  const sel = h("select", { "aria-label": "اختر شخص" }, h("option", { value: "" }, "اختر شخص"));
  const fill = guilds => {
    const seen = new Set();
    for (const g of guilds) {
      const group = h("optgroup", { label: g.name });
      for (const m of g.members) {
        const value = opts.withGuild ? `${g.id}:${m.id}` : m.id;
        if (!opts.withGuild && seen.has(m.id)) continue;
        seen.add(m.id); group.append(h("option", { value }, `${m.name} (${m.user})`));
      }
      sel.append(group);
    }
  };
  loadMembers().then(fill).catch(e => toast(e.message, true));
  return sel;
}
async function renderMoney() {
  const me = S.me;
  // coinflip
  const amount = h("input", { class: "num", inputmode: "numeric", placeholder: "المبلغ أو all" });
  let side = "heads";
  const coin = h("div", { class: "coin", "aria-hidden": "true" }, "🪙");
  const verdict = h("div", { class: "verdict hidden", role: "status" });
  const info = h("p", { class: "muted" });
  const seg = h("div", { class: "seg" }, [["heads", "صورة"], ["tails", "كتابة"]].map(([id, label]) => h("button", { "data-s": id, "aria-pressed": id === side, onclick: () => { side = id; seg.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.s === id)); } }, label)));
  const fillInfo = () => { const c = S.me.coinflip; info.textContent = `المحاولات: ${c.left}/${c.max}` + (c.bonus ? ` (+${c.bonus} إضافية)` : "") + ` · فرصة الفوز ${c.chance}%` + (c.wait ? ` · الجاية بعد ${dur(c.wait)}` : ""); };
  fillInfo();
  const flip = h("button", { class: "btn primary", onclick: async e => {
    coin.classList.remove("flip"); void coin.offsetWidth; coin.classList.add("flip");
    const r = await doAct(e.currentTarget, () => op("coinflip", { amount: amount.value, side }), () => {});
    if (!r) return;
    verdict.classList.remove("hidden"); verdict.classList.toggle("lose", !r.won); verdict.textContent = r.text; fillInfo();
  } }, "ارمِ العملة");
  // pay
  const to = memberSelect(), payAmount = h("input", { class: "num", inputmode: "numeric", placeholder: "المبلغ" });
  const pay = h("button", { class: "btn primary", onclick: async e => {
    if (!to.value) return toast("اختر شخص أول", true);
    const r = await doAct(e.currentTarget, () => op("pay", { to: to.value, amount: payAmount.value }));
    if (r && r.ok) payAmount.value = "";
  } }, "حوّل");
  const lb = h("ul", { class: "lb" }), lots = h("div", { class: "cards" });
  $main.append(
    h("section", { class: "section" }, h("h2", null, "العملة"), h("div", { class: "coinbox" }, coin, h("div", { class: "grow" }, info, seg)),
      h("div", { class: "rowgap", style: "margin-top:12px" }, h("div", { class: "field" }, h("label", null, "المبلغ"), amount), flip),
      h("div", { class: "row", style: "margin-top:10px" }, [100, 1000, 10000].map(n => h("button", { class: "btn small", onclick: () => { amount.value = n; } }, fmt(n))), h("button", { class: "btn small", onclick: () => { amount.value = "all"; } }, "الكل")),
      verdict),
    h("section", { class: "section" }, h("h2", null, "تحويل فلوس"), h("div", { class: "rowgap" }, h("div", { class: "field" }, h("label", null, "لمن"), to), h("div", { class: "field" }, h("label", null, "المبلغ"), payAmount), pay)),
    h("section", { class: "section" }, h("h2", null, "القرعات الشغالة"), lots),
    h("section", { class: "section" }, h("h2", null, "المتصدرين"), lb));
  const loadLots = async () => {
    const r = await act(() => op("lotteries")); if (!r) return;
    lots.replaceChildren(...(r.lotteries.length ? r.lotteries.map(l => h("div", { class: "card" }, h("h3", null, "🎟️ قرعة"), h("p", { class: "muted" }, `الرسوم ${fmt(l.fee)} · ${l.players} لاعب · الجائزة ${fmt(l.pot)}`), l.channel ? h("p", { class: "muted", dir: "auto" }, l.channel) : null,
      l.joined ? h("span", { class: "badge" }, "انت مشارك") : h("button", { class: "btn primary", onclick: async e => { await doAct(e.currentTarget, () => op("lottery_join", { id: l.id })); loadLots(); } }, "انضم"))) : [h("div", { class: "empty" }, "ما فيه قرعة شغالة هسة")]));
  };
  const loadLb = async () => {
    const r = await act(() => op("leaderboard")); if (!r) return;
    lb.replaceChildren(...(r.top.length ? r.top.map(p => h("li", { class: p.me ? "me" : "" }, h("span", { class: "pos num" }, p.rank), h("span", { class: "who", dir: "auto" }, p.name), h("b", { class: "num" }, fmt(p.balance)))) : [h("li", { class: "muted" }, "ما أحد للحين")]));
    if (r.my_rank && r.my_rank > 20) lb.append(h("li", { class: "me" }, h("span", { class: "pos num" }, r.my_rank), h("span", { class: "who" }, "انت"), h("b", { class: "num" }, fmt(S.me.balance))));
  };
  loadLots(); loadLb();
}

// ====================================================================== voice
const V = { g: null, filter: "" };
function gate(g) { return isAdmin() || g.same; }
async function renderVoice() {
  const top = h("div"), board = h("div");
  $main.append(top, board);
  const load = async force => {
    let d; try { d = await op("voice"); } catch (e) { if (force) top.replaceChildren(h("div", { class: "empty" }, e.message)); return; }
    const key = JSON.stringify(d); if (!force && key === V.last) return; V.last = key; V.data = d;
    const a = document.activeElement; if (!force && a && top.contains(a) && /^(INPUT|SELECT)$/.test(a.tagName)) return;
    drawVoice(top, board, d, load);
  };
  V.last = ""; await load(true);
  S.voiceTimer = setInterval(() => (S.tab === "voice" ? load(false) : clearInterval(S.voiceTimer)), 3000);
}
function drawVoice(top, board, d, reload) {
  const g = d.guilds.find(x => x.id === pref.get("vg", "")) || d.guilds[0]; if (!g) return top.replaceChildren(h("div", { class: "empty" }, "ما لقيت سيرفر"));
  const b = g.bot, can = gate(g), post = (name, body) => op(name, { guild_id: g.id, ...body });
  const run = (name, body, msg) => async e => { if (e && e.currentTarget) e.currentTarget.disabled = true; const r = await act(() => post(name, body), msg); await reload(true); return r; };
  const kids = [];
  const L = d.libs;
  if ((L && (!L.dave_ok || !L.nacl || !L.davey)) || !d.ffmpeg || !d.opus) kids.push(h("div", { class: "note warn" }, isAdmin() ? "الصوت مو جاهز عند البوت (مكتبات ناقصة). شوف لوحة التحكم > الصوت." : "الصوت مو جاهز عند البوت حالياً."));
  if (d.guilds.length > 1) kids.push(h("div", { class: "field" }, h("label", null, "السيرفر"), h("select", { onchange: e => { pref.set("vg", e.target.value); reload(true); } }, d.guilds.map(x => h("option", { value: x.id, selected: x.id === g.id }, x.name)))));
  const vol = h("input", { type: "range", min: "0", max: isAdmin() ? "200" : "120", step: "5", value: b.volume, "aria-label": "مستوى الصوت", disabled: !b.connected || !can });
  const volT = h("span", { class: "num" }, b.volume + "%");
  vol.addEventListener("input", () => { volT.textContent = vol.value + "%"; });
  vol.addEventListener("change", () => act(() => post("voice_control", { action: "volume", value: vol.value })));
  const ctl = (label, name, body, extra = {}) => h("button", { class: "btn", disabled: !b.connected || !can || extra.off, "aria-pressed": extra.pressed, onclick: run(name, body) }, label);
  const ctl2 = (action, value) => ({ action, value });
  const status = !b.connected ? "البوت مو داخل روم صوتي." : `البوت داخل «${b.channel_name}»` + (g.same ? " (وانت معه)" : "");
  kids.push(h("section", { class: "section" },
    h("div", { class: "row", style: "justify-content:space-between" }, h("h2", null, "مشغّل البوت"),
      h("div", { class: "row" },
        !b.connected || !g.same ? h("button", { class: "btn primary small", disabled: !g.me_channel, title: g.me_channel ? "" : "ادخل روم صوتي بديسكورد أول", onclick: run("voice_join", {}, "دخل البوت") }, "ادخل البوت لروميي") : null,
        b.connected ? h("button", { class: "btn danger small", disabled: !can, onclick: run("voice_leave", {}, "طلع البوت") }, "أخرج البوت") : null)),
    h("p", { class: b.connected ? "" : "muted" }, status + (!g.me_channel ? " · انت مو داخل روم صوتي بديسكورد." : "")),
    b.connected ? h("div", { class: "deck" }, h("div", { class: "eq" + (b.playing ? " on" : b.paused ? " hold" : ""), "aria-hidden": "true" }, [0, 1, 2, 3, 4].map(() => h("span"))),
      h("p", { class: "nowplaying", dir: "auto" }, b.current ? `${b.paused ? "متوقف مؤقتاً: " : "يشتغل: "}${b.current}` : "ما يشغّل شي")) : null,
    b.error ? h("div", { class: "note warn" }, b.error) : null,
    b.connected && !can ? h("p", { class: "muted" }, "للتحكم بالبوت لازم تكون داخل نفس الروم الصوتي اللي فيه.") : null,
    h("div", { class: "row" },
      b.paused ? ctl("كمّل", "voice_control", ctl2("resume")) : ctl("وقف مؤقت", "voice_control", ctl2("pause"), { off: !b.playing }),
      ctl("أوقف", "voice_control", ctl2("stop"), { off: !b.playing && !b.paused && !b.queue.length }),
      ctl("التالي", "voice_control", ctl2("skip"), { off: !b.playing && !b.paused }),
      ctl("تكرار", "voice_control", ctl2("loop", !b.loop), { pressed: b.loop })),
    h("div", { class: "row", style: "margin-top:12px" }, h("label", { style: "margin:0" }, "الصوت"), h("div", { class: "grow" }, vol), volT),
    b.queue.length ? h("div", { style: "margin-top:14px" }, h("div", { class: "row", style: "justify-content:space-between" }, h("b", null, `الطابور (${b.queue.length})`),
      h("button", { class: "btn small", disabled: !can, onclick: run("voice_control", ctl2("clear_queue")) }, "امسح الطابور")),
      h("ol", { class: "queue" }, b.queue.map(n => h("li", null, h("span", { dir: "auto" }, n))))) : null));
  // people in voice rooms
  const adminBtn = (label, user, action, extra = {}) => h("button", { class: "btn small", onclick: run("admin_voice_member", { user_id: user, action, ...extra }, "تم") }, label);
  kids.push(h("section", { class: "section" }, h("h2", null, "الرومات الصوتية"),
    g.channels.length ? g.channels.map(c => h("div", { class: "vchan" + (b.channel_id === c.id ? " here" : "") },
      h("div", { class: "row", style: "justify-content:space-between" }, h("div", null, h("b", { dir: "auto" }, c.name), h("span", { class: "muted num" }, `  ${c.members.length}${c.limit ? "/" + c.limit : ""}`)),
        b.channel_id === c.id ? h("span", { class: "badge" }, "البوت هنا") : null),
      c.members.length ? c.members.map(m => h("div", { class: "vmember" }, h("div", { class: "grow" }, h("b", { dir: "auto" }, m.name),
        h("span", { class: "muted" }, "  " + [m.bot && "بوت", m.mute && "مكتوم", m.deaf && "مصموم", m.self_mute && "كاتم نفسه", m.self_deaf && "سامعته مقفلة"].filter(Boolean).join(" · "))),
        isAdmin() && !m.bot ? h("div", { class: "row vacts" }, adminBtn(m.mute ? "فك الكتم" : "اكتمه", m.id, m.mute ? "unmute" : "mute"), adminBtn(m.deaf ? "فك التصميم" : "صمّمه", m.id, m.deaf ? "undeafen" : "deafen"), adminBtn("اطرده", m.id, "disconnect"),
          (() => { const s = h("select", { "aria-label": "انقله لروم", onchange: e => e.target.value && adminBtn("", m.id, "move", { channel_id: e.target.value }).click() }, h("option", { value: "" }, "انقله إلى..."), g.channels.filter(o => o.id !== c.id).map(o => h("option", { value: o.id }, o.name))); return s; })()) : null))
        : h("p", { class: "muted", style: "margin:6px 0" }, "ما أحد بالروم"))) : h("div", { class: "empty" }, "ما فيه رومات صوتية")));
  top.replaceChildren(...kids);
  drawBoard(board, d, g, post, reload);
}
function drawBoard(board, d, g, post, reload) {
  const can = gate(g) || !g.bot.connected;
  const filter = h("input", { type: "search", placeholder: "ابحث بالأصوات", class: "grow", value: V.filter });
  const list = h("div", { class: "sounds" });
  filter.addEventListener("input", () => { V.filter = filter.value; fill(); });
  const play = (name, mode) => async () => { const r = await act(() => post("voice_play", { sound: name, mode })); if (r) toast(r.result === "queued" ? `«${name}» انضاف للطابور` : `يشتغل «${name}»`); reload(true); };
  const fill = () => {
    const q = V.filter.trim().toLowerCase(), names = d.sounds.filter(n => !q || n.toLowerCase().includes(q));
    list.replaceChildren(...(names.length ? names.map(n => {
      const prev = h("div", { class: "hidden" });
      return h("div", { class: "pad" + (g.bot.playing && (g.bot.current || "").toLowerCase() === n.toLowerCase() ? " now" : ""), "data-name": n },
        h("button", { class: "go", disabled: !can, onclick: play(n, "now") }, h("b", { dir: "auto" }, n)),
        h("div", { class: "tools" },
          h("button", { class: "btn small", disabled: !can, onclick: play(n, "queue") }, "للطابور"),
          h("button", { class: "btn small", onclick: () => { if (prev.firstChild) { prev.replaceChildren(); prev.classList.add("hidden"); } else { prev.replaceChildren(h("audio", { controls: true, autoplay: true, src: "/api/sounds/file?name=" + encodeURIComponent(n) })); prev.classList.remove("hidden"); } } }, "اسمعه هنا"),
          isAdmin() ? h("button", { class: "btn small", onclick: async () => { const to = prompt("الاسم الجديد:", n); if (to && to !== n && await act(() => request("/api/sounds/rename", { name: n, to }), "انغيّر الاسم")) reload(true); } }, "غيّر الاسم") : null,
          isAdmin() ? h("button", { class: "btn small danger", onclick: async () => { if (confirm(`حذف الصوت «${n}»؟`) && await act(() => request("/api/sounds/delete", { name: n }), "انحذف")) reload(true); } }, "احذف") : null), prev);
    }) : [h("div", { class: "empty" }, d.sounds.length ? "ما لقيت" : "ما فيه أصوات للحين")]));
  };
  const kids = [h("section", { class: "section" }, h("h2", null, "ساوند بورد"),
    h("p", { class: "muted" }, "اضغط على الصوت ويشتغل بالروم الصوتي. إذا البوت مو داخل، يدخل رومك بديسكورد."), h("div", { class: "field" }, filter), list)];
  if (isAdmin()) kids.splice(0, 0, uploadBox(reload));
  board.replaceChildren(...kids); fill();
}
function uploadBox(reload) {
  const file = h("input", { type: "file", accept: ".mp3,audio/mpeg", class: "hidden", id: "mp3file" });
  const name = h("input", { placeholder: "اسم الصوت (مثلاً: بوم)", maxlength: "60" });
  const zone = h("label", { class: "drop", for: "mp3file", tabindex: "0" }, "اضغط لاختيار ملف mp3 أو اسحبه هنا");
  const bar = h("progress", { max: "1", value: "0", class: "hidden" });
  const btn = h("button", { class: "btn primary", disabled: true }, "ارفع واحفظ");
  const pick = f => { if (!f) return; if (!/\.mp3$/i.test(f.name)) return toast("لازم ملف mp3", true); file._f = f; zone.textContent = `${f.name} (${kb(f.size)})`; btn.disabled = false; if (!name.value.trim()) name.value = f.name.replace(/\.mp3$/i, ""); };
  file.addEventListener("change", () => pick(file.files[0]));
  ["dragenter", "dragover"].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.add("over"); }));
  ["dragleave", "drop"].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.remove("over"); }));
  zone.addEventListener("drop", e => pick(e.dataTransfer.files[0]));
  const upload = (f, nm, over) => new Promise((resolve, reject) => {
    const x = new XMLHttpRequest(); x.open("POST", "/api/sounds/upload?name=" + encodeURIComponent(nm) + (over ? "&overwrite=1" : ""));
    x.upload.onprogress = e => e.lengthComputable && (bar.value = e.loaded / e.total);
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch {} x.status < 300 ? resolve(d) : reject(Object.assign(new Error(d.error || "فشل الرفع"), { status: x.status })); };
    x.onerror = () => reject(new Error("انقطع الاتصال")); x.send(f);
  });
  btn.addEventListener("click", async () => {
    const f = file._f, nm = name.value.trim(); if (!f || !nm) return toast("اختر الملف واكتب الاسم", true);
    btn.disabled = true; bar.classList.remove("hidden");
    try { try { await upload(f, nm, false); } catch (e) { if (e.status !== 409 || !confirm(`${e.message}\nتبدّله بالملف الجديد؟`)) throw e; await upload(f, nm, true); } toast("انحفظ الصوت"); reload(true); }
    catch (e) { toast(e.message, true); btn.disabled = false; } bar.classList.add("hidden");
  });
  return h("section", { class: "section" }, h("h2", null, "رفع صوت جديد"), zone, file, h("div", { class: "rowgap", style: "margin-top:12px" }, h("div", { class: "field" }, name), btn), bar);
}

// ====================================================================== admin tools (rank decides what shows)
async function renderAdmin() {
  if (!isAdmin()) return $main.append(h("div", { class: "empty" }, "هذي الصفحة للأدمنز بس"));
  const ch = await act(() => op("admin_channels"));
  if (!ch) return;
  const chanSel = () => h("select", { "aria-label": "الروم" }, ch.guilds.map(g => h("optgroup", { label: g.name }, g.channels.map(c => h("option", { value: c.id }, "# " + c.name)))));
  const field = (label, el) => h("div", { class: "field" }, h("label", null, label), el);
  const sec = (title, ...kids) => h("section", { class: "section" }, h("h2", null, title), ...kids);
  // message / embed
  const c1 = chanSel(), text = h("textarea", { maxlength: "2000", placeholder: "الرسالة" }), et = h("input", { maxlength: "256", placeholder: "عنوان الـ embed (اختياري)" }), ed = h("textarea", { maxlength: "4096", placeholder: "وصف الـ embed (اختياري)" }), ec = h("input", { type: "color", value: "#22e07a", style: "width:70px;padding:3px" });
  const send = h("button", { class: "btn primary", onclick: async e => {
    const embed = et.value.trim() || ed.value.trim();
    const r = await doAct(e.currentTarget, () => embed ? op("admin_embed", { channel_id: c1.value, text: text.value, title: et.value, description: ed.value, color: ec.value }) : op("admin_send", { channel_id: c1.value, content: text.value }));
    if (r) { toast("انرسل"); text.value = et.value = ed.value = ""; }
  } }, "أرسل");
  $main.append(sec("إرسال رسالة", field("الروم", c1), field("الرسالة", text), h("details", null, h("summary", null, "Embed (اختياري)"), h("div", { style: "margin-top:10px" }, field("العنوان", et), field("الوصف", ed), field("اللون", ec))), h("div", { style: "margin-top:10px" }, send)));
  // clear
  const c2 = chanSel(), n2 = h("input", { class: "num", type: "number", min: "1", max: "100", value: "10" });
  $main.append(sec("مسح رسائل", h("div", { class: "rowgap" }, field("الروم", c2), field("العدد (1-100)", n2), h("button", { class: "btn danger", onclick: async e => {
    if (!confirm(`مسح ${n2.value} رسالة؟`)) return; const r = await doAct(e.currentTarget, () => op("admin_clear", { channel_id: c2.value, amount: n2.value })); if (r) toast(`انمسح ${r.deleted}`); } }, "امسح"))));
  // money
  const who = memberSelect(), amt = h("input", { class: "num", inputmode: "numeric", placeholder: "المبلغ" });
  const money = mode => e => who.value ? doAct(e.currentTarget, () => op("admin_money", { target: who.value, mode, amount: amt.value }), r => toast("الرصيد الجديد: " + fmt(r.balance))) : toast("اختر شخص", true);
  const moneyKids = [h("div", { class: "rowgap" }, field("الشخص", who), field("المبلغ", amt)), h("div", { class: "row", style: "margin-top:10px" }, h("button", { class: "btn primary", onclick: money("add") }, "أعطِ"), h("button", { class: "btn", onclick: money("remove") }, "اسحب"), isOwner() ? h("button", { class: "btn", onclick: money("set") }, "حدد الرصيد") : null)];
  if (isOwner()) {
    const flips = h("input", { class: "num", type: "number", min: "0", placeholder: "محاولات" }), wl = h("input", { class: "num", type: "number", min: "0", max: "10", placeholder: "لفل العمل" }), ll = h("input", { class: "num", type: "number", min: "0", max: "10", placeholder: "لفل الحظ" });
    const need = fn => e => who.value ? fn(e) : toast("اختر شخص", true);
    moneyKids.push(h("details", { style: "margin-top:12px" }, h("summary", null, "أدوات الاونر"),
      h("div", { class: "rowgap", style: "margin-top:10px" }, field("محاولات عملة إضافية", flips), h("button", { class: "btn", onclick: need(e => doAct(e.currentTarget, () => op("owner_flips", { target: who.value, mode: "add", amount: flips.value }), () => toast("تم"))) }, "أضف")),
      h("div", { class: "rowgap", style: "margin-top:10px" }, field("لفل العمل", wl), field("لفل الحظ", ll), h("button", { class: "btn", onclick: need(e => doAct(e.currentTarget, () => op("owner_levels", { target: who.value, work_level: wl.value, luck_level: ll.value }), () => toast("تم"))) }, "حفظ اللفلات")),
      h("div", { style: "margin-top:10px" }, h("button", { class: "btn danger", onclick: need(e => confirm("تصفير هذا اللاعب بالكامل؟") && doAct(e.currentTarget, () => op("owner_reset", { target: who.value }), () => toast("انصفّر"))) }, "صفّر اللاعب"))));
    const luck = h("input", { class: "num", type: "number", min: "0", max: "100", step: "any", placeholder: "%" });
    moneyKids.push(h("div", { class: "rowgap", style: "margin-top:14px" }, field("فرصة العملة العامة (%)", luck), h("button", { class: "btn", onclick: e => doAct(e.currentTarget, () => op("owner_luck", { percent: luck.value }), () => toast("انحفظت")) }, "احفظ")));
  }
  $main.append(sec("الفلوس", ...moneyKids));
  // lotteries
  const c3 = chanSel(), fee = h("input", { class: "num", inputmode: "numeric", placeholder: "رسوم الدخول" }), running = h("div");
  const loadRun = async () => {
    const r = await act(() => op("lotteries")); if (!r) return;
    running.replaceChildren(...r.lotteries.map(l => h("div", { class: "card", style: "margin-top:10px" }, h("p", null, `🎟️ رسوم ${fmt(l.fee)} · ${l.players} لاعب · الجائزة ${fmt(l.pot)}`), l.channel ? h("p", { class: "muted", dir: "auto" }, l.channel) : null,
      isOwner() ? h("div", { class: "row" }, h("button", { class: "btn primary small", onclick: async () => { const x = await act(() => op("owner_lottery_end", { id: l.id, action: "draw" })); if (x) toast(`الفايز: ${x.winner.name || x.winner.id} (${fmt(x.pot)})`); loadRun(); } }, "اسحب الفايز"),
        h("button", { class: "btn small danger", onclick: async () => { if (await act(() => op("owner_lottery_end", { id: l.id, action: "cancel" }), "انلغت")) loadRun(); } }, "ألغِ وارجع الفلوس")) : null)));
  };
  $main.append(sec("القرعة", h("div", { class: "rowgap" }, field("الروم", c3), field("الرسوم", fee), h("button", { class: "btn primary", onclick: async e => { if (await doAct(e.currentTarget, () => op("admin_lottery_new", { channel_id: c3.value, fee: fee.value }), () => toast("انبدت القرعة"))) loadRun(); } }, "ابدأ قرعة")), running));
  loadRun();
  if (isOwner()) renderOwner(sec, field);
}
async function renderOwner(sec, field) {
  const box = h("div"); $main.append(sec("الأدمنز والبان", box));
  const draw = async () => {
    const adm = await act(() => op("owner_admins")); if (!adm) return;
    const pick = memberSelect(), tier = h("select", null, [["low", "أدمن عادي"], ["mid", "أدمن متوسط"], ["high", "أدمن عالي"]].map(([v, l]) => h("option", { value: v }, l)));
    const guildPick = memberSelect({ withGuild: true }), reason = h("input", { maxlength: "200", placeholder: "السبب (اختياري)" });
    box.replaceChildren(
      h("div", { class: "rowgap" }, field("الشخص", pick), field("الرتبة", tier), h("button", { class: "btn primary", onclick: async () => { if (!pick.value) return toast("اختر شخص", true); if (await act(() => op("owner_admins_add", { target: pick.value, tier: tier.value }), "انضاف")) draw(); } }, "أضف أدمن")),
      ...[["owner", "اونرز"], ["high", "أدمن عالي"], ["mid", "أدمن متوسط"], ["low", "أدمن عادي"]].map(([id, label]) => h("div", null, h("h3", { class: "sub" }, `${label} (${(adm[id] || []).length})`),
        h("div", { class: "chips" }, (adm[id] || []).map(p => h("span", { class: "chip" }, p.name || ("ID " + p.id), id === "owner" ? null : h("button", { title: "إزالة", "aria-label": "إزالة", onclick: async () => { if (confirm(`إزالة ${p.name || p.id}؟`) && await act(() => op("owner_admins_remove", { target: p.id, tier: id }), "انشال")) draw(); } }, "×")))))),
      h("h3", { class: "sub" }, "باند (حظر من السيرفر)"),
      h("div", { class: "rowgap" }, field("الشخص", guildPick), field("السبب", reason), h("button", { class: "btn danger", onclick: async () => {
        if (!guildPick.value) return toast("اختر شخص", true); const [gid, uid] = guildPick.value.split(":");
        if (confirm("تأكيد الباند؟")) await act(() => op("owner_ban", { guild_id: gid, target: uid, reason: reason.value }), "انبند"); } }, "بند")));
  };
  draw();
}

// ---------- boot
op("me").then(start).catch(() => showLogin());

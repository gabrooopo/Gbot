"use strict";
// Voice tab: the bot in voice (player), voice channels and their people, and the soundboard (mp3 files).
// Uses helpers from app.js / pages.js (h, bot, api, act, toast, S, pref, kb). Text only, never innerHTML.

const V = { data: null, last: "", timer: null, top: null, board: null, joinSel: null, sounds: null, filter: "", preview: null, playing: false };
const vguild = () => V.data && (V.data.guilds.find(g => g.id === pref.get("vguild", "")) || V.data.guilds[0]);
const botId = () => S.state && S.state.bot && S.state.bot.id;

RENDERERS.voice = function renderVoice() {
  clearInterval(V.timer);
  V.top = h("div"); V.board = h("div"); V.last = ""; V.joinSel = null; V.preview = null;
  $main.append(V.top, V.board);
  drawBoard();
  loadSounds();
  refreshVoice(true);
  V.timer = setInterval(() => (S.tab === "voice" ? refreshVoice(false) : clearInterval(V.timer)), 3000);
};

// something is being typed or a settings box is open: don't redraw under the person's hands
const busy = () => {
  const a = document.activeElement;
  return !!(V.top && (V.top.querySelector("details[open]") || (a && V.top.contains(a) && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName))));
};
async function refreshVoice(force) {
  if (!V.top) return;
  if (!online()) { V.data = null; V.last = ""; V.top.replaceChildren(offline("إدارة الرومات الصوتية")); updateJoinSelect(); return; }
  let d;
  try { d = await bot("/voice"); } catch (e) { if (force) V.top.replaceChildren(h("div", { class: "empty" }, e.message)); return; }
  const key = JSON.stringify(d);
  if (!force && (key === V.last || busy())) return;
  V.last = key; V.data = d;
  drawTop();
  updateJoinSelect();
  markPlaying();
}
const after = (fn, msg) => async () => { const r = await act(fn, msg); await refreshVoice(true); return r; };

// ====================================================================== bot player + channels
function drawTop() {
  const d = V.data, g = vguild();
  if (!g) return V.top.replaceChildren(h("div", { class: "empty" }, "البوت مو بأي سيرفر"));
  const b = g.bot, post = (path, body) => bot(path, { guild_id: g.id, ...body });
  const kids = [];
  const L = d.libs;
  if (L && (!L.dave_ok || !L.nacl || !L.davey)) {
    const why = !L.dave_ok ? `نسخة discord.py عندك (${L.discord_version}) قديمة، وديسكورد يرفض الاتصال الصوتي منها (خطأ 4017).`
      : `مكتبة ${[!L.nacl && "PyNaCl", !L.davey && "davey"].filter(Boolean).join(" و ")} ناقصة، بدونها البوت ما يقدر يدخل الروم.`;
    kids.push(h("div", { class: "note bad" }, h("span", null, why + " الحل: "),
      h("code", { dir: "ltr" }, 'pip install -U "discord.py[voice]"'), h("span", { class: "muted" }, "ثم أعد تشغيل البوت.")));
  }
  if (!d.ffmpeg || !d.opus) {
    kids.push(h("div", { class: "note warn" }, h("span", null,
      `ناقص على جهاز البوت: ${[!d.ffmpeg && "ffmpeg", !d.opus && "opus"].filter(Boolean).join(" و ")}. بدونهم البوت يدخل الروم بس ما يشغّل mp3. تيرموكس: `),
      h("code", { dir: "ltr" }, "pkg install ffmpeg libopus")));
  }
  if (d.guilds.length > 1) {
    kids.push(h("div", { class: "field" }, h("label", null, "السيرفر"),
      h("select", { onchange: e => { pref.set("vguild", e.target.value); refreshVoice(true); } },
        d.guilds.map(x => h("option", { value: x.id, selected: x.id === g.id }, x.name)))));
  }

  // ---- player
  const vol = h("input", { type: "range", min: "0", max: "200", step: "5", value: b.volume, "aria-label": "مستوى صوت البوت" });
  const volLabel = h("span", { class: "num" }, b.volume + "%");
  vol.addEventListener("input", () => { volLabel.textContent = vol.value + "%"; });
  vol.addEventListener("change", () => act(() => post("/voice/control", { action: "volume", value: vol.value })));
  const ctl = (label, fn, extra = {}) => h("button", { class: "btn", disabled: !b.connected || extra.off, ...(extra.pressed === undefined ? {} : { "aria-pressed": extra.pressed }), onclick: fn }, label);
  const ctrl = (action, value) => after(() => post("/voice/control", { action, value }));
  kids.push(h("section", { class: "section" },
    h("div", { class: "row", style: "justify-content:space-between" }, h("h2", null, "مشغّل البوت"),
      b.connected ? h("button", { class: "btn danger small", onclick: after(() => post("/voice/leave", {}), "طلع البوت") }, "أخرج البوت") : null),
    h("p", { class: b.connected ? "" : "muted" }, b.connected ? `البوت داخل «${b.channel_name}»` : "البوت مو داخل روم صوتي. اضغط «ادخل البوت هنا» على أي روم تحت."),
    b.connected ? h("div", { class: "deck" },
      h("div", { class: "eq" + (b.playing ? " on" : b.paused ? " hold" : ""), "aria-hidden": "true" }, [0, 1, 2, 3, 4].map(() => h("span"))),
      h("p", { class: "nowplaying", dir: "auto" }, b.current ? `${b.paused ? "متوقف مؤقتاً: " : "يشتغل: "}${b.current}` : "ما يشغّل شي")) : null,
    b.error ? h("div", { class: "note warn" }, b.error) : null,
    h("div", { class: "row" },
      b.paused ? ctl("كمّل", ctrl("resume")) : ctl("وقف مؤقت", ctrl("pause"), { off: !b.playing }),
      ctl("أوقف", ctrl("stop"), { off: !b.playing && !b.paused && !b.queue.length }),
      ctl("التالي", ctrl("skip"), { off: !b.playing && !b.paused }),
      ctl("تكرار", ctrl("loop", !b.loop), { pressed: b.loop }),
      ctl("كتم البوت", after(() => post("/voice/self", { mute: !b.self_mute })), { pressed: b.self_mute }),
      ctl("صمّم البوت", after(() => post("/voice/self", { deaf: !b.self_deaf })), { pressed: b.self_deaf })),
    h("div", { class: "row", style: "margin-top:12px" }, h("label", { style: "margin:0" }, "الصوت"), h("div", { class: "grow" }, vol), volLabel),
    b.queue.length ? h("div", { style: "margin-top:14px" },
      h("div", { class: "row", style: "justify-content:space-between" }, h("b", null, `الطابور (${b.queue.length})`),
        h("button", { class: "btn small", onclick: ctrl("clear_queue") }, "امسح الطابور")),
      h("ol", { class: "queue" }, b.queue.map((n, i) => h("li", null, h("span", { class: "grow", dir: "auto" }, n),
        h("button", { class: "btn small", "aria-label": "شيله من الطابور", onclick: after(() => post("/voice/control", { action: "unqueue", index: i })) }, "شيله"))))) : null));

  // ---- channels
  const others = c => g.channels.filter(x => x.id !== c.id);
  const chanCards = g.channels.map(c => {
    const here = b.channel_id === c.id;
    const rename = h("input", { value: c.name, maxlength: "100", "aria-label": "اسم الروم" });
    const limit = h("input", { class: "num", type: "number", min: "0", max: "99", value: c.limit, "aria-label": "حد الأشخاص" });
    const rate = h("input", { class: "num", type: "number", min: "8", max: g.bitrate_max, value: c.bitrate, "aria-label": "البت ريت" });
    const chanAct = (action, extra, msg) => after(() => post("/voice/channel", { action, channel_id: c.id, ...extra }), msg);
    const memberRow = m => {
      const self = m.id === botId();
      const p = g.perms;
      const mb = (label, on, action, perm, why) => h("button", { class: "btn small", disabled: self || !perm, title: perm ? "" : `البوت ما عنده صلاحية ${why}`,
        onclick: after(() => post("/voice/member", { user_id: m.id, action }), "تم") }, label);
      const tags = [m.bot && "بوت", self && "هذا البوت", m.mute && "مكتوم من السيرفر", m.deaf && "مصموم من السيرفر",
        m.self_mute && "كاتم نفسه", m.self_deaf && "سامعته مقفلة", m.stream && "بث", m.video && "كاميرا"].filter(Boolean);
      const move = h("select", { disabled: self || !p.move || !others(c).length, "aria-label": "انقله لروم", onchange: e => {
        if (e.target.value) after(() => post("/voice/member", { user_id: m.id, action: "move", channel_id: e.target.value }), "انتقل")();
      } }, h("option", { value: "" }, "انقله إلى..."), others(c).map(o => h("option", { value: o.id }, o.name)));
      return h("div", { class: "vmember" },
        h("div", { class: "grow" }, h("b", { dir: "auto" }, m.name), tags.length ? h("span", { class: "muted" }, "  " + tags.join(" · ")) : null),
        self ? null : h("div", { class: "row vacts" },
          mb(m.mute ? "فك الكتم" : "اكتمه", m.mute, m.mute ? "unmute" : "mute", p.mute, "Mute Members"),
          mb(m.deaf ? "فك التصميم" : "صمّمه", m.deaf, m.deaf ? "undeafen" : "deafen", p.deafen, "Deafen Members"),
          mb("اطرده من الروم", false, "disconnect", p.move, "Move Members"), move));
    };
    return h("div", { class: "vchan" + (here ? " here" : "") },
      h("div", { class: "row", style: "justify-content:space-between" },
        h("div", null, h("b", { dir: "auto" }, c.name), h("span", { class: "muted num" }, `  ${c.members.length}${c.limit ? "/" + c.limit : ""} ${c.category ? " · " + c.category : ""}`)),
        here ? h("span", { class: "badge" }, "البوت هنا")
          : h("button", { class: "btn small primary", onclick: after(() => post("/voice/join", { channel_id: c.id }), "دخل البوت") }, "ادخل البوت هنا")),
      c.members.length ? c.members.map(memberRow) : h("p", { class: "muted", style: "margin:6px 0" }, "ما أحد بالروم"),
      h("details", { style: "margin-top:8px" }, h("summary", null, "إعدادات الروم"),
        h("div", { class: "row", style: "margin-top:10px" }, h("div", { class: "grow" }, rename),
          h("button", { class: "btn small", disabled: !g.perms.manage, onclick: chanAct("rename", { name: rename.value }, "انغيّر الاسم") }, "غيّر الاسم")),
        h("div", { class: "row", style: "margin-top:8px" }, h("label", { style: "margin:0" }, "الحد (0 = بلا حد)"), limit,
          h("button", { class: "btn small", disabled: !g.perms.manage, onclick: chanAct("limit", { value: limit.value }, "تم") }, "حفظ")),
        h("div", { class: "row", style: "margin-top:8px" }, h("label", { style: "margin:0" }, "جودة الصوت (kbps)"), rate,
          h("button", { class: "btn small", disabled: !g.perms.manage, onclick: chanAct("bitrate", { value: rate.value }, "تم") }, "حفظ")),
        h("div", { style: "margin-top:10px" }, h("button", { class: "btn danger small", disabled: !g.perms.manage, onclick: () => {
          if (confirm(`حذف الروم «${c.name}» نهائياً من السيرفر؟`)) chanAct("delete", {}, "انحذف")();
        } }, "احذف الروم"))));
  });
  const newName = h("input", { placeholder: "اسم الروم الجديد", maxlength: "100" });
  const newLimit = h("input", { class: "num", type: "number", min: "0", max: "99", placeholder: "الحد (اختياري)" });
  kids.push(h("section", { class: "section" }, h("h2", null, "الرومات الصوتية"),
    chanCards.length ? chanCards : h("div", { class: "empty" }, "ما فيه رومات صوتية بهذا السيرفر"),
    h("details", { style: "margin-top:12px" }, h("summary", null, "روم صوتي جديد"),
      h("div", { class: "row", style: "margin-top:10px" }, h("div", { class: "grow" }, newName), h("div", { style: "width:130px" }, newLimit),
        h("button", { class: "btn primary", disabled: !g.perms.manage, title: g.perms.manage ? "" : "البوت ما عنده صلاحية Manage Channels",
          onclick: after(() => post("/voice/channel", { action: "create", name: newName.value, limit: newLimit.value }), "انسوّى الروم") }, "أنشئ"))),
    h("p", { class: "muted", style: "margin-top:12px" }, "كتم وتصميم ونقل وطرد الأشخاص يحتاج صلاحيات عند البوت (Mute / Deafen / Move Members) ورتبة البوت أعلى من الشخص.")));
  V.top.replaceChildren(...kids);
}

// ====================================================================== soundboard
const mp3Name = file => file.name.replace(/\.mp3$/i, "");
function uploadMp3(file, name, overwrite, onProgress) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", "/api/sounds/upload?name=" + encodeURIComponent(name) + (overwrite ? "&overwrite=1" : ""));
    x.upload.onprogress = e => e.lengthComputable && onProgress(e.loaded / e.total);
    x.onload = () => {
      let data = {}; try { data = JSON.parse(x.responseText); } catch {}
      if (x.status === 401) return location.reload();
      x.status < 300 ? resolve(data) : reject(Object.assign(new Error(data.error || "فشل الرفع"), { status: x.status }));
    };
    x.onerror = () => reject(new Error("انقطع الاتصال أثناء الرفع"));
    x.send(file);
  });
}
async function loadSounds() {
  const r = await act(() => api("/api/sounds"));
  if (!r) return;
  V.sounds = r; drawSounds();
}
function updateJoinSelect() {
  const sel = V.joinSel, g = vguild();
  if (!sel) return;
  // default: what the person picked before, else the room that has people in it, else the first room
  const fallback = g && (g.channels.find(c => c.members.some(m => !m.bot)) || g.channels[0]);
  const want = [sel.value, pref.get("vjoin", "")].find(v => v && g && g.channels.some(c => c.id === v)) || (fallback ? fallback.id : "");
  sel.replaceChildren(h("option", { value: "" }, g ? "اختر روم" : "البوت واقف"),
    ...(g ? g.channels.map(c => h("option", { value: c.id, selected: c.id === want }, c.name)) : []));
  sel.disabled = !g || (g.bot.connected);
}
async function playSound(name, mode) {
  if (V.playing) return;                    // a click is still being handled: ignore the double tap
  const g = vguild();
  if (!g) return toast("شغّل البوت أول", true);
  const body = { guild_id: g.id, sound: name, mode };
  if (!g.bot.connected) {
    if (!V.joinSel.value) return toast("البوت مو داخل روم. اختر له روم من فوق قايمة الأصوات", true);
    body.channel_id = V.joinSel.value; pref.set("vjoin", V.joinSel.value);
  }
  V.playing = true;
  const r = await act(() => bot("/voice/play", body)).finally(() => { V.playing = false; });
  if (r) toast(r.result === "queued" ? `«${name}» انضاف للطابور` : `يشتغل «${name}»`);
  refreshVoice(true);
}

let boardEls = {};
function drawBoard() {
  const file = h("input", { type: "file", accept: ".mp3,audio/mpeg", class: "hidden", id: "mp3file" });
  const name = h("input", { placeholder: "اسم الصوت (مثلاً: بوم)", maxlength: "60" });
  const playAfter = h("input", { type: "checkbox" });
  const bar = h("progress", { max: "1", value: "0", class: "hidden" });
  const zone = h("label", { class: "drop", for: "mp3file", tabindex: "0" }, "اضغط هنا لاختيار ملف mp3 أو اسحبه وفلته هنا");
  const upBtn = h("button", { class: "btn primary", disabled: true }, "ارفع واحفظ");
  const pick = f => {
    if (!f) return;
    if (!/\.mp3$/i.test(f.name) && f.type !== "audio/mpeg") return toast("لازم ملف mp3", true);
    const max = (V.sounds && V.sounds.max_mb) || 25;
    if (f.size > max * 1048576) return toast(`الملف أكبر من ${max} ميغا`, true);
    file._f = f; zone.textContent = `${f.name} (${kb(f.size)})`; upBtn.disabled = false;
    if (!name.value.trim()) name.value = mp3Name(f);
  };
  file.addEventListener("change", () => pick(file.files[0]));
  zone.addEventListener("keydown", e => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), file.click()));
  ["dragenter", "dragover"].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.add("over"); }));
  ["dragleave", "drop"].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.remove("over"); }));
  zone.addEventListener("drop", e => pick(e.dataTransfer.files[0]));
  const doUpload = async () => {
    const f = file._f, nm = name.value.trim();
    if (!f) return toast("اختر ملف mp3 أول", true);
    if (!nm) return toast("اكتب اسم للصوت", true);
    upBtn.disabled = true; bar.classList.remove("hidden"); bar.value = 0;
    let result;
    try {
      try { result = await uploadMp3(f, nm, false, p => { bar.value = p; }); }
      catch (e) {
        if (e.status !== 409 || !confirm(`${e.message}\nتبدّله بالملف الجديد؟`)) throw e;
        result = await uploadMp3(f, nm, true, p => { bar.value = p; });
      }
    } catch (e) { toast(e.message, true); upBtn.disabled = false; bar.classList.add("hidden"); return; }
    toast(`انحفظ «${result.name}»`);
    bar.classList.add("hidden");
    const shouldPlay = playAfter.checked;
    file.value = ""; file._f = null; name.value = ""; zone.textContent = "اضغط هنا لاختيار ملف mp3 أو اسحبه وفلته هنا";
    await loadSounds();
    if (shouldPlay) playSound(result.name, "now");
  };
  upBtn.addEventListener("click", doUpload);
  name.addEventListener("keydown", e => e.key === "Enter" && doUpload());

  V.joinSel = h("select", { "aria-label": "الروم اللي يدخله البوت اذا مو داخل" });
  const filter = h("input", { type: "search", placeholder: "ابحث بالأصوات", class: "grow", value: V.filter });
  filter.addEventListener("input", () => { V.filter = filter.value; drawSounds(); });
  boardEls = { list: h("div", { class: "sounds" }) };
  V.board.replaceChildren(
    h("section", { class: "section" }, h("h2", null, "ساوند بورد"),
      h("p", { class: "muted" }, "ارفع ملف mp3 وسمّه. ينحفظ بمجلد sounds/ بجهاز البوت وتشغّله بالروم الصوتي بضغطة. تقدر تحط ملفات mp3 يدوي بالمجلد وتطلع هنا."),
      zone, file,
      h("div", { class: "row field" }, h("div", { class: "grow" }, name), upBtn),
      h("div", { class: "row" }, h("label", { class: "check" }, playAfter, "شغّله بعد الرفع"), bar)),
    h("section", { class: "section" },
      h("div", { class: "row", style: "justify-content:space-between;margin-bottom:10px" }, h("h2", null, "الأصوات المحفوظة"),
        h("div", { class: "row" }, h("label", { style: "margin:0" }, "إذا البوت مو داخل، ادخل:"), V.joinSel)),
      h("div", { class: "field" }, filter),
      boardEls.list));
  updateJoinSelect();
  drawSounds();
}

function drawSounds() {
  const box = boardEls.list;
  if (!box) return;
  if (!V.sounds) return box.replaceChildren(h("p", { class: "muted" }, "..."));
  const q = V.filter.trim().toLowerCase();
  const list = V.sounds.sounds.filter(s => !q || s.name.toLowerCase().includes(q));
  if (!list.length) return box.replaceChildren(h("div", { class: "empty" }, V.sounds.sounds.length ? "ما لقيت" : "ما فيه أصوات. ارفع أول ملف mp3 من فوق."));
  box.replaceChildren(...list.map(s => {
    const previewBox = h("div", { class: "hidden" });
    const toggle = () => {
      if (previewBox.firstChild) { previewBox.replaceChildren(); previewBox.classList.add("hidden"); return; }
      box.querySelectorAll(".pad audio").forEach(a => { const p = a.parentElement; a.pause(); a.remove(); p.classList.add("hidden"); });
      const audio = h("audio", { controls: true, autoplay: true, src: "/api/sounds/file?name=" + encodeURIComponent(s.name) });
      previewBox.replaceChildren(audio); previewBox.classList.remove("hidden");
    };
    return h("div", { class: "pad", "data-name": s.name },
      h("button", { class: "go", title: "شغّله بالروم", onclick: () => playSound(s.name, "now") },
        h("b", { dir: "auto" }, s.name), h("span", { class: "muted num", dir: "ltr" }, kb(s.size))),
      h("div", { class: "tools" },
        h("button", { class: "btn small", onclick: () => playSound(s.name, "queue") }, "للطابور"),
        h("button", { class: "btn small", onclick: toggle }, "اسمعه هنا"),
        h("button", { class: "btn small", onclick: async () => {
          const to = prompt("الاسم الجديد:", s.name);
          if (to && to !== s.name && await act(() => api("/api/sounds/rename", { name: s.name, to }), "انغيّر الاسم")) loadSounds();
        } }, "غيّر الاسم"),
        h("button", { class: "btn small danger", onclick: async () => {
          if (confirm(`حذف الصوت «${s.name}»؟`) && await act(() => api("/api/sounds/delete", { name: s.name }), "انحذف")) loadSounds();
        } }, "احذف")),
      previewBox);
  }));
  markPlaying();
}
// the pad of the sound that is playing right now lights up
function markPlaying() {
  const g = vguild(), now = g && g.bot.playing ? (g.bot.current || "").toLowerCase() : "";
  document.querySelectorAll(".pad").forEach(p => p.classList.toggle("now", !!now && p.dataset.name.toLowerCase() === now));
}

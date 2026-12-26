"use strict";
// Words, file editor and settings tabs. Loaded after app.js (uses its helpers: h, api, act, toast, S ...).
// Everything is built with textContent / value only: file text and names are never parsed as HTML.

const when = sec => new Date(sec * 1000).toLocaleString("en-GB", { hour12: false });
const kb = n => n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(1) + " KB" : (n / 1048576).toFixed(1) + " MB";
function download(url) { const a = h("a", { href: url }); document.body.append(a); a.click(); a.remove(); }

// ====================================================================== words
RENDERERS.words = function renderWords() {
  const st = { lang: pref.get("wordlang", "en"), saved: "", dirty: false };
  const area = h("textarea", { class: "mono tall", spellcheck: "false", dir: "auto" });
  const count = h("span", { class: "muted" });
  const note = h("p", { class: "muted" });
  const quick = h("input", { placeholder: "كلمة أو جملة وتنضاف", dir: "auto", class: "grow" });
  const find = h("input", { type: "search", placeholder: "ابحث بالقائمة", class: "grow" });
  const segs = h("div", { class: "seg" });
  const words = () => area.value.split("\n").map(x => x.trim()).filter(x => x && !x.startsWith("#"));
  const mark = () => {
    st.dirty = area.value !== st.saved;
    count.textContent = `${words().length} كلمة` + (st.dirty ? " · فيه تعديل ما انحفظ" : "");
    save.disabled = !st.dirty;
  };
  S.leave = () => !st.dirty || confirm("عندك تعديل ما انحفظ بقائمة الكلمات. تطلع بدون حفظ؟");
  const load = async lang => {
    if (st.dirty && lang !== st.lang && !confirm("عندك تعديل ما انحفظ. تبدّل اللغة بدون حفظ؟")) return;
    const r = await act(() => api("/api/words?lang=" + lang));
    if (!r) return;
    st.lang = lang; pref.set("wordlang", lang);
    st.saved = r.content; area.value = r.content; area.dir = lang === "ar" ? "rtl" : "ltr";
    segs.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.m === lang));
    mark();
  };
  segs.append(...[["en", "English"], ["ar", "العربي"]].map(([id, label]) => h("button", { "data-m": id, "aria-pressed": id === st.lang, onclick: () => load(id) }, label)));
  const save = h("button", { class: "btn primary", onclick: async () => {
    const r = await act(() => api("/api/words", { lang: st.lang, content: area.value }));
    if (!r) return;
    st.saved = area.value; mark();
    toast(r.reloaded ? `انحفظت (${r.count}) وطُبقت على البوت الشغال` : `انحفظت (${r.count}). تنطبق عند تشغيل البوت`);
    load(st.lang);
  } }, "حفظ");
  area.addEventListener("input", mark);
  area.addEventListener("keydown", e => { if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); save.click(); } });
  const addQuick = () => {
    const v = quick.value.trim();
    if (!v) return;
    if (words().some(w => w.toLowerCase() === v.toLowerCase())) { toast("الكلمة موجودة", true); return; }
    area.value = area.value.replace(/\n*$/, "\n") + v + "\n"; quick.value = ""; mark();
    area.scrollTop = area.scrollHeight;
  };
  quick.addEventListener("keydown", e => e.key === "Enter" && addQuick());
  find.addEventListener("input", () => {
    const q = find.value.trim().toLowerCase();
    if (!q) return note.textContent = "";
    const i = area.value.toLowerCase().indexOf(q);
    if (i < 0) return note.textContent = "ما لقيت";
    note.textContent = ""; area.focus(); area.setSelectionRange(i, i + q.length);
    area.scrollTop = Math.max(0, area.value.slice(0, i).split("\n").length - 3) * 24; find.focus();
  });
  const tidy = () => {
    const seen = new Set(), keep = [];
    for (const line of area.value.split("\n")) {
      const t = line.trim(); if (!t) continue;
      const k = t.toLowerCase(); if (!t.startsWith("#") && seen.has(k)) continue;
      seen.add(k); keep.push(t);
    }
    area.value = keep.join("\n") + "\n"; mark();
  };
  $main.append(h("section", { class: "section" }, h("h2", null, "الكلمات الممنوعة"),
    h("p", { class: "muted" }, "كلمة وحدة بكل سطر. السطر اللي يبدأ بـ # تعليق. الرسالة اللي فيها كلمة منها تنحذف وينقص من صاحبها 100 فلوس. الكلمات نفسها ما تنطبع أبداً بالكونسول ولا باللوغ."),
    h("div", { class: "row", style: "justify-content:space-between;margin-bottom:10px" }, segs, count),
    h("div", { class: "row field" }, quick, h("button", { class: "btn", onclick: addQuick }, "أضف"), find),
    note, area,
    h("div", { class: "row", style: "margin-top:12px" }, save, h("button", { class: "btn", onclick: tidy }, "رتّب وشيل المكرر"),
      h("button", { class: "btn", onclick: () => load(st.lang) }, "تراجع عن التعديل"))));
  load(st.lang);
};

// ====================================================================== files
RENDERERS.files = async function renderFiles() {
  const E = { path: null, saved: "", eol: "lf", create: false, files: [], deleted: [], dirty: false, readonly: false };
  const area = h("textarea", { class: "mono editor", spellcheck: "false", dir: "ltr", wrap: "off", disabled: true });
  const pathLabel = h("b", { class: "num", dir: "ltr" }, "اختر ملف من القائمة");
  const dirtyDot = h("span", { class: "unsaved hidden", title: "فيه تعديل ما انحفظ" }, "●");
  const info = h("span", { class: "muted num", dir: "ltr" });
  const problem = h("div", { class: "note bad hidden" });
  const list = h("div", { class: "flist" });
  const find = h("input", { type: "search", placeholder: "ابحث باسم الملف" });
  const saveBtn = h("button", { class: "btn primary", disabled: true, onclick: () => saveChecked() }, "حفظ (Ctrl+S)");
  const versions = h("button", { class: "btn", disabled: true, onclick: showVersions }, "النسخ القديمة");
  const renameBtn = h("button", { class: "btn", disabled: true, onclick: rename }, "إعادة تسمية");
  const delBtn = h("button", { class: "btn danger", disabled: true, onclick: remove }, "حذف");
  const side = h("div", { class: "panelbox hidden" });
  const gotoLine = h("input", { class: "num", inputmode: "numeric", placeholder: "رقم سطر", style: "width:110px;min-height:40px" });
  const wrapBox = h("input", { type: "checkbox" });
  const pos = h("span", { class: "muted num", dir: "ltr" });

  S.leave = () => !E.dirty || confirm("عندك تعديل ما انحفظ بهذا الملف. تطلع بدون حفظ؟");
  window.onbeforeunload = () => (E.dirty && S.tab === "files" ? "unsaved" : undefined);

  const mark = () => {
    E.dirty = !E.readonly && area.value !== E.saved;
    dirtyDot.classList.toggle("hidden", !E.dirty);
    saveBtn.disabled = !E.path || (!E.dirty && !E.create);
    const lines = area.value ? area.value.split("\n").length : 0;
    info.textContent = E.path ? `${lines} lines · ${kb(new Blob([area.value]).size)}` : "";
  };
  const cursor = () => {
    const before = area.value.slice(0, area.selectionStart).split("\n");
    pos.textContent = E.path ? `Ln ${before.length}, Col ${before[before.length - 1].length + 1}` : "";
  };
  const showProblem = (text, extra) => {
    problem.replaceChildren();
    problem.classList.toggle("hidden", !text);
    if (text) problem.append(h("span", null, text), ...(extra || []));
  };
  const jump = n => {
    const lines = area.value.split("\n"); n = Math.min(Math.max(1, n), lines.length);
    let start = 0; for (let i = 0; i < n - 1; i++) start += lines[i].length + 1;
    area.focus(); area.setSelectionRange(start, start + lines[n - 1].length);
    const lh = parseFloat(getComputedStyle(area).lineHeight) || 20;
    area.scrollTop = Math.max(0, (n - 4) * lh); cursor();
  };

  function drawList() {
    const q = find.value.trim().toLowerCase();
    const groups = new Map();
    for (const f of E.files) {
      if (q && !f.path.toLowerCase().includes(q)) continue;
      const i = f.path.lastIndexOf("/"), dir = i < 0 ? "(المجلد الرئيسي)" : f.path.slice(0, i);
      if (!groups.has(dir)) groups.set(dir, []);
      groups.get(dir).push(f);
    }
    const kids = [];
    for (const [dir, items] of groups) {
      kids.push(h("div", { class: "fdir num", dir: "ltr" }, dir));
      for (const f of items) {
        kids.push(h("button", { class: "fitem num" + (f.path === E.path ? " cur" : ""), dir: "ltr", title: `${kb(f.size)} · ${when(f.time)}`,
          onclick: () => openFile(f.path) }, f.path.slice(f.path.lastIndexOf("/") + 1) + (f.big ? "  (كبير)" : "")));
      }
    }
    if (!kids.length) kids.push(h("p", { class: "muted", style: "padding:8px" }, "ما لقيت ملفات"));
    if (E.deleted.length) {
      kids.push(h("details", { class: "fdel" }, h("summary", null, `ملفات محذوفة (${E.deleted.length})`),
        E.deleted.map(p => h("button", { class: "fitem num", dir: "ltr", onclick: () => openDeleted(p) }, p))));
    }
    list.replaceChildren(...kids);
  }
  async function loadList() {
    const r = await act(() => api("/api/files/list"));
    if (!r) return;
    E.files = r.files; E.deleted = r.deleted; drawList();
  }
  function setEditor(path, content, eol, opts = {}) {
    E.path = path; E.saved = opts.savedAs ?? content; E.eol = eol; E.create = !!opts.create; E.readonly = false;
    area.disabled = false; area.value = content; area.scrollTop = 0;
    pathLabel.textContent = path;
    [versions, renameBtn, delBtn].forEach(b => b.disabled = !!opts.create);
    side.classList.add("hidden"); showProblem("");
    mark(); cursor(); drawList();
  }
  async function openFile(path) {
    if (E.dirty && path !== E.path && !confirm("عندك تعديل ما انحفظ. تفتح ملف ثاني بدونه؟")) return;
    const r = await act(() => api("/api/files/read?path=" + encodeURIComponent(path)));
    if (r) setEditor(r.path, r.content, r.eol);
  }
  async function openDeleted(path) {
    if (E.dirty && !confirm("عندك تعديل ما انحفظ. تفتح ملف ثاني بدونه؟")) return;
    const r = await act(() => api("/api/files/backups?path=" + encodeURIComponent(path)));
    if (!r || !r.backups.length) return toast("ما فيه نسخة", true);
    const last = await act(() => api("/api/files/read?path=" + encodeURIComponent(path) + "&backup=" + r.backups[0].name));
    if (!last) return;
    setEditor(path, last.content, last.eol, { create: true, savedAs: "" });
    showProblem("هذا الملف انحذف. هذي آخر نسخة منه. اضغط حفظ حتى ترجّعه.");
  }

  // a Python / JSON typo is reported first: the file is NOT saved unless you choose "save anyway"
  async function saveChecked() {
    if (!E.path) return;
    try {
      await api("/api/files/write", { path: E.path, content: area.value, check: true, create: E.create, eol: E.eol }).then(r => afterSave(r));
    } catch (err) {
      const d = err.data || {};
      if (d.check_failed) {
        showProblem(err.message + ". الملف ما انحفظ.", [
          d.line ? h("button", { class: "btn small", onclick: () => jump(d.line) }, "روح للسطر") : null,
          h("button", { class: "btn small danger", onclick: async () => { const r = await act(() => api("/api/files/write", { path: E.path, content: area.value, check: false, create: E.create, eol: E.eol })); if (r) afterSave(r); } }, "احفظ رغم الخطأ")]);
        if (d.line) jump(d.line);
      } else toast(err.message, true);
    }
  }
  function afterSave(r) {
    E.saved = area.value; E.create = false; mark(); showProblem("");
    if (r.unchanged) toast("ما تغيّر شي");
    else {
      toast("انحفظ");
      if (/\.(py|json)$/.test(E.path) || E.path.startsWith("panel/")) S.pendingRestart = true;
      updateRail();
    }
    [versions, renameBtn, delBtn].forEach(b => b.disabled = false);
    loadList();
  }

  async function showVersions() {
    const r = await act(() => api("/api/files/backups?path=" + encodeURIComponent(E.path)));
    if (!r) return;
    side.classList.remove("hidden");
    side.replaceChildren(h("div", { class: "row", style: "justify-content:space-between" }, h("b", null, "النسخ القديمة"),
      h("button", { class: "btn small", onclick: () => side.classList.add("hidden") }, "إغلاق")),
      h("p", { class: "muted" }, "كل مرة تحفظ، النسخة اللي قبلها تنحفظ. اضغط نسخة حتى تنفتح بالمحرر (ما تنحفظ إلا إذا ضغطت حفظ)."),
      ...(r.backups.length ? r.backups.map(b => h("button", { class: "fitem num", dir: "ltr", onclick: async () => {
        const c = await act(() => api(`/api/files/read?path=${encodeURIComponent(E.path)}&backup=${b.name}`));
        if (!c) return;
        area.value = c.content; mark(); cursor();
        toast("انفتحت النسخة. اضغط حفظ إذا تريد ترجعها");
      } }, `${when(b.time)}  ·  ${kb(b.size)}`)) : [h("p", { class: "muted" }, "ما فيه نسخ قديمة بعد")]));
  }
  async function rename() {
    const to = prompt("الاسم الجديد (مع المجلد):", E.path);
    if (!to || to === E.path) return;
    if (E.dirty && !confirm("التعديلات اللي ما انحفظت راح تضيع. كمّل؟")) return;
    const r = await act(() => api("/api/files/rename", { path: E.path, to }), "انغيّر الاسم");
    if (r) { E.dirty = false; await loadList(); openFile(r.path); }
  }
  async function remove() {
    if (!confirm(`حذف ${E.path}؟ تقدر ترجعه من "ملفات محذوفة".`)) return;
    const r = await act(() => api("/api/files/delete", { path: E.path }), "انحذف");
    if (!r) return;
    if (/\.py$/.test(E.path)) S.pendingRestart = true;
    E.path = null; E.dirty = false; E.saved = ""; area.value = ""; area.disabled = true;
    pathLabel.textContent = "اختر ملف من القائمة"; [saveBtn, versions, renameBtn, delBtn].forEach(b => b.disabled = true);
    mark(); updateRail(); loadList();
  }
  function newFile() {
    if (E.dirty && !confirm("عندك تعديل ما انحفظ. تسوي ملف جديد بدونه؟")) return;
    const path = prompt("اسم الملف الجديد مع المجلد، مثلاً:  commands/hello.py", "commands/");
    if (!path || path.endsWith("/")) return;
    if (E.files.some(f => f.path === path)) return toast("فيه ملف بهذا الاسم", true);
    const sample = path.endsWith(".py") && path.startsWith("commands/")
      ? 'from discord.ext import commands\n\n\nclass Hello(commands.Cog):\n    @commands.command()\n    async def hello(self, ctx):\n        await ctx.send("hi")\n\n\nasync def setup(bot):\n    await bot.add_cog(Hello())\n' : "";
    setEditor(path, sample, "lf", { create: true, savedAs: "" });
    showProblem("ملف جديد، ما انحفظ للحين. اضغط حفظ.");
    saveBtn.disabled = false;
  }

  area.addEventListener("input", () => { mark(); });
  ["keyup", "click", "focus"].forEach(ev => area.addEventListener(ev, cursor));
  area.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); saveChecked(); }
    else if (e.key === "Tab" && !e.ctrlKey && !e.altKey) {            // Tab = 4 spaces (indentation)
      e.preventDefault();
      const s = area.selectionStart, t = area.selectionEnd;
      area.setRangeText("    ", s, t, "end"); mark();
    }
  });
  wrapBox.addEventListener("change", () => area.setAttribute("wrap", wrapBox.checked ? "soft" : "off"));
  gotoLine.addEventListener("keydown", e => { if (e.key === "Enter" && gotoLine.value) jump(parseInt(gotoLine.value, 10) || 1); });
  find.addEventListener("input", drawList);

  const size = pref.get("editorsize", "14");
  area.style.fontSize = size + "px";
  const zoom = d => { const n = Math.min(24, Math.max(10, parseInt(area.style.fontSize, 10) + d)); area.style.fontSize = n + "px"; pref.set("editorsize", n); };

  $main.append(
    h("section", { class: "section" }, h("div", { class: "row", style: "justify-content:space-between" }, h("h2", null, "ملفات المشروع"),
      h("div", { class: "row" },
        h("button", { class: "btn small", onclick: newFile }, "ملف جديد"),
        h("button", { class: "btn small", title: "كل ملفات المشروع النصية، بدون التوكين والبيانات", onclick: () => download("/api/download/project") }, "نزّل المشروع zip"))),
      h("div", { class: "note warn" }, "تنبيه: أي شخص يعرف باسوورد اللوحة يقدر يعدّل كود البوت، يعني يقدر يشغّل أي شي على جهازك. لا تفتح اللوحة للإنترنت بدون حماية. كل حفظ يحتفظ بنسخة قديمة وتقدر ترجعها."),
      h("div", { class: "files" },
        h("div", { class: "fside" }, h("div", { class: "field" }, find), list),
        h("div", { class: "fmain" },
          h("div", { class: "row editbar" }, dirtyDot, pathLabel, h("span", { class: "grow" }), info),
          problem,
          area,
          h("div", { class: "row editbar" }, pos, h("span", { class: "grow" }),
            h("label", { class: "check" }, wrapBox, "لف الأسطر"),
            h("button", { class: "btn small", "aria-label": "صغّر الخط", onclick: () => zoom(-1) }, "A-"),
            h("button", { class: "btn small", "aria-label": "كبّر الخط", onclick: () => zoom(1) }, "A+"), gotoLine),
          h("div", { class: "row", style: "margin-top:8px" }, saveBtn, versions, renameBtn, delBtn),
          side))));
  await loadList();
};

// ====================================================================== settings
RENDERERS.settings = async function renderSettings() {
  const box = h("div"); $main.append(box);
  const r = await act(() => api("/api/info")) || {};
  const running = !!(S.state && (S.state.running || S.state.api_online));
  const cur = h("input", { type: "password", autocomplete: "current-password", dir: "ltr", placeholder: "الباسوورد الحالي" });
  const nw = h("input", { type: "password", autocomplete: "new-password", dir: "ltr", placeholder: "الباسوورد الجديد (6 حروف أو أكثر)" });
  const tok = h("input", { type: "password", autocomplete: "off", dir: "ltr", placeholder: "التوكين الجديد", disabled: running });
  const sizeSeg = h("div", { class: "seg" }, [["s", "صغير"], ["m", "وسط"], ["l", "كبير"]].map(([id, label]) =>
    h("button", { "aria-pressed": pref.get("size", "m") === id, onclick: ev => { pref.set("size", id); applyTextSize(); sizeSeg.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b === ev.target)); } }, label)));
  const fact = (k, v) => h("div", null, h("span", { class: "muted" }, k), h("b", { class: "num" }, v));
  box.append(
    h("section", { class: "section" }, h("h2", null, "معلومات"),
      h("div", { class: "stats" }, fact("بايثون", r.python || "-"), fact("اللاعبين", r.users ?? "-"), fact("الاونرز", r.owners ?? "-"),
        fact("حجم data.db", r.db_size ? kb(r.db_size) : "-"), fact("حجم log.log", kb(r.log_size || 0)), fact("التوكين", r.token_set ? "محفوظ" : "ناقص"))),
    h("section", { class: "section" }, h("h2", null, "نسخ احتياطي وتنزيل"),
      h("p", { class: "muted" }, "نسخة data.db تنعمل بطريقة آمنة حتى لو البوت شغال، والتوكين ينشال منها. إذا رجّعتها يسألك البوت عن التوكين."),
      h("div", { class: "row" },
        h("button", { class: "btn primary", onclick: () => download("/api/download/db") }, "نزّل نسخة data.db"),
        h("button", { class: "btn", onclick: () => download("/api/download/log") }, "نزّل log.log"),
        h("button", { class: "btn", onclick: () => download("/api/download/project") }, "نزّل المشروع zip"))),
    h("section", { class: "section" }, h("h2", null, "حجم الخط"), sizeSeg),
    h("section", { class: "section" }, h("h2", null, "باسوورد اللوحة"),
      h("div", { class: "field" }, cur), h("div", { class: "field" }, nw),
      h("p", { class: "muted" }, "بعد التغيير تنطرد كل الأجهزة الثانية الداخلة على اللوحة."),
      h("button", { class: "btn primary", onclick: async () => {
        if (await act(() => api("/api/settings/password", { current: cur.value, new: nw.value }), "انغيّر الباسوورد")) { cur.value = ""; nw.value = ""; }
      } }, "غيّر الباسوورد")),
    h("section", { class: "section" }, h("h2", null, "توكين البوت"),
      h("p", { class: "muted" }, running ? "أوقف البوت أول حتى تقدر تغيّر التوكين." : "التوكين ينحفظ بـ data.db وينقرأ عند التشغيل. ما ينعرض أبداً هنا."),
      h("div", { class: "field" }, tok),
      h("button", { class: "btn primary", disabled: running, onclick: async () => {
        if (!tok.value.trim()) return toast("الصق التوكين أول", true);
        if (await act(() => api("/api/settings/token", { token: tok.value }), "انحفظ التوكين")) tok.value = "";
      } }, "احفظ التوكين")));
};

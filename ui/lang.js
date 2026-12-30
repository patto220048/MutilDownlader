"use strict";
/* Interface language. The app is written in Vietnamese; for English, every text that reaches the page is looked
   up in en.js just before it is painted. In Vietnamese nothing runs. */
const Lang = (() => {
  // text written by people (titles, captions, notes, AI answers): only fixed texts such as "(no caption)" change
  const USER = ".title,.lt,.vdesc,.cmt .tx,.mytitle,.lbrow .d,.icard .t,.icard .no,.aimd,#lTitle,#pTitle,#vModal h2,#mIdeas b,textarea,code";
  // the same Vietnamese word with another meaning in this place
  const HERE = [["#addBtn,.btn", { "Tải xuống": "Download" }], [".st", { "Tạm dừng": "Paused" }], [".cell,.stat,span", { "Lưu": "Saves" }]];
  const ATTRS = ["title", "placeholder", "aria-label"];
  const VI = /[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]|[\dKMB] (?:video|view|hashtag|link|follower)\b/i;
  const squeeze = s => s.replace(/\s+/g, " ").trim();
  let on = false, watching = null;
  const exact = new Map(), patterns = [], cache = new Map();

  function load() {
    for (const line of EN.split("\n")) {
      const at = line.indexOf(" ⇒ "); if (at < 0) continue;
      const vi = squeeze(line.slice(0, at)), en = squeeze(line.slice(at + 3));
      if (!vi.includes("{}")) { if (!exact.has(vi)) exact.set(vi, en); continue; }
      const rx = vi.split("{}").map(p => p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("([^]*?)");
      patterns.push([new RegExp("^" + rx + "$"), en.split("{}"), vi.replace(/\{\}/g, "").length]);
    }
    patterns.sort((a, b) => b[2] - a[2]);  // the most specific line wins
  }
  const single = s => s.replace(/(^|[^\d.,/\w])1 (video|view|link|file|clip|hashtag|item|day|error|measurement|frame|subtitle|project|channel|keyword|follower)s\b/g, "$11 $2");

  /** English of one text without its outer spaces, or null when it is not one of ours. */
  function find(s, deep = 0) {
    if (exact.has(s)) return exact.get(s);
    if (deep > 4 || !VI.test(s)) return null;
    if (s.startsWith("· ")) { const r = find(s.slice(2), deep + 1); return r && "· " + r; }
    for (const [rx, en] of patterns) {
      const m = rx.exec(s); if (!m) continue;
      return en.map((p, i) => p + (i < en.length - 1 ? part(m[i + 1], deep + 1) : "")).join("");
    }
    if (s.includes("·")) {  // several texts in a row, each optional
      const bits = s.split("·"), out = bits.map(b => part(b, deep + 1));
      if (out.some((b, i) => b !== bits[i])) return out.join("·");
    }
    return null;
  }
  function part(s, deep) {
    const m = /^(\s*)([^]*?)(\s*)$/.exec(s);
    return m[2] ? m[1] + (find(squeeze(m[2]), deep) ?? m[2]) + m[3] : s;
  }
  function tr(s, fixedOnly = false) {
    if (!on || !s || !s.trim()) return s;
    if (fixedOnly) { const m = /^(\s*)([^]*?)(\s*)$/.exec(s); return m[1] + (exact.get(squeeze(m[2])) ?? m[2]) + m[3]; }
    let r = cache.get(s);
    if (r === undefined) { r = single(part(s, 0)); if (cache.size > 4000) cache.clear(); cache.set(s, r); }
    return r;
  }

  // what we wrote, with the Vietnamese it came from: switching back needs no reload
  const texts = new WeakMap(), attrs = new WeakMap();
  function here(el, vi) {
    for (const [sel, map] of HERE) if (map[vi] && el.matches(sel)) return map[vi];
    return null;
  }
  function doText(n) {
    const el = n.parentElement; if (!el || el.tagName === "SCRIPT" || el.tagName === "STYLE") return;
    const rec = texts.get(n), vi = rec && rec.out === n.data ? rec.vi : n.data;
    if (!vi.trim()) return;
    const out = (on && here(el, vi.trim())) || tr(vi, !!el.closest(USER));
    if (out !== vi) texts.set(n, { vi, out });
    if (out !== n.data) n.data = out;
  }
  function doAttrs(el) {
    for (const a of ATTRS) {
      const now = el.getAttribute(a); if (!now) continue;
      const all = attrs.get(el) || {}, vi = all[a] && all[a].out === now ? all[a].vi : now;
      const out = (on && here(el, vi)) || tr(vi, el.matches(USER) && a === "title");
      if (out !== vi) { all[a] = { vi, out }; attrs.set(el, all); }
      if (out !== now) el.setAttribute(a, out);
    }
  }
  function walk(root) {
    if (root.nodeType === 3) return doText(root);
    if (root.nodeType !== 1) return;
    doAttrs(root);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    while (w.nextNode()) w.currentNode.nodeType === 3 ? doText(w.currentNode) : doAttrs(w.currentNode);
  }

  function set(code) {
    const want = code === "en";
    document.documentElement.lang = want ? "en" : "vi";
    if (want === on) return;
    if (want && !exact.size) load();
    on = want; cache.clear();
    if (!watching) {
      watching = new MutationObserver(ms => ms.forEach(m => m.type === "childList" ? m.addedNodes.forEach(walk)
        : m.type === "characterData" ? doText(m.target) : doAttrs(m.target)));
      watching.observe(document.body, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ATTRS });
    }
    walk(document.body);
  }
  for (const f of ["confirm", "prompt"]) { const real = window[f].bind(window); window[f] = (m, ...a) => real(tr(m), ...a); }
  return { set, tr, get locale() { return on ? "en-GB" : "vi-VN"; } };
})();

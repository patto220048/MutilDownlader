"use strict";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

// ---------- bridge: pywebview window or browser fallback ----------
function call(name, ...args) {
  if (window.pywebview && window.pywebview.api && window.pywebview.api[name]) {
    return window.pywebview.api[name](...args);
  }
  return fetch("/api/" + name, { method: "POST", body: JSON.stringify(args) }).then(r => r.json());
}

const S = { jobs: new Map(), rev: 0, settings: {}, labels: {}, native: false, quality: "best" };
const ACTIVE = new Set(["queued", "running", "waiting"]);
const STATUS = { queued: "Chờ", running: "Đang tải", waiting: "Đang chờ", done: "Xong", skipped: "Đã có", failed: "Lỗi", paused: "Tạm dừng", cancelled: "Đã huỷ" };

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// icons come from the sprite at the top of index.html
const I = new Proxy({}, { get: (_, n) => `<svg class="i"><use href="#i-${n}"/></svg>` });
function fmtBytes(n) {
  if (!n) return "";
  const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return n.toFixed(i ? 1 : 0) + " " + u[i];
}
function toast(msg, ms = 2200) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), ms);
}

/** After something went to the trash: say so, with a way back. */
function toastUndo(msg, ids, extra = "") {
  toast(msg + extra, 7000); if (!ids || !ids.length) return;
  const b = document.createElement("button"); b.textContent = "Hoàn tác";
  b.onclick = () => { $("#toast").hidden = true; restore(ids); };
  $("#toast").append(b);
}

// ---------- tabs ----------
const scrolled = {};  // each page keeps its own place
$$(".nav").forEach(b => b.onclick = () => {
  const main = $("main"); scrolled[$(".nav.active").dataset.tab] = main.scrollTop;
  setTimeout(() => (main.scrollTop = scrolled[b.dataset.tab] || 0));
  $$(".nav").forEach(x => x.classList.toggle("active", x === b));
  $$(".tab").forEach(x => x.classList.toggle("active", x.id === "tab-" + b.dataset.tab));
  if (b.dataset.tab === "hist") loadHistory().then(checkGone);
  drawSel();
  if (b.dataset.tab === "trash") loadTrash();
  if (b.dataset.tab === "my") renderMyList();
  if (b.dataset.tab === "viral") viralOpen();
  else viralStop();
  if (b.dataset.tab === "set") { call("ytdlp_version").then(v => ($("#ytv").textContent = v)); refreshViralSettings(); }
});

// ---------- quality ----------
function setQuality(q) {
  S.quality = q;
  $$("#quality button").forEach(b => b.classList.toggle("on", b.dataset.q === q));
}
$$("#quality button").forEach(b => b.onclick = () => {
  setQuality(b.dataset.q);
  call("save_settings", { quality: b.dataset.q }).then(r => (S.settings = r.settings));
});

// ---------- add ----------
const L = { url: "", items: [], sel: new Set(), sort: "new" };
async function openList(url) {
  L.url = url; L.sel.clear();
  $("#listCard").hidden = false; $("#lTitle").textContent = "Đang lấy danh sách…"; $("#lList").innerHTML = "";
  $("#lNote").textContent = /tiktok\.com/i.test(url) ? "TikTok trả danh sách chậm: khoảng 15–40 giây cho 100 video." : ""; $("#lGo").disabled = true;
  const r = await call("list_channel", url, +$("#lLimit").value);
  if (L.url !== url) return;
  if (!r.ok) { $("#lTitle").textContent = "Không lấy được danh sách"; $("#lNote").textContent = r.error; return; }
  L.items = r.items;
  $("#lTitle").textContent = `${r.title || url} · ${r.items.length} video`;
  const noViews = r.items.length && r.items.every(v => v.views == null);
  $("#lNote").textContent = noViews ? "Không có lượt xem / ngày đăng (lấy bằng yt-dlp). Dán YouTube API key trong Cài đặt để lọc theo view và ngày." : "";
  renderList();
}
function listShown() {
  const now = Date.now() / 1000, age = +$("#lAge").value, minV = +$("#lMinV").value || 0;
  let rows = L.items.filter(v => (!$("#lHide").checked || !v.done) && (!$("#lShort").checked || !v.duration || v.duration <= 180)
    && (!age || !v.ts || now - v.ts <= age * 86400) && (!minV || (v.views || 0) >= minV));
  rows = rows.slice().sort((a, b) => L.sort === "views" ? (b.views || 0) - (a.views || 0) : (b.ts || 0) - (a.ts || 0));
  return rows;
}
const dur = s => s ? (s >= 3600 ? Math.floor(s / 3600) + ":" : "") + String(Math.floor(s % 3600 / 60)).padStart(s >= 3600 ? 2 : 1, "0") + ":" + String(s % 60).padStart(2, "0") : "";
function renderList() {
  const rows = listShown();
  $("#lList").innerHTML = rows.map(v => `<label class="lrow ${L.sel.has(v.url) ? "sel" : ""}" data-u="${esc(v.url)}">
      <input type="checkbox" ${L.sel.has(v.url) ? "checked" : ""}>${v.thumb ? `<img loading="lazy" referrerpolicy="no-referrer" src="${esc(v.thumb)}">` : `<span class="ph"></span>`}
      <span class="lt">${esc(v.title)}${v.done ? ` <span class="badge">đã tải</span>` : ""}</span>
      <span class="ln">${v.views != null ? num(v.views) + " view" : ""}</span><span class="ln">${v.ts ? new Date(v.ts * 1000).toLocaleDateString(Lang.locale, { day: "2-digit", month: "2-digit", year: "2-digit" }) : ""}</span><span class="ln">${dur(v.duration)}</span></label>`).join("")
    || `<div class="muted" style="padding:10px">Không có video nào khớp bộ lọc.</div>`;
  updList(rows.length);
}
function updList(shown = listShown().length) {
  $("#lCount").textContent = `Đang hiện ${shown}/${L.items.length} · đã chọn ${L.sel.size}`;
  $("#lGo").disabled = !L.sel.size; $("#lGo").textContent = `Tải ${L.sel.size} video`;
}
$("#lList").addEventListener("change", e => {
  const row = e.target.closest(".lrow"); if (!row) return;
  e.target.checked ? L.sel.add(row.dataset.u) : L.sel.delete(row.dataset.u);
  row.classList.toggle("sel", e.target.checked); updList();
});
["#lAge", "#lShort", "#lHide", "#lMinV"].forEach(s => $(s).addEventListener(s === "#lMinV" ? "input" : "change", renderList));
$$("#lSort button").forEach(b => b.onclick = () => { $$("#lSort button").forEach(x => x.classList.toggle("on", x === b)); L.sort = b.dataset.v; renderList(); });
$("#lLimit").onchange = () => L.url && openList(L.url);
$("#lAll").onclick = () => { listShown().forEach(v => L.sel.add(v.url)); renderList(); };
$("#lNone").onclick = () => { L.sel.clear(); renderList(); };
$("#lClose").onclick = () => { $("#listCard").hidden = true; L.url = ""; };
$("#lGo").onclick = async () => {
  const urls = L.items.filter(v => L.sel.has(v.url)).map(v => v.url);
  const r = await call("add", urls.join("\n"), $("#force").checked, $("#dlProject").value);
  toast(r.added ? `Đã thêm ${r.added} video vào hàng đợi` : "Các video này đã có trong hàng đợi"); kick();
  L.sel.clear(); renderList();
};

async function addText(text, force = $("#force").checked) {
  if (!text.trim()) return toast("Chưa có link.");
  const k = await call("link_kind", text);
  if (k.collections.length) {
    // channel / playlist / profile links open the picker; ordinary links in the same paste are queued
    const rest = text.split(/\s+/).filter(t => !k.collections.some(c => t.includes(c))).join("\n");
    if (k.count > k.collections.length && rest.trim()) {
      const r = await call("add", rest, force, $("#dlProject").value);
      if (r.added) { toast(`Đã thêm ${r.added} link vào hàng đợi`); kick(); }
    }
    $("#urls").value = k.collections.slice(1).join("\n");
    if (k.collections.length > 1) toast("Mở từng kênh một: các link kênh còn lại vẫn để trong ô.", 5000);
    return openList(k.collections[0]);
  }
  const r = await call("add", text, force, $("#dlProject").value);
  if (!r.added) return toast("Không tìm thấy link hợp lệ.");
  toast(`Đã thêm ${r.added} link vào hàng đợi`);
  $("#urls").value = "";
  kick();
}
$("#btnAdd").onclick = () => addText($("#urls").value);
$("#urls").addEventListener("keydown", e => { if (e.key === "Enter" && e.ctrlKey) addText($("#urls").value); });
$("#btnPaste").onclick = async () => {
  try { $("#urls").value += (($("#urls").value ? "\n" : "") + await navigator.clipboard.readText()); }
  catch { toast("Không đọc được clipboard, hãy dùng Ctrl+V."); }
};

// drag & drop: text or .txt files
const drop = $("#drop");
["dragenter", "dragover"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("drag"); }));
["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, () => drop.classList.remove("drag")));
drop.addEventListener("drop", async e => {
  e.preventDefault();
  let text = e.dataTransfer.getData("text") || "";
  for (const f of e.dataTransfer.files || []) if (/\.txt$/i.test(f.name)) text += "\n" + await f.text();
  if (text.trim()) $("#urls").value += ($("#urls").value ? "\n" : "") + text.trim();
});

// ---------- clipboard suggestion ----------
let clipLinks = [];
async function checkClipboard() {
  if (!S.settings.watch_clipboard) return;
  const links = await call("clipboard_links");
  if (!links || !links.length) return;
  clipLinks = links;
  $("#clipText").textContent = links.length === 1 ? `Clipboard có link: ${links[0]}` : `Clipboard có ${links.length} link`;
  $("#clip").hidden = false;
}
$("#clipYes").onclick = () => { $("#clip").hidden = true; addText(clipLinks.join("\n")); };
$("#clipNo").onclick = () => ($("#clip").hidden = true);
window.addEventListener("focus", checkClipboard);

// ---------- job list ----------
const D = { filter: "all", q: "" };
const GROUP = { queued: "active", running: "active", waiting: "active", paused: "active", done: "done", skipped: "done", failed: "failed", cancelled: "failed" };
// hashtags drown the title in the list; the tooltip keeps the full text
const cleanTitle = t => String(t || "").replace(/#[^\s#]+/g, " ").replace(/\s+/g, " ").trim() || t;

function jobNote(j) {
  if (j.note) return j.note;
  if (j.status !== "running") return "";
  if (j.total) return `${fmtBytes(j.done)} / ${fmtBytes(j.total)}${j.speed ? " · " + fmtBytes(j.speed) + "/s" : ""}`;
  return j.done ? fmtBytes(j.done) : "";
}
// Pictures come from the copy on disk (platform links expire), asked for once a card scrolls into view.
const saved = new Map();  // "platform/id" -> data: URI, '' = none
const seen = new IntersectionObserver(es => es.forEach(async e => {
  if (!e.isIntersecting) return;
  const img = e.target, k = img.dataset.k, i = k.indexOf("/"); seen.unobserve(img);
  if (!saved.has(k)) saved.set(k, call("thumb", k.slice(0, i), k.slice(i + 1)).then(u => (typeof u === "string" ? u : ""), () => ""));
  const uri = await saved.get(k);
  if (uri) img.src = uri; else { saved.delete(k); if (img.dataset.url) img.src = img.dataset.url; else img.remove(); }
}), { rootMargin: "300px" });
const watchThumbs = el => { $$("img[data-k]", el).forEach(i => seen.observe(i)); $$(".thumb[data-f]", el).forEach(t => seenRes.observe(t)); };

// Resolution badge: measured from the file once its card scrolls into view.
const sizes = new Map();  // "file|download" -> [w, h], [] = none
function resName(w, h) {
  const p = Math.max(Math.min(w, h), w > h ? Math.round(w * 9 / 16) : 0);  // 1920x800 films count as 1080p
  return p >= 4320 ? "8K" : p >= 2160 ? "4K" : p + "p";
}
const seenRes = new IntersectionObserver(es => es.forEach(async e => {
  if (!e.isIntersecting) return;
  const t = e.target, f = t.dataset.f, k = f + "|" + t.dataset.ver; seenRes.unobserve(t);
  if (!sizes.has(k)) sizes.set(k, call("frame_size", f).then(r => (Array.isArray(r) ? r : []), () => []));
  const [w, h] = await sizes.get(k);
  if (!w) { sizes.delete(k); return; }
  if ($(".res", t)) return;
  const b = document.createElement("b"); b.className = "res"; b.textContent = resName(w, h); b.title = `${w} × ${h}`; t.append(b);
}), { rootMargin: "300px" });

/** Card picture: the platform's first letter stays behind it in case there is no picture. */
function thumbHtml(thumb, label, file, key, ver) {
  const src = key ? `data-k="${esc(key)}" data-url="${esc(thumb)}"` : `src="${esc(thumb)}"`;
  const img = thumb || key ? `<img referrerpolicy="no-referrer" ${src} onload="this.classList.toggle('wide',this.naturalWidth>this.naturalHeight)" onerror="this.remove()">` : "";
  return `<div class="thumb"${file ? ` data-a="view" data-f="${esc(file)}" data-ver="${ver}" title="Bấm để xem ngay trong app"` : ""}><span>${esc(label[0] || "?")}</span>${img}${file ? `<i class="play">${I.play}</i>` : ""}</div>`;
}
const jobState = j => (STATUS[j.status] || j.status) + (j.status === "running" && j.total ? ` ${Math.round(j.pct)}%` : "");

function jobHtml(j) {
  const label = S.labels[j.platform] || j.platform;
  const file = (j.files || [])[0];
  const finished = GROUP[j.status] === "done";
  const acts = [];
  if (ACTIVE.has(j.status)) acts.push(`<button class="ic" data-a="pause" title="Tạm dừng">${I.pause}</button>`, `<button class="ic" data-a="cancel" title="Huỷ">${I.x}</button>`);
  if (["paused", "failed", "cancelled"].includes(j.status)) acts.push(`<button class="ic" data-a="resume" title="${j.status === "paused" ? "Tiếp tục" : "Thử lại"}">${I.again}</button>`);
  const gone = isGone(j);
  if (finished && gone) acts.push(`<button class="ic" data-a="again" title="Tải lại">${I.again}</button>`);
  else if (file) acts.push(`<button class="ic" data-a="open" title="Mở bằng trình phát của máy">${I.play}</button>`, `<button class="ic" data-a="reveal" title="Mở thư mục chứa">${I.folder}</button>`);
  if (finished && j.media_id) acts.push(useBtn(j));
  if (!ACTIVE.has(j.status)) acts.push(`<button class="ic" data-a="remove" title="Xoá khỏi danh sách (không xoá file)">${I.trash}</button>`);
  return `${pick(["dl", String(j.id)])}${thumbHtml(j.thumb, label, gone ? "" : file, finished && j.media_id ? j.platform + "/" + j.media_id : "", j.id)}
  <div class="meta">
    <div class="title" title="${esc(j.title || j.url)}">${esc(cleanTitle(j.title) || j.url)}</div>
    <div class="sub"><span class="tag ${esc(j.platform)}">${esc(label)}</span>${finished && gone ? `<span class="st lost" title="File không còn ở chỗ cũ: ${esc(file)}">Mất file</span>` : `<span class="st ${j.status}">${jobState(j)}</span>`}${projTag(j)}<span class="note">${esc(jobNote(j))}</span></div>
    ${j.status === "failed" ? `<div class="err">${esc(j.hint || "")} ${esc((j.error || "").slice(0, 220))}</div>` : ""}
    ${finished || j.status === "failed" ? "" : `<div class="bar"><i style="width:${j.pct}%"></i></div>`}
  </div>
  <div class="acts">${acts.join("")}</div>`;
}

const jobEls = new Map();
/** Draws one job; returns true when the list has to be laid out again. */
function renderJob(j) {
  const sig = JSON.stringify([j.status, j.title, j.thumb, j.files, j.error, j.hint, j.project, isGone(j), capIn(j), usedAt(j)]);
  let el = jobEls.get(j.id);
  if (el && el._sig === sig) {  // only the progress moved: keep the picture and the buttons in place
    if (!isGone(j) || GROUP[j.status] !== "done") $(".st", el).textContent = jobState(j);
    $(".note", el).textContent = jobNote(j);
    const bar = $(".bar i", el); if (bar) bar.style.width = j.pct + "%";
    return false;
  }
  if (!el) { el = document.createElement("div"); el.id = "job-" + j.id; jobEls.set(j.id, el); }
  el._sig = sig; el.className = "job " + j.status + (usedAt(j) ? " isused" : ""); el.innerHTML = jobHtml(j); watchThumbs(el);
  return true;
}

function dayName(ts) {
  const d = new Date(ts * 1000), t = new Date(); d.setHours(0, 0, 0, 0); t.setHours(0, 0, 0, 0);
  const n = Math.round((t - d) / 864e5);
  return n <= 0 ? "Hôm nay" : n === 1 ? "Hôm qua" : d.toLocaleDateString(Lang.locale, { weekday: "long", day: "2-digit", month: "2-digit", year: "numeric" });
}

/** One heading per day in front of that day's cards. */
function byDay(items, time, node, unit = "video") {
  const nodes = []; let day = null, head = null, count = 0;
  for (const x of items) {
    const d = dayName(time(x));
    if (d !== day) {
      day = d; count = 0; head = document.createElement("div"); head.className = "dayh";
      head.innerHTML = `<b></b><span></span>`; head.firstChild.textContent = d; nodes.push(head);
    }
    head.lastChild.textContent = `${++count} ${unit}`;
    nodes.push(node(x));
  }
  return nodes;
}

/** Filter, newest first, one heading per day. */
function layoutJobs() {
  const all = [...S.jobs.values()], q = D.q.trim().toLowerCase();
  const here = all.filter(j => inProject("dl", j)); drawUseF("dl", here);
  const mine = here.filter(j => inUse("dl", j)), n = { all: mine.length, active: 0, done: 0, failed: 0, gone: 0 };
  mine.forEach(j => { n[GROUP[j.status] || "active"]++; if (GROUP[j.status] === "done" && isGone(j)) n.gone++; });
  if (D.filter === "gone" && !n.gone) D.filter = "all";
  $("#dlFilter [data-v=gone]").hidden = !n.gone;
  $$("#dlFilter button").forEach(b => { b.classList.toggle("on", b.dataset.v === D.filter); $("em", b).textContent = n[b.dataset.v]; });
  const show = mine.filter(j => (D.filter === "all" || (D.filter === "gone" ? GROUP[j.status] === "done" && isGone(j) : (GROUP[j.status] || "active") === D.filter))
    && (!q || `${j.title} ${j.url} ${S.labels[j.platform] || j.platform} ${j.project || ""}`.toLowerCase().includes(q))).sort((x, y) => y.id - x.id);
  $("#jobs").replaceChildren(...byDay(show, j => j.created, j => jobEls.get(j.id)));
  const busy = all.filter(j => ACTIVE.has(j.status)).length;
  $("#badge").hidden = !busy; $("#badge").textContent = busy;
  $("#btnPauseAll").hidden = !busy;
  $("#btnResumeAll").hidden = !all.some(j => j.status === "paused" || j.status === "failed");
  $("#btnClear").hidden = !all.some(j => GROUP[j.status] !== "active");
  $("#empty").hidden = show.length > 0;
  $("#empty").innerHTML = all.length ? `${I.search}<b>Không có video nào khớp bộ lọc</b><span>Thử chọn “Tất cả” hoặc xoá ô tìm kiếm.</span>`
    : `${I.down}<b>Chưa có video nào</b><span>Dán link ở trên để bắt đầu. Hỗ trợ Douyin, TikTok, YouTube, Instagram, Facebook, X, Bilibili…</span>`;
  if (curTab() === "dl") pruneSel("dl");
}

// how a list looks (kind + size), remembered separately for the download list and the history
const LOOK = { dl: "#jobs", hist: "#hist" };
function setLook(k, view, size, save) {
  view = ["grid", "list", "compact"].includes(view) ? view : "grid"; size = ["s", "m", "l"].includes(size) ? size : "m";
  const box = $(LOOK[k]); box.dataset.view = view; box.dataset.size = size;
  $$(`#${k}View button`).forEach(b => b.classList.toggle("on", b.dataset.v === view));
  $$(`#${k}Size button`).forEach(b => b.classList.toggle("on", b.dataset.v === size));
  if (save) call("save_settings", { [k + "_view"]: view, [k + "_size"]: size }).then(r => (S.settings = r.settings));
}
for (const k in LOOK) {
  $$(`#${k}View button`).forEach(b => b.onclick = () => setLook(k, b.dataset.v, $(LOOK[k]).dataset.size, true));
  $$(`#${k}Size button`).forEach(b => b.onclick = () => setLook(k, $(LOOK[k]).dataset.view, b.dataset.v, true));
}
$$("#dlFilter button").forEach(b => b.onclick = () => { D.filter = b.dataset.v; layoutJobs(); });
$("#dlQ").addEventListener("input", () => { D.q = $("#dlQ").value; layoutJobs(); });

$("#jobs").addEventListener("click", e => {
  const b = e.target.closest("[data-a]"); if (!b) return;
  const id = +b.closest(".job").id.slice(4); const j = S.jobs.get(id); const a = b.dataset.a;
  if (a === "view") GROUP[j.status] === "done" ? openView("dl", String(id)) : openFile(j.files[0]);
  else if (a === "open") openFile(j.files[0]);
  else if (a === "use") toggleUsed({ id }, j);
  else if (a === "again") call("redownload_many", [{ id }]).then(n => { toast(n ? "Đã thêm vào hàng đợi" : "Video này đang có trong hàng đợi"); kick(); });
  else if (a === "reveal") call("reveal", j.files[0]);
  else if (a === "remove") call("remove", id).then(r => { toastUndo("Đã chuyển vào Thùng rác, file vẫn còn.", r.ids); kick(); });
  else call(a, id).then(kick);
});

function applyChanges(r) {
  let dirty = !S.rev;
  for (const id of r.removed || []) { S.jobs.delete(id); jobEls.get(id)?.remove(); jobEls.delete(id); dirty = true; }
  for (const j of r.jobs || []) { S.jobs.set(j.id, j); dirty = renderJob(j) || dirty; }
  S.rev = r.rev;
  if (dirty) layoutJobs();
  if (dirty && (r.jobs || []).some(j => GROUP[j.status] === "done")) { checkGone(); loadProjects(); drawDisk(); }
}

// poll fast while something is moving, slowly otherwise
let pollTimer = null;
async function poll() {
  clearTimeout(pollTimer);
  try { applyChanges(await call("poll", S.rev)); } catch (e) { /* app closing */ }
  const busy = [...S.jobs.values()].some(j => ACTIVE.has(j.status));
  pollTimer = setTimeout(poll, busy ? 400 : 2000);
}
const kick = () => setTimeout(poll, 50);

$("#btnPauseAll").onclick = () => call("pause_all").then(kick);
$("#btnResumeAll").onclick = () => call("resume_all").then(kick);
$("#btnClear").onclick = () => call("clear_finished").then(r => { toastUndo(`Đã chuyển ${r.ids.length} mục vào Thùng rác, file vẫn còn.`, r.ids); kick(); });
$("#btnOpenDir").onclick = () => call("open_folder");

// ---------- projects, lost files, many videos at once ----------
S.gone = new Set();  // files that are no longer where they were saved
const PF = { dl: "*", hist: "*" };  // project filter: "*" all, "" none, or a name
const Sel = { dl: new Set(), hist: new Set(), last: null };
const curTab = () => ($("#tab-hist").classList.contains("active") ? "hist" : $("#tab-dl").classList.contains("active") ? "dl" : "");
const isGone = x => { const f = (x.files || [])[0]; return !!f && S.gone.has(f); };
const inProject = (k, x) => PF[k] === "*" || (x.project || "") === PF[k];
S.cap = {};  // file -> CapCut projects that use it
const capIn = x => [...new Set((x.files || []).flatMap(f => S.cap[f] || []))];
const capTag = x => { const n = capIn(x); return n.length ? `<span class="tag ctag" title="Đang dùng trong dự án CapCut: ${esc(n.join(", "))}. Chuyển hoặc xoá file sẽ làm CapCut mất media.">${I.film}CapCut</span>` : ""; };
S.used = {};  // "platform/id" -> when it was marked as used (by hand only)
const UF = { dl: "*", hist: "*" }, USE = { "*": "Mọi tình trạng", new: "Chưa dùng", cap: "Đang trong CapCut", used: "Đã dùng" };
const usedAt = x => (x.media_id && S.used[x.platform + "/" + x.media_id]) || 0;
const useOf = x => (usedAt(x) ? "used" : capIn(x).length ? "cap" : "new");
const inUse = (k, x) => UF[k] === "*" || useOf(x) === UF[k];
const usedTag = x => (usedAt(x) ? `<span class="tag utag" title="Đánh dấu ngày ${new Date(usedAt(x) * 1000).toLocaleDateString(Lang.locale)}">${I.check}Đã dùng</span>` : "");
const useBtn = x => `<button class="ic${usedAt(x) ? " on" : ""}" data-a="use" title="${usedAt(x) ? "Bỏ đánh dấu Đã dùng" : "Đánh dấu Đã dùng"}">${I.check}</button>`;
function drawUseF(k, rows) {
  const n = { "*": rows.length, new: 0, cap: 0, used: 0 }; rows.forEach(x => n[useOf(x)]++);
  const el = $(`#${k}UseF`), html = Object.keys(USE).map(v => `<option value="${v}">${USE[v]} (${n[v]})</option>`).join("");
  if (el._html !== html) { el._html = html; el.innerHTML = html; }  // untouched while nothing changed: it may be open
  el.value = UF[k];
}
for (const k of ["dl", "hist"]) $(`#${k}UseF`).onchange = e => { UF[k] = e.target.value; k === "dl" ? layoutJobs() : renderHistory(); };
function setUsed(used) {
  if (!used || used.error || JSON.stringify(used) === JSON.stringify(S.used)) return;
  S.used = used; S.jobs.forEach(renderJob); layoutJobs();
  if (curTab() === "hist") renderHistory();
  if (V.rows.length) renderGrid();
}
async function toggleUsed(item, x) {
  const on = !usedAt(x), r = await call("mark_used", [item], on);
  if (!r.n) return toast("Chưa đánh dấu được video này.");
  setUsed(r.used); toast(on ? "Đã đánh dấu Đã dùng" : "Đã bỏ đánh dấu");
}
const projTag = x => usedTag(x) + (x.project ? `<span class="tag ptag" title="Dự án: ${esc(x.project)}">${I.folder}${esc(x.project)}</span>` : "") + capTag(x);
const pick = k => `<label class="pick" title="Chọn (giữ Shift để chọn cả đoạn)"><input type="checkbox"${Sel[k[0]].has(k[1]) ? " checked" : ""}></label>`;

// rename: the pencil next to the project filter, for the project picked there
const RN = { old: "", sure: "" };
function drawRen(k) { $(`#${k}Ren`).hidden = PF[k] === "*" || !PF[k]; }
function renSay(text, warn) { $("#rnMsg").textContent = text; $("#rnMsg").classList.toggle("warn-text", !!warn); }
function renReset() { RN.sure = ""; $("#rnYes").textContent = "Đổi tên"; renSay("Thư mục trên máy cũng được đổi tên theo, video vẫn ở trong đó."); }
for (const k of ["dl", "hist"]) $(`#${k}Ren`).onclick = () => {
  RN.old = PF[k]; $("#rnOld").textContent = RN.old; $("#rnNew").value = RN.old; renReset();
  $("#rnModal").hidden = false; $("#rnNew").focus(); $("#rnNew").select();
};
$("#rnNo").onclick = () => ($("#rnModal").hidden = true);
$("#rnNew").addEventListener("input", renReset);
$("#rnForm").onsubmit = async e => {
  e.preventDefault(); const b = $("#rnYes"), name = $("#rnNew").value.trim(); if (b.disabled) return;
  b.disabled = true; let r;
  try { r = await call("rename_project", RN.old, name, !!name && RN.sure === name); } catch (x) { r = { error: String(x) }; }
  b.disabled = false;
  if (r.error) return renSay(r.error, true);
  if (r.linked) {
    RN.sure = name; b.textContent = "Vẫn đổi tên";
    return renSay(`${r.linked} file đang dùng trong dự án CapCut “${r.in.slice(0, 3).join("”, “")}”${r.in.length > 3 ? ` và ${r.in.length - 3} dự án khác` : ""}. Đổi tên thì CapCut sẽ báo mất media ở các dự án đó.`, true);
  }
  $("#rnModal").hidden = true;
  for (const k of ["dl", "hist"]) if (PF[k] === RN.old) PF[k] = r.name;
  S.settings = r.settings; $("#dlProject").value = r.settings.dl_project || "";
  await poll(); await loadHistory(); await loadProjects(); layoutJobs(); renderHistory(); checkGone();
  toast(`Đã đổi tên thành “${r.name}”`);
};
async function loadProjects() {
  const names = await call("projects"); if (!Array.isArray(names)) return;
  $("#projList").innerHTML = names.map(n => `<option value="${esc(n)}">`).join("");
  for (const k of ["dl", "hist"]) {
    const el = $(`#${k}ProjF`);
    if (PF[k] !== "*" && PF[k] && !names.includes(PF[k])) PF[k] = "*";
    if (!names.length) PF[k] = "*";
    el.hidden = !names.length;
    el.innerHTML = `<option value="*">Mọi dự án</option><option value="">Chưa có dự án</option>` + names.map(n => `<option value="${esc("=" + n)}">${esc(n)}</option>`).join("");
    el.value = PF[k] === "*" || !PF[k] ? PF[k] : "=" + PF[k]; drawRen(k);
  }
}
for (const k of ["dl", "hist"]) $(`#${k}ProjF`).onchange = e => { PF[k] = e.target.value.replace(/^=/, ""); drawRen(k); k === "dl" ? layoutJobs() : renderHistory(); };
$("#dlProject").addEventListener("change", e => call("save_settings", { dl_project: e.target.value.trim() }).then(r => (S.settings = r.settings)));

/** Look again which files are gone; redraws only when that changed. */
async function checkGone() {
  checkCap();
  const paths = new Set();
  for (const x of [...S.jobs.values(), ...H.rows]) if ((x.files || [])[0]) paths.add(x.files[0]);
  const gone = paths.size ? await call("missing", [...paths]) : [];
  if (!Array.isArray(gone) || (gone.length === S.gone.size && gone.every(p => S.gone.has(p)))) return;
  S.gone = new Set(gone);
  S.jobs.forEach(renderJob); layoutJobs(); if (curTab() === "hist") renderHistory();
}
/** Look again which videos CapCut projects use; redraws only when that changed. */
async function checkCap() {
  const paths = new Set([...S.jobs.values(), ...H.rows].flatMap(x => x.files || []));
  const used = paths.size ? await call("capcut_used", [...paths]) : {};
  if (!used || used.error || JSON.stringify(used) === JSON.stringify(S.cap)) return;
  S.cap = used; S.jobs.forEach(renderJob); layoutJobs(); if (curTab() === "hist") renderHistory();
}
window.addEventListener("focus", checkGone);
window.addEventListener("focus", () => drawDisk());
async function openFile(path) {
  if (await call("open_file", path) === false) { toast("File không còn ở chỗ cũ. Bấm nút Tải lại trên video.", 4000); checkGone(); }
}

const cards = k => $$(k === "dl" ? "#jobs .job" : "#hist .job");
const keyOf = el => el._h ? el._h.platform + "/" + el._h.media_id : el.id.slice(4);
function selItems(k) {
  return [...Sel[k]].map(x => { const i = x.indexOf("/"); return k === "dl" ? { id: +x } : { p: x.slice(0, i), m: x.slice(i + 1) }; });
}
function drawSel() {
  const k = curTab(), n = k ? Sel[k].size : 0;
  $("#selBar").hidden = !n; document.body.classList.toggle("selecting", n > 0);
  if (!k) return;
  cards(k).forEach(el => { const on = Sel[k].has(keyOf(el)); el.classList.toggle("sel", on); const c = $(".pick input", el); if (c) c.checked = on; });
  $("#selN").textContent = `Đã chọn ${n} video`;
  const off = n > 0 && [...Sel[k]].every(x => (k === "dl" ? S.jobs.has(+x) && usedAt(S.jobs.get(+x)) : S.used[x]));
  $("#selUse").textContent = off ? "Bỏ đánh dấu Đã dùng" : "Đã dùng"; $("#selUse").dataset.off = off ? "1" : "";
  $("#selDel").textContent = k === "dl" ? "Xoá khỏi danh sách" : "Xoá khỏi lịch sử";
}
/** Selected videos that are filtered away or gone from the list must not be acted on unseen. */
function pruneSel(k) {
  const vis = new Set(cards(k).map(keyOf));
  for (const x of [...Sel[k]]) if (!vis.has(x)) Sel[k].delete(x);
  drawSel();
}
for (const [k, box] of [["dl", "#jobs"], ["hist", "#hist"]]) $(box).addEventListener("click", e => {
  const p = e.target.closest(".pick"); if (!p) return;
  e.preventDefault(); e.stopImmediatePropagation();
  const list = cards(k), el = p.closest(".job"), key = keyOf(el), on = !Sel[k].has(key);
  const from = e.shiftKey ? list.findIndex(x => keyOf(x) === Sel.last) : -1, to = list.indexOf(el);
  for (const x of from < 0 ? [el] : list.slice(Math.min(from, to), Math.max(from, to) + 1)) on ? Sel[k].add(keyOf(x)) : Sel[k].delete(keyOf(x));
  Sel.last = key;
  setTimeout(drawSel);  // after the browser has finished with the checkbox
});
$("#selAll").onclick = () => { const k = curTab(); cards(k).forEach(el => Sel[k].add(keyOf(el))); drawSel(); };
const clearSel = () => { Sel.dl.clear(); Sel.hist.clear(); drawSel(); };
$("#selNone").onclick = clearSel;
document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("#selBar").hidden && !$$(".modal").some(m => !m.hidden)) clearSel(); });

async function bulk(btn, label, work) {
  const text = btn.textContent; $$("#selBar button").forEach(b => (b.disabled = true)); btn.textContent = label;
  try { await work(selItems(curTab())); }
  catch (e) { toast("Không làm được: " + e, 5000); }
  $$("#selBar button").forEach(b => (b.disabled = false)); btn.textContent = text;
  await poll(); await loadProjects(); if (curTab() === "hist") await loadHistory();
  drawSel(); checkGone();
}
/** Moving files that CapCut uses needs a second press on the same button, for the same videos and name. */
let sureFor = "";
const LINKED = [$("#selMove"), $("#selCap"), $("#selFile")];
for (const b of LINKED) b.dataset.text = b.textContent;
const sureKey = (what, items, name) => JSON.stringify([what, items, name]);
function askLinked(btn, r, key, del) {
  sureFor = key; const text = btn.dataset.text;
  const some = r.in.slice(0, 3).join("”, “") + (r.in.length > 3 ? `” và ${r.in.length - 3} dự án khác` : "”");
  toast(`${r.linked} file đang dùng trong dự án CapCut “${some}. ` + (del ? "Xoá file thì CapCut sẽ báo mất media. Bấm lần nữa nếu vẫn muốn xoá." : "Chuyển thư mục thì CapCut sẽ báo mất media. Bấm lần nữa nếu vẫn muốn chuyển."), 9000);
  setTimeout(() => { btn.textContent = del ? "Vẫn xoá?" : "Vẫn chuyển?"; });
  clearTimeout(askLinked._t);
  askLinked._t = setTimeout(() => { sureFor = ""; btn.textContent = text; }, 9000);
}
function unask(btn) { clearTimeout(askLinked._t); sureFor = ""; if (btn.dataset.text) btn.textContent = btn.dataset.text; }
$("#selMove").onclick = e => {
  const name = $("#selProj").value.trim();
  if (!name && $("#selMove").dataset.none !== "1") {
    $("#selMove").dataset.none = "1"; $("#selProj").focus();
    setTimeout(() => delete $("#selMove").dataset.none, 5000);
    return toast("Nhập tên dự án. Để trống và bấm lần nữa: bỏ khỏi dự án.", 5000);
  }
  delete $("#selMove").dataset.none;
  const key = sureKey("move", selItems(curTab()), name), sure = sureFor === key; LINKED.forEach(unask);
  bulk(e.target, "Đang chuyển…", async items => {
    const r = await call("assign_project", items, name, sure); if (r.error) throw r.error;
    if (r.linked) return askLinked(e.target, r, key);
    const bits = r.moved ? [`Đã chuyển ${r.moved} video ${r.project ? `vào “${r.project}”` : "ra khỏi dự án"}`] : [];
    if (r.missing) bits.push(`${r.missing} video mất file, chỉ ghi tên dự án`);
    if (r.busy) bits.push(`${r.busy} video đang tải, chưa chuyển`);
    if (r.locked) bits.push(`${r.locked} video đang mở ở nơi khác hoặc không ghi được, chưa chuyển`);
    toast(bits.join(" · "), bits.length > 1 ? 7000 : 3000);
    if (!r.busy && !r.locked) clearSel();
  });
};
$("#btnMkProj").onclick = async () => {
  const name = $("#dlProject").value.trim();
  if (!name) { $("#dlProject").focus(); return toast("Nhập tên ở ô Dự án rồi bấm lại.", 3500); }
  const r = await call("create_project", name); if (r.error) return toast(r.error, 5000);
  $("#dlProject").value = r.name; S.settings = (await call("save_settings", { dl_project: r.name })).settings;
  await loadProjects(); toast(r.new ? `Đã tạo thư mục “${r.name}”. Video tải tiếp theo sẽ vào đây.` : `Thư mục “${r.name}” đã có sẵn. Video tải tiếp theo sẽ vào đây.`, 4000);
};
$("#selCap").onclick = e => {
 const name = $("#selProj").value.trim(), key = sureKey("cap", selItems(curTab()), name), sure = sureFor === key;
 LINKED.forEach(unask);
 bulk(e.target, "Đang tạo…", async items => {
  const r = await call("to_capcut", items, name, sure); if (r.error) throw r.error;
  if (r.linked) return askLinked(e.target, r, key);
  const bits = [`Đã tạo dự án CapCut “${r.name}” với ${r.clips} clip`];
  if (r.skipped) bits.push(`bỏ qua ${r.skipped} file bị mất hoặc không đọc được`);
  if (r.not_moved) bits.push(`${r.not_moved} video chưa chuyển được thư mục`);
  bits.push(r.running ? "về màn hình chính của CapCut để thấy dự án" : r.opened ? "đang mở CapCut" : "mở CapCut để thấy dự án");
  toast(bits.join(" · "), 8000); clearSel();
 });
};
$("#selUse").onclick = e => {
  const on = !e.target.dataset.off;
  bulk(e.target, "Đang lưu…", async items => {
    const r = await call("mark_used", items, on); if (r.error) throw r.error;
    clearSel(); setUsed(r.used);
    toast((on ? `Đã đánh dấu ${r.n} video là Đã dùng` : `Đã bỏ đánh dấu ${r.n} video`) + (r.skipped ? ` · ${r.skipped} video chưa tải xong, bỏ qua` : ""), 3500);
  });
};
$("#selCopy").onclick = async e => {
  const btn = e.target;
  const dest = S.native ? await call("pick_folder", S.settings.out_dir) : prompt("Chép vào thư mục nào? Nhập đường dẫn đầy đủ:", S.settings.out_dir);
  if (!dest) return;
  bulk(btn, "Đang chép…", async items => {
    const r = await call("copy_files", items, dest); if (r.error) throw r.error;
    const bits = [`Đã chép ${r.copied} video`];
    if (r.missing) bits.push(`${r.missing} video mất file`);
    if (r.failed) bits.push(`${r.failed} video chép lỗi`);
    toast(bits.join(" · "), 4000);
    if (!r.failed) clearSel();
  });
};
$("#selAgain").onclick = e => bulk(e.target, "Đang thêm…", async items => {
  const n = await call("redownload_many", items); if (typeof n !== "number") throw n.error;
  toast(n ? `Đã thêm ${n} video vào hàng đợi` : "Các video này đang có trong hàng đợi"); clearSel();
});
$("#selDel").onclick = e => {
  bulk(e.target, "Đang xoá…", async items => {
    const r = await call("remove_many", items); clearSel();
    toastUndo(`Đã chuyển ${r.ids.length} mục vào Thùng rác, file vẫn còn.`, r.ids);
  });
};
function saidDeleted(r) {
  const bits = r.ids.length ? [`Đã chuyển ${r.ids.length} video và file vào Thùng rác`] : [];
  if (r.busy) bits.push(`${r.busy} video đang tải, chưa xoá`);
  if (r.locked) bits.push(`${r.locked} video đang mở ở nơi khác, chưa xoá`);
  toastUndo(bits.join(" · "), r.ids);
}
$("#selFile").onclick = e => {
  const key = sureKey("del", selItems(curTab()), ""), sure = sureFor === key; LINKED.forEach(unask);
  bulk(e.target, "Đang xoá…", async items => {
    const r = await call("delete_videos", items, sure); if (r.error) throw r.error;
    if (r.linked) return askLinked(e.target, r, key, true);
    if (!r.busy && !r.locked) clearSel();
    saidDeleted(r);
  });
};

// ---------- built-in player ----------
const P = { list: [], at: 0, k: "", req: 0, noHevc: false };
/** Every file of the cards on screen, in their order (an album gives one step per picture). */
function viewList(k) {
  return cards(k).flatMap(el => {
    const x = k === "dl" ? S.jobs.get(+el.id.slice(4)) : el._h;
    if (!x || isGone(x) || (k === "dl" && GROUP[x.status] !== "done")) return [];
    const item = k === "dl" ? { id: x.id } : { p: x.platform, m: x.media_id };
    return (x.files || []).map((f, i) => ({ item, x, i, f, key: keyOf(el), n: x.files.length }));
  });
}
function openView(k, key) {
  P.k = k; P.list = viewList(k); P.at = P.list.findIndex(v => v.key === key);
  if (P.at < 0) return;
  $("#pModal").hidden = false; showView();
}
/** Lets go of the file, so that it can be moved or deleted. */
function dropMedia() { const m = $("#pStage video, #pStage audio"); if (m) { m.pause(); m.removeAttribute("src"); m.load(); } }
function closeView() {
  P.req++; dropMedia(); if (P.noHevc) call("play_stop"); $("#pStage").innerHTML = ""; $("#pModal").hidden = true;
  const v = P.list[P.at]; if (v) cards(P.k).find(el => keyOf(el) === v.key)?.scrollIntoView({ block: "nearest" });
}
function drawPick() {
  const on = Sel[P.k].has(P.list[P.at].key);
  $("#pPick").textContent = on ? "Đã chọn" : "Chọn video này"; $("#pPick").classList.toggle("on", on);
}
function drawTags() {
  const v = P.list[P.at];
  $("#pTags").innerHTML = `<span class="tag ${esc(v.x.platform)}">${esc(S.labels[v.x.platform] || v.x.platform)}</span> ${projTag(v.x)}${v.n > 1 ? ` <span class="tag">${v.i + 1}/${v.n}</span>` : ""}`;
  $("#pUse").hidden = !v.x.media_id; $("#pUse").textContent = usedAt(v.x) ? "Bỏ đánh dấu Đã dùng" : "Đánh dấu Đã dùng";
}
async function useView() {
  const v = P.list[P.at]; if (!v.x.media_id) return;
  await toggleUsed(v.item, v.x); if (!$("#pModal").hidden) drawTags();
}
async function showView(mode) {
  const v = P.list[P.at], req = ++P.req, stage = $("#pStage");
  dropMedia();
  $("#pPos").textContent = `${P.at + 1} / ${P.list.length}`;
  $("#pTitle").textContent = cleanTitle(v.x.title) || v.x.url; $("#pTitle").title = v.x.title || "";
  drawTags();
  $("#pPrev").disabled = P.at === 0; $("#pNext").disabled = P.at === P.list.length - 1;
  drawPick();
  mode = mode || (P.noHevc ? "auto" : "raw");
  stage.innerHTML = `<div class="pmsg">Đang mở…</div>`;
  let r; try { r = await call("play", v.item, v.i, mode); } catch (e) { r = { error: String(e) }; }
  if (req !== P.req) return;  // moved on meanwhile
  const fail = msg => { stage.innerHTML = `<div class="pmsg">${esc(msg)}<br><span class="muted">Bấm “Mở bằng trình phát khác” để xem.</span></div>`; };
  if (!r.ok) { if (r.gone) checkGone(); return fail(r.error || "Không mở được video."); }
  if (/\.(jpe?g|png|webp)$/i.test(v.f)) { stage.innerHTML = `<img src="${esc(r.src)}">`; return; }
  const audio = /\.(mp3|m4a|aac|opus|ogg)$/i.test(v.f), m = document.createElement(audio ? "audio" : "video");
  setMedia(m); m.loop = !r.live;
  // H.265 shows as an error or as sound without a picture: play a converted copy instead
  const bad = () => {
    if (req !== P.req) return;
    if (r.copy || audio) return fail("App không phát được video này.");
    P.noHevc = true; showView("copy");
  };
  m.onerror = bad;
  m.onloadedmetadata = () => {
    if (!audio && !m.videoWidth) return bad();
    r.live ? swapWhenDone(m, v, req) : (shortNote(r, m), nextReady(req));
  };
  stage.replaceChildren(...(audio ? [Object.assign(document.createElement("div"), { className: "pmsg", textContent: "♪" }), m] : [m]));
  m.src = r.src; m.play().catch(() => {});
}
let volTimer;
function setMedia(m) {
  m.controls = true; m.loop = true; m.playsInline = true;
  m.volume = Math.min(1, Math.max(0, +(S.settings.view_volume ?? 1))); m.muted = !!S.settings.view_muted;
  m.onvolumechange = () => {
    S.settings.view_volume = m.volume; S.settings.view_muted = m.muted; clearTimeout(volTimer);
    volTimer = setTimeout(() => call("save_settings", { view_volume: m.volume, view_muted: m.muted }), 600);
  };
}
function shortNote(r, m) { if (r.copy && m.duration > 299) toast("Bản xem trong app chỉ có 5 phút đầu. Mở bằng trình phát khác để xem hết.", 4000); }
/** The video plays while it is being converted; once complete, carry on in the finished copy (seeking, looping). */
async function swapWhenDone(m, v, req) {
  const r = await call("play", v.item, v.i, "wait");
  if (req !== P.req || !r.ok) return;
  const full = document.createElement("video"); setMedia(full); full.preload = "auto";
  full.onloadedmetadata = () => { full.currentTime = m.ended ? 0 : m.currentTime; };
  full.onseeked = () => {
    full.onseeked = null; if (req !== P.req) return full.removeAttribute("src");
    const go = !m.paused || m.ended;
    m.replaceWith(full); m.pause(); m.removeAttribute("src"); m.load();
    if (go) full.play().catch(() => {});
    shortNote(r, full); nextReady(req);
  };
  full.src = r.src;
}
/** Converts the following video ahead of time, so that → does not have to wait. */
function nextReady(req) {
  const v = P.list[P.at + 1];
  if (v && P.noHevc && req === P.req) call("play", v.item, v.i, "prepare").catch(() => {});
}
function stepView(d) { const n = P.at + d; if (n >= 0 && n < P.list.length) { P.at = n; showView(); } }
function pickView() {
  const s = Sel[P.k], key = P.list[P.at].key; s.has(key) ? s.delete(key) : s.add(key);
  Sel.last = key; drawSel(); drawPick();
}
$("#pClose").onclick = closeView; $("#pPrev").onclick = () => stepView(-1); $("#pNext").onclick = () => stepView(1); $("#pPick").onclick = pickView; $("#pUse").onclick = useView;
$("#pOpen").onclick = () => { $("#pStage video, #pStage audio")?.pause(); openFile(P.list[P.at].f); };
$("#pReveal").onclick = () => call("reveal", P.list[P.at].f);
/** Deletes the video being watched and carries on with the next one. */
async function delView() {
  const v = P.list[P.at], b = $("#pDel"); if (b.disabled) return;
  b.disabled = true; const sure = b.dataset.sure === v.key; delete b.dataset.sure;
  P.req++; dropMedia(); $("#pStage").innerHTML = `<div class="pmsg">Đang xoá…</div>`;
  let r;
  try {
    if (P.noHevc) await call("play_stop");
    for (let i = 0; i < 4; i++) {  // the player needs a moment to let go of the file
      r = await call("delete_videos", [v.item], sure);
      if (!r.locked) break;
      await new Promise(ok => setTimeout(ok, 350));
    }
  } catch (e) { r = { error: String(e) }; }
  b.disabled = false;
  if (r.linked) {
    b.dataset.sure = v.key; showView();
    return toast(`Video này đang dùng trong dự án CapCut “${r.in.slice(0, 3).join("”, “")}”. Xoá file thì CapCut sẽ báo mất media. Bấm lần nữa nếu vẫn muốn xoá.`, 9000);
  }
  if (r.error || !r.ids.length) { showView(); return r.error ? toast("Không làm được: " + r.error, 5000) : saidDeleted(r); }
  saidDeleted(r); Sel[P.k].delete(v.key);
  const same = x => x.key === v.key || (v.x.media_id && x.x.platform === v.x.platform && x.x.media_id === v.x.media_id);
  const next = P.list.slice(P.at).find(x => !same(x)); P.list = P.list.filter(x => !same(x));
  P.at = next ? P.list.indexOf(next) : P.list.length - 1;
  P.list.length ? showView() : closeView();
  await poll(); if (P.k === "hist") await loadHistory(); drawSel();
}
$("#pDel").onclick = delView;
$("#pStage").onclick = e => { if (e.target.id === "pStage") closeView(); };
document.addEventListener("keydown", e => {  // before the player's own keys, which would seek or press a focused button
  if ($("#pModal").hidden || e.ctrlKey || e.altKey || e.metaKey) return;
  const m = $("#pStage video, #pStage audio"), k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  const seek = d => m && (m.currentTime = Math.max(0, Math.min((m.duration || 0) - .1, m.currentTime + d)));
  const act = { Escape: closeView, ArrowLeft: () => (e.shiftKey ? seek(-5) : stepView(-1)), ArrowRight: () => (e.shiftKey ? seek(5) : stepView(1)),
    " ": () => m && (m.paused ? m.play() : m.pause()), s: () => !e.repeat && pickView(), d: () => !e.repeat && useView(), Delete: () => !e.repeat && delView(), m: () => m && (m.muted = !m.muted) }[k];
  if (!act) return;
  e.preventDefault(); e.stopImmediatePropagation(); act();
}, true);

// ---------- history ----------
const H = { rows: [], plat: "", gone: false };
let histTimer;
$("#histQ").addEventListener("input", () => { clearTimeout(histTimer); histTimer = setTimeout(loadHistory, 250); });
$("#histOpenDir").onclick = () => call("open_folder");
async function loadHistory() {
  const q = $("#histQ").value, rows = await call("history", q);
  if (q !== $("#histQ").value) return;  // a newer search is on its way
  H.rows = rows; renderHistory();
}
function histCard(h) {
  const label = S.labels[h.platform] || h.platform, gone = isGone(h), file = gone ? "" : h.files[0], el = document.createElement("div");
  const at = new Date(h.finished * 1000);
  el.className = "job done" + (usedAt(h) ? " isused" : ""); el._h = h;
  el.innerHTML = `${pick(["hist", h.platform + "/" + h.media_id])}${thumbHtml(h.thumb, label, file, h.platform + "/" + h.media_id, h.finished)}
    <div class="meta"><div class="title" title="${esc(h.title || h.url)}">${esc(cleanTitle(h.title) || h.url)}</div>
      <div class="sub"><span class="tag ${esc(h.platform)}">${esc(label)}</span>
      <span title="${esc(at.toLocaleString(Lang.locale))}">${at.toLocaleTimeString(Lang.locale, { hour: "2-digit", minute: "2-digit" })}</span>${gone ? `<span class="st lost" title="File không còn ở chỗ cũ: ${esc(h.files[0])}">Mất file</span>` : ""}${projTag(h)}<span class="note url">${esc(h.url)}</span></div></div>
    <div class="acts">
      ${file ? `<button class="ic" data-a="open" title="Mở bằng trình phát của máy">${I.play}</button><button class="ic" data-a="reveal" title="Mở thư mục chứa">${I.folder}</button>` : ""}
      ${useBtn(h)}
      <button class="ic" data-a="again" title="Tải lại">${I.again}</button>
      <button class="ic" data-a="del" title="Xoá khỏi lịch sử (không xoá file)">${I.trash}</button>
    </div>`;
  watchThumbs(el);
  return el;
}
function renderHistory() {
  const here = H.rows.filter(h => inProject("hist", h)); drawUseF("hist", here);
  const mine = here.filter(h => inUse("hist", h)), lost = mine.filter(isGone).length;
  const n = {}; mine.forEach(h => (n[h.platform] = (n[h.platform] || 0) + 1));
  if (!lost) H.gone = false;
  if (!n[H.plat]) H.plat = "";
  const chip = (v, name, k) => `<button data-v="${esc(v)}" class="${(v === "gone:" ? H.gone : !H.gone && v === H.plat) ? "on" : ""}">${esc(name)} <em>${k}</em></button>`;
  $("#histPlat").innerHTML = chip("", "Tất cả", mine.length)
    + Object.keys(n).sort((a, b) => n[b] - n[a]).map(p => chip(p, S.labels[p] || p, n[p])).join("") + (lost ? chip("gone:", "Mất file", lost) : "");
  const show = mine.filter(h => (H.gone ? isGone(h) : !H.plat || h.platform === H.plat));
  $("#hist").replaceChildren(...byDay(show, h => h.finished, histCard));
  $("#histCount").textContent = H.rows.length >= 2000 ? "Đang hiện 2.000 video mới nhất" : "";
  $("#histEmpty").hidden = show.length > 0;
  $("#histEmpty").textContent = $("#histQ").value.trim() || H.rows.length ? "Không tìm thấy video nào." : "Chưa có lịch sử.";
  if (curTab() === "hist") pruneSel("hist");
}
$("#histPlat").addEventListener("click", e => { const b = e.target.closest("button"); if (b) { H.gone = b.dataset.v === "gone:"; H.plat = H.gone ? "" : b.dataset.v; renderHistory(); } });
$("#hist").addEventListener("click", e => {
  const b = e.target.closest("[data-a]"); if (!b) return;
  const h = b.closest(".job")._h, a = b.dataset.a;
  if (a === "view") openView("hist", h.platform + "/" + h.media_id);
  if (a === "open") openFile(h.files[0]);
  if (a === "use") toggleUsed({ p: h.platform, m: h.media_id }, h);
  if (a === "reveal") call("reveal", h.files[0]);
  if (a === "again") call("redownload_many", [{ p: h.platform, m: h.media_id }]).then(() => { toast("Đã thêm vào hàng đợi"); kick(); });
  if (a === "del") call("delete_history", h.platform, h.media_id).then(r => { toastUndo("Đã chuyển vào Thùng rác, file vẫn còn.", r.ids); loadHistory(); });
});

// ---------- trash ----------
const T = { rows: [], days: 30, kind: "" };
const TKIND = { video: "Video và file", job: "Danh sách tải", hist: "Lịch sử", idea: "Ý tưởng" };
async function loadTrash() {
  const r = await call("trash_list"); if (!r || !r.rows) return;
  T.rows = r.rows; T.days = r.days; renderTrash();
}
function trashShown() {
  const q = $("#trQ").value.trim().toLowerCase();
  return T.rows.filter(x => (!T.kind || x.kind === T.kind) && (!q || `${x.title} ${x.url}`.toLowerCase().includes(q)));
}
function trashCard(x) {
  const label = x.kind === "idea" ? "" : S.labels[x.platform] || x.platform, el = document.createElement("div");
  const pic = x.kind === "idea" ? `<div class="thumb">${I.bulb}</div>` : thumbHtml(x.thumb, label, "", x.media_id ? x.platform + "/" + x.media_id : "");
  el.className = "job"; el._t = x;
  el.innerHTML = `${pic}<div class="meta"><div class="title" title="${esc(x.title)}">${esc(cleanTitle(x.title))}</div>
      <div class="sub">${label ? `<span class="tag ${esc(x.platform)}">${esc(label)}</span>` : ""}<span>${TKIND[x.kind]}</span>${x.size ? `<span>${fmtBytes(x.size)}</span>` : ""}
      ${x.lost ? `<span class="st lost">Mất file</span>` : ""}${x.left != null ? `<span class="note">${`Còn ${x.left} ngày`}</span>` : ""}</div></div>
    <div class="acts">${x.file ? `<button class="ic" data-a="open" title="Mở bằng trình phát của máy">${I.play}</button>` : ""}
      <button class="btn ghost sm" data-a="back">Khôi phục</button>
      <button class="ic" data-a="purge" title="Xoá vĩnh viễn">${I.trash}</button></div>`;
  watchThumbs(el);
  return el;
}
function renderTrash() {
  const n = {}; T.rows.forEach(x => (n[x.kind] = (n[x.kind] || 0) + 1));
  if (!n[T.kind]) T.kind = "";
  $("#trKind").innerHTML = ["", ...Object.keys(TKIND).filter(k => n[k])].map(k =>
    `<button data-v="${k}" class="${k === T.kind ? "on" : ""}">${k ? TKIND[k] : "Tất cả"} <em>${k ? n[k] : T.rows.length}</em></button>`).join("");
  const show = trashShown(), size = T.rows.reduce((s, x) => s + (x.size || 0), 0);
  $("#trash").replaceChildren(...byDay(show, x => x.deleted, trashCard, "mục"));
  $("#trNote").hidden = !T.rows.length;
  $("#trNote").textContent = (T.days ? `Mục nào nằm đây quá ${T.days} ngày sẽ bị xoá vĩnh viễn, kể cả file.` : "Mục trong này được giữ tới khi bạn tự dọn.") + (size ? ` · Đang chiếm ${fmtBytes(size)}` : "");
  $("#trBack").hidden = $("#trEmpty").hidden = !show.length;
  $("#trNone").hidden = show.length > 0;
  $("#trNone").innerHTML = T.rows.length ? `${I.search}<b>Không tìm thấy mục nào.</b>` : `${I.trash}<b>Thùng rác trống</b><span>Video, lịch sử và ý tưởng bạn xoá sẽ nằm ở đây để lấy lại khi cần.</span>`;
}
async function restore(ids) {
  const r = await call("trash_restore", ids); if (r.error) return toast("Không làm được: " + r.error, 5000);
  const bits = r.restored ? [`Đã khôi phục ${r.restored} mục`] : [];
  if (r.failed) bits.push(`${r.failed} mục chưa khôi phục được: file đang mở, hoặc ổ đĩa không ghi được`);
  toast(bits.join(" · "), r.failed ? 6000 : 2500);
  await poll(); await loadHistory(); loadProjects(); checkGone();
  if ($("#tab-trash").classList.contains("active")) loadTrash();
  if ($("#iQ")) renderIdeas();
}
async function purgeTrash(rows) {
  const files = rows.filter(x => x.file).length;
  if (!confirm(files ? `Xoá vĩnh viễn ${rows.length} mục, trong đó ${files} video có file? Không lấy lại được.` : `Xoá vĩnh viễn ${rows.length} mục? Không lấy lại được.`)) return;
  const r = await call("trash_purge", rows.map(x => x.id)); if (r.error) return toast("Không làm được: " + r.error, 5000);
  toast(r.failed ? `${r.failed} mục chưa xoá được: file đang mở, hoặc ổ đĩa chưa cắm` : `Đã xoá vĩnh viễn ${r.purged} mục`, r.failed ? 6000 : 2500);
  loadTrash(); drawDisk();
}

// ---------- disk space ----------
async function drawDisk() {
  const d = await call("disk"), box = $("#disk"); box.hidden = !d || !d.total; if (box.hidden) return;
  $("#dkText").textContent = `Còn ${fmtBytes(d.free)}`;
  $("#dkBar").style.width = Math.round((1 - d.free / d.total) * 100) + "%";
  box.classList.toggle("low", d.free < 5 * 1024 ** 3);
}
setInterval(() => { if (!document.hidden) drawDisk(); }, 60000);
async function openClean() {
  const box = $("#dkBox"), head = `<button class="x" data-a="close">×</button><h3>Dọn dung lượng</h3>`;
  box.innerHTML = head + `<div class="muted">Đang tính…</div>`; $("#dkModal").hidden = false;
  const s = await call("space"); if ($("#dkModal").hidden) return;
  if (!s || s.error) return (box.innerHTML = head + `<div class="muted">${esc(s?.error || "")}</div>`);
  const d = s.disk, size = { trash: s.trash[1], preview: s.preview }, has = { trash: s.trash[0], preview: s.preview };
  const other = s.preview_drive && d.drive && s.preview_drive.toUpperCase() !== d.drive.toUpperCase();
  const row = (k, name, note, tag) => `<label class="dkrow"><input type="checkbox" data-k="${k}" ${has[k] ? "checked" : "disabled"}><b>${name}</b><b>${fmtBytes(size[k]) || "0 B"}</b><small>${note}${tag ? ` · <span>${tag}</span>` : ""}</small></label>`;
  box.innerHTML = head + (d.total ? `<div class="muted" style="margin-bottom:10px">${esc(`Ổ ${d.drive} còn ${fmtBytes(d.free)} trống trên tổng ${fmtBytes(d.total)}`)}</div>` : "")
    + row("trash", "Thùng rác", `<span>${s.trash[0]} mục, xoá vĩnh viễn, không lấy lại được</span>`)
    + row("preview", "Bản xem trước trong app", "<span>Tự tạo lại khi bạn xem, không ảnh hưởng video đã tải</span>", other ? esc(`ổ ${s.preview_drive}`) : "")
    + `<div class="dkrow"><span></span><b>Video đã tải</b><b>${fmtBytes(s.videos[1]) || "0 B"}</b><small><span>${s.videos[0]} video, không bị dọn ở đây</span>${s.used[0] ? ` · <span>trong đó Đã dùng: ${fmtBytes(s.used[1])}</span>` : ""}</small></div>`
    + (s.used[0] ? `<div class="muted">Muốn dọn thêm: mở video đã dùng, chọn rồi bấm “Xoá cả file”.</div>` : "")
    + `<div class="row end" style="margin-top:14px">${s.used[0] ? `<button class="btn ghost sm" data-a="used" style="margin-right:auto">Xem video đã dùng</button>` : ""}<button class="btn ghost sm" data-a="close">Đóng</button><button class="btn primary sm" data-a="go"></button></div>`;
  const picked = () => $$("input:checked", box).map(i => i.dataset.k), go = $("[data-a=go]", box);
  const draw = () => { const p = picked(); go.disabled = !p.length; go.textContent = p.length ? `Dọn ${fmtBytes(p.reduce((n, k) => n + size[k], 0)) || "0 B"}` : "Không có gì để dọn"; };
  draw(); box.onchange = draw;
  box.onclick = async e => {
    const a = e.target.closest("[data-a]")?.dataset.a;
    if (a === "close") $("#dkModal").hidden = true;
    if (a === "used") {
      $("#dkModal").hidden = true; UF.hist = "used"; PF.hist = "*"; $("#histProjF").value = "*"; drawRen("hist"); H.plat = ""; H.gone = false; $("#histQ").value = "";
      $(".nav[data-tab=hist]").click();
    }
    if (a !== "go") return;
    const what = picked();
    if (what.includes("trash") && !confirm(`Dọn cả Thùng rác? ${s.trash[0]} mục trong đó sẽ bị xoá vĩnh viễn, không lấy lại được.`)) return;
    go.disabled = true; go.textContent = "Đang dọn…";
    const r = await call("clean", what); $("#dkModal").hidden = true;
    if (r.error) return toast("Không làm được: " + r.error, 5000);
    toast(`Đã dọn ${fmtBytes(r.freed) || "0 B"}` + (r.left ? ` · ${r.left} file đang mở, chưa dọn được` : ""), 4000);
    drawDisk(); if ($("#tab-trash").classList.contains("active")) loadTrash();
  };
}
$("#dkBtn").onclick = openClean;
$("#trQ").addEventListener("input", renderTrash);
$("#trKind").addEventListener("click", e => { const b = e.target.closest("button"); if (b) { T.kind = b.dataset.v; renderTrash(); } });
$("#trBack").onclick = () => restore(trashShown().map(x => x.id));
$("#trEmpty").onclick = () => purgeTrash(trashShown());
$("#trash").addEventListener("click", e => {
  const b = e.target.closest("[data-a]"); if (!b) return;
  const x = b.closest(".job")._t, a = b.dataset.a;
  if (a === "open") call("open_file", x.file).then(ok => ok === false && loadTrash());
  if (a === "back") { b.disabled = true; restore([x.id]).finally(() => (b.disabled = false)); }
  if (a === "purge") purgeTrash([x]);
});

// ---------- settings ----------
const setHeads = $$("#settings h3"), setNav = $("#setNav");
let setAt = null;  // the section just clicked: the last ones are too short to reach the top
function markSection() {
  if (!setNav.offsetHeight) return;
  const line = setNav.getBoundingClientRect().bottom + 30;
  const at = setAt || [...setHeads].filter(h => h.getBoundingClientRect().top <= line).pop() || setHeads[0];
  setHeads.forEach((h, i) => { const b = setNav.children[i], on = h === at; b.classList.toggle("on", on); on ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current"); });
}
setHeads.forEach(h => {  // the form is long: one link per section, always in view
  const b = document.createElement("button"); b.type = "button"; b.textContent = h.firstChild.textContent.trim();
  b.onclick = () => { setAt = h; h.style.scrollMarginTop = setNav.offsetHeight + "px"; h.scrollIntoView({ behavior: "smooth", block: "start" }); markSection(); }; setNav.append(b);
});
$("main").addEventListener("scroll", markSection, { passive: true });
["wheel", "pointerdown", "keydown"].forEach(t => $("main").addEventListener(t, e => { if (!e.target.closest("#setNav")) setAt = null; }, { passive: true }));
new ResizeObserver(markSection).observe(setNav);
const form = $("#settings");
function fillSettings(s) {
  const env = new Set(s._env || []);
  for (const el of form.elements) {
    if (!el.name || !(el.name in s)) continue;
    if (env.has(el.name)) { el.value = ""; el.placeholder = "✓ đang lấy từ file .env"; el.dataset.env = 1; continue; }
    if (el.dataset.env) { el.placeholder = ""; delete el.dataset.env; }
    if (el.type === "checkbox") el.checked = !!s[el.name]; else el.value = s[el.name];
  }
  renderRegionChips();
}
function renderRegionChips() {
  const home = form.viral_region.value || "VN", on = new Set(form.viral_regions_extra.value.split(",").filter(Boolean));
  $("#rgChips").innerHTML = Object.keys(RG).filter(c => c !== home).map(c =>
    `<label class="chip ${on.has(c) ? "on" : ""}"><input type="checkbox" value="${c}" ${on.has(c) ? "checked" : ""}> ${esc(rgName(c))}</label>`).join("");
  $$("#rgChips input").forEach(x => x.onchange = () => {
    const sel = $$("#rgChips input:checked").map(i => i.value);
    if (sel.length > 6) { x.checked = false; return toast("Tối đa 6 nước."); }
    form.viral_regions_extra.value = sel.join(",");
    x.parentElement.classList.toggle("on", x.checked);
  });
}
form.viral_region.addEventListener("change", () => {
  form.viral_regions_extra.value = form.viral_regions_extra.value.split(",").filter(c => c && c !== form.viral_region.value).join(",");
  renderRegionChips();
});
form.lang.addEventListener("change", () => {  // at once, without the Save button
  const lang = form.lang.value;
  Lang.set(lang); layoutJobs();
  call("save_settings", { lang }).then(r => (S.settings = r.settings));
});
function readSettings() {
  const v = {};
  for (const el of form.elements) {
    if (!el.name) continue;
    v[el.name] = el.type === "checkbox" ? el.checked : el.type === "number" ? Number(el.value) : el.value.trim();
  }
  return v;
}
// ffmpeg: looked for at start and each time the window comes back; the button installs it when there is none
let FF = {}, ffTimer = null;
function setFfmpeg(f) {
  const had = FF.path; FF = f;
  $("#ffState").textContent = f.path ? "✓ đã tìm thấy: " + f.path : "✗ chưa có";
  drawFfmpeg();
  if (f.running) followFfmpeg();
  if (f.path && had === "") {  // it has just appeared: the cards can show their resolution now
    $$(".thumb[data-f]").forEach(t => seenRes.observe(t));
    toast("FFmpeg đã sẵn sàng", 3000);
  }
}
function drawFfmpeg() {
  const mb = n => Math.round(n / 1048576) + " MB";
  const html = FF.running
    ? `<div class="grow"><b>${esc(FF.msg || "Đang tải")} FFmpeg…</b><span>${FF.msg === "Đang tải" ? `${mb(FF.done)} / ${mb(FF.total)}${FF.speed ? " · " + fmtBytes(FF.speed) + "/s" : ""}` : "Sắp xong"}</span>
        <div class="bar"><i style="width:${Math.min(100, FF.done * 100 / (FF.total || 1))}%"></i></div></div><button class="btn ghost sm" type="button" data-ffa="cancel">Huỷ</button>`
    : `<div class="grow"><b>Máy chưa có FFmpeg</b><span>${FF.error ? `<em class="warn-text">${esc(FF.error)}</em>` : "Cần để tải YouTube từ 1080p, xuất MP3, hiện độ phân giải và đưa vào CapCut."}</span></div>
      <button class="btn primary sm" type="button" data-ffa="install">${I.down}${FF.error ? "Thử lại" : `Tải FFmpeg (${mb(FF.size || 0)})`}</button>`;
  $$("[data-ff]").forEach(b => { b.hidden = !!FF.path && !FF.running; b.innerHTML = html; });
}
function followFfmpeg() {
  clearTimeout(ffTimer);
  ffTimer = setTimeout(async () => {
    const p = await call("ffmpeg_progress");
    if (!p.running) return setFfmpeg(await call("ffmpeg_state"));
    Object.assign(FF, p); drawFfmpeg(); followFfmpeg();
  }, 500);
}
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-ffa]"); if (!b) return;
  b.disabled = true;
  if (b.dataset.ffa === "cancel") return call("ffmpeg_cancel");
  Object.assign(FF, await call("ffmpeg_install")); drawFfmpeg(); followFfmpeg();
});
window.addEventListener("focus", async () => {
  if (FF.path === "" && !FF.running) { const f = await call("ffmpeg_state"); if (f.path || f.running) setFfmpeg(f); }
});
// new version: asked for at start and every few hours; the button in Settings asks at once
const U = { can: false, rel: null, skip: 0, st: {}, open: false };
let upTimer = null;
function drawUpdate() {
  const u = U.rel, s = U.st, on = !!u && (U.can || s.running), mb = n => Math.round(n / 1048576) + " MB";
  const bold = t => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
  $$("[data-up]").forEach(b => {
    b.hidden = !on || (b.dataset.up !== "set" && !s.running && !s.error && U.skip >= u.build); if (b.hidden) return;
    const dl = s.msg === "Đang tải";
    b.innerHTML = s.running
      ? `<div class="upline"><b>${dl ? "Đang tải bản mới" : esc(s.msg)}…</b>${dl ? `<span>${mb(s.done)} / ${mb(s.total)}</span>` : ""}
          <div class="bar"><i style="width:${Math.min(100, s.done * 100 / (s.total || 1))}%"></i></div>${dl ? `<button class="btn ghost sm" type="button" data-upa="cancel">Huỷ</button>` : ""}</div>`
      : `<div class="upline"><b>${`Có bản mới: bản ${u.build}`}</b><button class="upmore" type="button" data-upa="more" aria-expanded="${U.open}">${U.open ? "Thu gọn" : "Xem chi tiết"}</button><i class="grow"></i>
          ${b.dataset.up !== "set" ? `<button class="btn ghost sm" type="button" data-upa="later">Để sau</button>` : ""}<button class="btn primary sm" type="button" data-upa="go">${s.error ? "Thử lại" : `Cập nhật (${mb(u.size)})`}</button></div>
        ${s.error ? `<span class="warn-text">${esc(s.error)}</span>` : ""}
        ${U.open ? `<div class="upinfo">${u.news.length ? `<ul>${u.news.slice(0, 6).map(t => `<li class="lt">${bold(t)}</li>`).join("")}</ul>` : ""}<span>App tự đóng rồi mở lại. Video đang tải dở sẽ tải tiếp, dữ liệu giữ nguyên.</span></div>` : ""}`;
  });
}
async function checkUpdate(byHand) {
  if (!U.can || U.st.running) return;
  const r = await call("update_check", !!byHand).catch(e => ({ error: String(e) }));
  if (r.new) { U.rel = r.new; U.skip = r.skip; } else if (!r.error) U.rel = null;
  drawUpdate();
  if (byHand) $("#upMsg").textContent = r.error ? "✗ " + r.error : r.new ? "" : "✓ Bạn đang dùng bản mới nhất";
}
function followUpdate() {
  clearTimeout(upTimer);
  upTimer = setTimeout(async () => {
    try { U.st = await call("update_progress"); } catch (e) { return; /* closing */ }
    drawUpdate(); if (U.st.running) followUpdate();
  }, 400);
}
$("#upCheck").onclick = async e => { const b = e.currentTarget; b.disabled = true; $("#upMsg").textContent = "Đang kiểm tra…"; await checkUpdate(true); b.disabled = false; };
document.addEventListener("click", async e => {
  const a = e.target.closest("[data-upa]")?.dataset.upa; if (!a) return;
  if (a === "more") { const at = e.target.closest("[data-up]"); U.open = !U.open; drawUpdate(); return at.querySelector(".upmore").focus(); }
  if (a === "later") { U.skip = U.rel.build; S.settings = (await call("save_settings", { update_skip: U.skip })).settings; return drawUpdate(); }
  if (a === "cancel") return call("update_cancel");
  U.st = await call("update_start"); drawUpdate(); followUpdate();
});
setInterval(checkUpdate, 6 * 3600e3, false);
$("#btnSave").onclick = async () => {
  const r = await call("save_settings", readSettings());
  S.settings = r.settings; setFfmpeg(r.ffmpeg); fillSettings(r.settings); tgStateText();
  $("#saved").textContent = "Đã lưu ✓"; setTimeout(() => ($("#saved").textContent = ""), 2000);
};
$("#pickDir").onclick = async () => {
  if (!S.native) return toast("Hãy gõ đường dẫn thư mục (chế độ trình duyệt).");
  const p = await call("pick_folder", form.out_dir.value); if (p) form.out_dir.value = p;
};
function tgStateText() {
  const s = S.settings || {};
  $("#tgState").textContent = s.tg_token && s.tg_chat ? "✓ Đã kết nối Telegram (chat " + s.tg_chat + ")" : "Chưa kết nối.";
}
$("#tgSetup").onclick = async () => {
  const tok = $("#tgToken").value.trim();
  if (!tok && !(S.settings || {}).tg_token) return toast("Dán token bot (vào ô này hoặc file .env) trước");
  $("#tgState").textContent = "Đang kết nối…";
  const r = await call("v_tg_setup", tok);
  if (!r.ok) { $("#tgState").textContent = "✗ " + r.error; return; }
  S.settings = { ...S.settings, tg_token: tok || S.settings.tg_token, tg_chat: r.chat };
  tgStateText(); toast(`Đã kết nối @${r.bot} với ${r.name || "bạn"} — kiểm tra Telegram`);
};
for (const [btn, what] of [["#tgHot", "hot"], ["#tgDigest", "digest"], ["#tgMine", "mine"]]) $(btn).onclick = async () => {
  const r = await call("v_tg_test", what); toast(r.ok ? "Đã gửi — kiểm tra Telegram" : r.error, 5000);
};
async function ytStateText() {
  const r = await call("v_yt_status");
  if (r.ok) $("#ytState").textContent = `${num(r.videos)} Shorts trong dữ liệu · quota hôm nay ${num(r.quota)}/${num(r.limit)}` +
    ((S.settings || {}).yt_key ? "" : " · chưa có key");
}
$("#ytTest").onclick = async () => {
  const k = $("#ytKey").value.trim();
  if (!k && !(S.settings || {}).yt_key) return toast("Dán API key (vào ô này hoặc file .env) trước");
  $("#ytState").textContent = "Đang kiểm tra…";
  const r = await call("v_yt_test", k);
  $("#ytState").textContent = r.ok ? `✓ Key dùng được: bảng thịnh hành có ${r.shorts}/${r.total} Shorts. Bấm Lưu.` : "✗ " + r.error;
};
$("#chFetch").onclick = async () => {
  const b = $("#chFetch"); b.disabled = true; b.textContent = "Đang đọc kênh…";
  const r = await call("v_channel_profile", $("#chUrl").value.trim());
  b.disabled = false; b.textContent = "Lấy từ kênh";
  if (!r.ok) return toast(r.error, 6000);
  if ($("#chProfile").value.trim() && !confirm("Thay hồ sơ đang có bằng hồ sơ đọc từ kênh?")) return;
  $("#chProfile").value = r.profile;
  toast(`Đã đọc kênh ${r.title}. Sửa thêm nếu cần rồi bấm Lưu cài đặt.`, 5000);
};
$("#openEnv").onclick = async () => {
  const r = await call("open_env");
  $("#envPath").textContent = r.path + " — sửa xong lưu file, rồi bấm Lưu ở dưới (hoặc mở lại app).";
};
$("#btnUpd").onclick = async () => {
  $("#updMsg").textContent = "Đang cập nhật…"; $("#btnUpd").disabled = true;
  $("#updMsg").textContent = await call("update_ytdlp"); $("#btnUpd").disabled = false;
};

// ---------- boot ----------
let booted = false;
async function boot() {
  if (booted) return; booted = true;
  const d = await call("init");
  S.settings = d.settings; S.labels = d.platforms; S.native = d.native_window;
  Lang.set(d.settings.lang);
  const v = d.version;
  $("#ver").textContent = `v${v.version}` + (v.build ? ` · bản ${v.build}\n${v.when}` : " · chạy từ code");
  $("#ver").title = v.build ? `Build lúc ${v.when}, commit ${v.commit}${v.build.endsWith("+") ? " + thay đổi chưa commit" : ""}` : "";
  $("#upVer").textContent = `v${v.version}` + (v.build ? ` · bản ${v.build}` : " · chạy từ code"); $("#upCheck").hidden = !d.can_update;
  U.can = d.can_update; checkUpdate();
  if (d.updated) d.updated.error ? toast(`Chưa cập nhật được. ${d.updated.error}`, 9000) : toast(`Đã cập nhật lên bản ${d.updated.build}`, 5000);
  setQuality(d.settings.quality || "best");
  for (const k in LOOK) setLook(k, d.settings[k + "_view"], d.settings[k + "_size"]);
  fillSettings(d.settings); setFfmpeg(d.ffmpeg); tgStateText(); ytStateText(); $("#warnJs").hidden = d.js_runtime;
  $("#dlProject").value = d.settings.dl_project || "";
  applyChanges(d.snapshot); drawDisk(); loadProjects(); checkGone(); call("used_videos").then(setUsed);
  poll();
  checkClipboard();
}
window.addEventListener("pywebviewready", boot);
if (new URLSearchParams(location.search).get("mode") === "browser") boot();

// ---------- săn viral ----------
const V = { rows: [], total: 0, sel: new Set(), offset: 0, ov: null, timer: null, opened: false, lastHunt: null };
const num = n => n == null ? "–" : n >= 1e9 ? (n / 1e9).toFixed(1) + "B" : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "K" : String(Math.round(n));
function ageText(h) {
  if (h == null) return "";
  if (h < 1) return "vừa đăng"; if (h < 24) return Math.floor(h) + " giờ trước";
  const d = Math.floor(h / 24); return d < 30 ? d + " ngày trước" : d < 365 ? Math.floor(d / 30) + " tháng trước" : Math.floor(d / 365) + " năm trước";
}
const hm = ts => new Date(ts * 1000).toLocaleString(Lang.locale, { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
const scoreCls = x => x >= 95 ? "s85" : x >= 85 ? "s70" : "";
const TREND = { up: I.up, down: I.fall, flat: "", "": "" };

const RG = { VN: "🇻🇳 Việt Nam", US: "🇺🇸 Mỹ", GB: "🇬🇧 Anh", JP: "🇯🇵 Nhật", KR: "🇰🇷 Hàn", TH: "🇹🇭 Thái Lan", ID: "🇮🇩 Indonesia",
  SG: "🇸🇬 Singapore", PH: "🇵🇭 Philippines", IN: "🇮🇳 Ấn Độ", TW: "🇹🇼 Đài Loan", BR: "🇧🇷 Brazil", MX: "🇲🇽 Mexico", DE: "🇩🇪 Đức", FR: "🇫🇷 Pháp" };
const rgName = c => RG[c] || c;
const rgOpts = cur => `<option value="">${esc(rgName((S.settings || {}).viral_region || "VN"))} (trong nước)</option>` +
  Object.keys(RG).filter(c => c !== ((S.settings || {}).viral_region || "VN")).map(c => `<option value="${c}" ${c === cur ? "selected" : ""}>${esc(rgName(c))}</option>`).join("");
function filters() {
  return {
    region: $("#fRegion").value, platform: $("#fPlat .on").dataset.v, niche: $("#fNiche").value, by_niche: $("#fScale .on").dataset.v === "1", days: +$("#fDays").value,
    trend: $("#fTrend").value, min_score: +$("#fScore").value || 0, min_views: +$("#fViews").value || 0,
    sort: $("#fSort").value, q: $("#fQ").value.trim(), not_downloaded: $("#fNotDl").checked,
  };
}

async function viralOpen() {
  if (!V.opened) { V.opened = true; await loadOverview(); await loadList(); }
  else loadOverview();
  clearInterval(V.timer); V.timer = setInterval(loadOverview, 5000);
}
function viralStop() { clearInterval(V.timer); }

async function loadOverview() {
  const o = await call("v_overview");
  if (!o.ok) return;
  const first = !V.ov; V.ov = o;
  const cur = $("#fNiche").value;
  $("#fNiche").innerHTML = `<option value="">Tất cả ngách</option>` + o.niches.map(n =>
    `<option value="${esc(n.niche)}">${n.watched ? "★ " : ""}${esc(n.niche)} (${num(n.videos)})</option>`).join("");
  $("#fNiche").value = cur;
  const rcur = $("#fRegion").value, home = rgName((S.settings || {}).viral_region || "VN");
  $("#fRegionL").hidden = !(o.regions || []).length;
  $("#fRegion").innerHTML = `<option value="">${esc(home)} (trong nước)</option>` +
    (o.regions || []).map(c => `<option value="${esc(c)}">${esc(rgName(c))}</option>`).join("") + `<option value="all">Tất cả nước</option>`;
  $("#fRegion").value = [...$("#fRegion").options].some(x => x.value === rcur) ? rcur : "";
  const st = o.state || {}, lr = o.last_run;
  let t = `${num(o.videos)} video · ${num(o.snapshots)} lần chụp số liệu`;
  if (st.running) t += ` · đang thu thập ${st.phase === "refresh" ? "(chụp lại)" : ""} ${st.msg || ""} ${st.done + 1}/${st.total}`;
  else if (lr) t += ` · lượt trước ${hm(Date.parse(lr.finished_at) / 1000)} (${lr.videos_seen} video${lr.errors ? ", " + lr.errors + " lỗi" : ""})`;
  if (!st.running && o.next_due) t += ` · lượt sau ${hm(Math.max(o.next_due, Date.now() / 1000))}`;
  if (!st.running && !o.next_due) t += " · tự thu thập: tắt";
  if (st.last_error) t += ` · lỗi: ${st.last_error}`;
  $("#vStat").textContent = t;
  $("#vCollect").disabled = !!st.running;
  $("#vEmpty").hidden = o.videos > 0;
  if (o.task.old_tvv && first) toast("Task TikTokViralCollector của dự án cũ vẫn đang bật: hai bên sẽ cùng gọi TikTok.", 6000);
  if (V.wasRunning && !st.running) loadList(); // a pass just finished
  V.wasRunning = !!st.running;
  if (o.import.running || V.impWatch) renderImport(o.import);
}

async function loadList(more = false) {
  if (!more) { V.offset = 0; V.rows = []; }
  const r = await call("v_list", { ...filters(), offset: V.offset, limit: 60 });
  if (!r.ok) return toast(r.error, 5000);
  V.rows = more ? V.rows.concat(r.rows) : r.rows; V.total = r.total; V.offset = V.rows.length;
  renderGrid(more ? r.rows : null);
}

const isUsed = v => !!S.used[(v.platform || "tiktok") + "/" + v.id];
function cardHtml(v) {
  const by = $("#fScale .on").dataset.v === "1";
  const sc = by ? v.niche_score : v.score;
  const rank = v.best_niche && v.niche_rank ? `<span class="vrank">#${v.niche_rank}/${num(v.niche_size)} ${esc(v.best_niche)}</span>` : "";
  return `<div class="vcard ${V.sel.has(v.id) ? "sel" : ""}" data-id="${esc(v.id)}">
    <div class="vcover" data-a="detail">${v.cover_url ? `<img loading="lazy" referrerpolicy="no-referrer" src="${esc(v.cover_url)}" onerror="this.remove()">` : ""}
      <input type="checkbox" class="pick" data-a="pick" ${V.sel.has(v.id) ? "checked" : ""}>
      <button class="star ${v.saved ? "on" : ""}" data-a="star" title="Lưu vào sổ ý tưởng">${v.saved ? "★" : "☆"}</button>
      ${isUsed(v) ? `<span class="dl usd">Đã dùng</span>` : v.downloaded ? `<span class="dl">Đã tải</span>` : ""}${v.platform === "youtube" ? `<span class="ytb">YouTube${v.region ? " · " + esc(rgName(v.region)) : ""}</span>` : ""}
      <span class="score ${scoreCls(sc)}">${Math.round(sc)}</span><span class="trend">${TREND[v.trend] || ""}</span>
      <span class="views">${I.play}${num(v.views)}</span><span class="vph">${num(v.velocity)}/giờ</span></div>
    <div class="vbody">
      <div class="vdesc" title="${esc(v.description)}">${esc(v.description || "(không có mô tả)")}</div>
      <div class="vauth"><span>@${esc(v.handle || "")}${v.followers ? " · " + num(v.followers) + " fl" : ""}</span><span>${ageText(v.age_h)}</span></div>
      <div class="vstats"><span title="Lượt thích">${I.heart}<b>${num(v.likes)}</b></span><span title="Bình luận">${I.msg}<b>${num(v.comments)}</b></span><span title="Chia sẻ">${I.share}<b>${num(v.shares)}</b></span>
        <span title="Lưu">${I.save}<b>${num(v.saves)}</b></span><span>ER <b>${v.engagement}%</b></span><span>${v.duration_ms ? Math.round(v.duration_ms / 1000) + "s" : ""}</span></div>
      ${rank}
      <div class="vacts"><button class="btn primary sm" data-a="dl">${v.downloaded ? "Tải lại" : "Tải"}</button><button class="btn ghost sm" data-a="open">Mở TikTok</button></div>
    </div></div>`;
}

function renderGrid(appended) {
  if (appended) $("#vGrid").insertAdjacentHTML("beforeend", appended.map(cardHtml).join(""));
  else $("#vGrid").innerHTML = V.rows.map(cardHtml).join("");
  $("#vMeta").textContent = `Hiện ${num(V.rows.length)} / ${V.total.toLocaleString(Lang.locale)} video`;
  $("#vMore").hidden = V.rows.length >= V.total;
  updateSel();
}
function updateSel() { $("#vDl").hidden = !V.sel.size; $("#vDl").textContent = `Tải ${V.sel.size} video đã chọn`; }
const rowOf = id => V.rows.find(x => x.id === id);

async function queue(urls) {
  if (!urls.length) return;
  const r = await call("add", urls.join("\n"), false);
  toast(r.added ? `Đã thêm ${r.added} video vào hàng đợi` : "Các link này đã có trong hàng đợi"); kick();
}

$("#vGrid").addEventListener("click", e => {
  const card = e.target.closest(".vcard"); if (!card) return;
  const v = rowOf(card.dataset.id); const a = e.target.closest("[data-a]")?.dataset.a;
  if (a === "pick") {
    e.stopPropagation();
    V.sel.has(v.id) ? V.sel.delete(v.id) : V.sel.add(v.id);
    card.classList.toggle("sel", V.sel.has(v.id)); card.querySelector(".pick").checked = V.sel.has(v.id); updateSel();
  } else if (a === "star") {
    e.stopPropagation();
    call("v_idea_toggle", v.id).then(r => {
      v.saved = r.saved; const b = card.querySelector(".star");
      b.classList.toggle("on", r.saved); b.textContent = r.saved ? "★" : "☆";
      toast(r.saved ? "Đã lưu vào sổ ý tưởng" : "Đã bỏ lưu");
    });
  } else if (a === "dl") queue([v.url]);
  else if (a === "open") call("open_url", v.url);
  else if (a === "detail") openDetail(v.id);
});

let fTimer;
const reload = () => { clearTimeout(fTimer); fTimer = setTimeout(() => loadList(), 200); };
["#fRegion", "#fNiche", "#fDays", "#fTrend", "#fSort", "#fNotDl"].forEach(id => $(id).addEventListener("change", reload));
["#fScore", "#fViews", "#fQ"].forEach(id => $(id).addEventListener("input", reload));
$$("#fScale button").forEach(b => b.onclick = () => { $$("#fScale button").forEach(x => x.classList.toggle("on", x === b)); reload(); });
const setPlat = v => $$("#fPlat button").forEach(x => x.classList.toggle("on", x.dataset.v === v));
$$("#fPlat button").forEach(b => b.onclick = () => { setPlat(b.dataset.v); reload(); });
$("#vMore").onclick = () => loadList(true);
$("#vAll").onclick = () => {
  const on = V.rows.every(v => V.sel.has(v.id));
  V.rows.forEach(v => on ? V.sel.delete(v.id) : V.sel.add(v.id)); renderGrid();
};
$("#vDl").onclick = () => { queue(V.rows.filter(v => V.sel.has(v.id)).map(v => v.url)); V.sel.clear(); renderGrid(); };
$("#vTop").onclick = () => queue(V.rows.filter(v => !v.downloaded && !isUsed(v)).slice(0, 10).map(v => v.url));
$("#vCsv").onclick = async () => { const p = await call("v_export", filters()); toast("Đã lưu " + p, 4000); call("reveal", p); };
$("#vCollect").onclick = async () => {
  const r = await call("v_collect_now"); toast(r.ok ? "Bắt đầu thu thập…" : "Đang có lượt thu thập chạy"); setTimeout(loadOverview, 1500);
};

// ---- hunt
async function hunt() {
  const kw = $("#vKw").value.trim(); if (!kw) return toast("Nhập một ngách, #hashtag hoặc @kênh.");
  $("#vGo").disabled = true; $("#vGo").textContent = "Đang săn…";
  const box = $("#vHuntBox"); box.hidden = false; box.innerHTML = `<span class="muted">Đang lấy video của “${esc(kw)}” và các hashtag liên quan…</span>`;
  const r = await call("v_hunt", kw, $("#vMode").value);
  $("#vGo").disabled = false; $("#vGo").textContent = "Săn ngay";
  if (!r.ok) { box.innerHTML = `<span style="color:var(--err)">${esc((r.hint ? r.hint + " " : "") + r.error)}</span>`; return; }
  V.lastHunt = r;
  if (r.platform === "youtube") {
    box.innerHTML = `<b>YouTube Shorts “${esc(r.niche)}”: ${r.count} video</b> <span class="muted">· quota hôm nay ${num(r.quota)}/10K</span>`;
    await loadOverview(); setPlat("youtube"); $("#fNiche").value = r.niche; $("#fDays").value = "0"; loadList(); return;
  }
  setPlat("tiktok");
  const watched = (V.ov?.watch || []).some(w => w.niche === r.niche);
  box.innerHTML = `<div class="row"><b class="grow">Ngách “${esc(r.niche)}”: ${r.count} video${r.tags_done.length ? " từ " + r.tags_done.map(t => "#" + esc(t)).join(", ") : ""}</b>
      ${r.tags_done.length ? `<button class="btn ${watched ? "ghost" : "primary"} sm" id="hFollow">${watched ? "★ Đang theo dõi" : "☆ Theo dõi tự động"}</button>` : ""}</div>
    ${r.errors.length ? `<span class="muted">${esc(r.errors.join(" · "))}</span>` : ""}
    ${r.related.length ? `<div class="muted">Hashtag liên quan (bấm để săn thêm vào ngách này):</div><div class="chips">${r.related.map(([t, n]) =>
      `<button class="chip" data-t="${esc(t)}">#${esc(t)}<small>${n}</small></button>`).join("")}</div>` : ""}`;
  box.querySelectorAll(".chip").forEach(c => c.onclick = () => { $("#vKw").value = "#" + c.dataset.t; huntInto(c.dataset.t, r.niche); });
  const fb = $("#hFollow");
  if (fb) fb.onclick = async () => {
    if (watched) return;
    await call("v_follow", r.niche, r.tags_done); fb.textContent = "★ Đang theo dõi"; fb.className = "btn ghost sm";
    toast(`Đã theo dõi ${r.tags_done.length} hashtag, thu thập mỗi lượt`); loadOverview();
  };
  await loadOverview();
  $("#fNiche").value = r.niche; $("#fDays").value = "0"; $$("#fScale button").forEach(x => x.classList.toggle("on", x.dataset.v === "1"));
  loadList();
}
async function huntInto(tag, niche) {
  const box = $("#vHuntBox");
  box.insertAdjacentHTML("beforeend", `<span class="muted" id="hMore">Đang săn thêm #${esc(tag)}…</span>`);
  const r = await call("v_hunt", "#" + tag, "auto", niche);
  $("#hMore")?.remove();
  if (!r.ok) return toast(r.error, 5000);
  // a niche already on auto-watch picks the new hashtag up too
  if ((V.ov?.watch || []).some(w => w.niche === niche)) await call("v_follow", niche, r.tags_done);
  toast(`#${tag}: ${r.count} video thêm vào ngách “${r.niche}”`);
  await loadOverview(); $("#fNiche").value = r.niche; loadList();
}
$("#vGo").onclick = hunt;
$("#vKw").addEventListener("keydown", e => { if (e.key === "Enter") hunt(); });

// ---- detail popup
function chartSvg(snaps) {
  const pts = snaps.filter(s => s.views != null && s.t);
  if (pts.length < 2) return `<div class="muted">Mới có ${pts.length} lần chụp số liệu: cần ít nhất 2 lần để vẽ biểu đồ (thu thập lại sau ~2 giờ).</div>`;
  const W = 800, H = 170, P = 34;
  const t0 = pts[0].t, t1 = pts[pts.length - 1].t, v0 = Math.min(...pts.map(p => p.views)), v1 = Math.max(...pts.map(p => p.views));
  const x = t => P + (W - 2 * P) * (t - t0) / ((t1 - t0) || 1), y = v => H - 22 - (H - 40) * (v - v0) / ((v1 - v0) || 1);
  const d = pts.map((p, i) => (i ? "L" : "M") + x(p.t).toFixed(1) + "," + y(p.views).toFixed(1)).join("");
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
    <path d="${d}" fill="none" stroke="var(--accent2)" stroke-width="2"/>
    ${pts.map(p => `<circle cx="${x(p.t).toFixed(1)}" cy="${y(p.views).toFixed(1)}" r="2.5" fill="var(--accent2)"><title>${hm(p.t)}: ${p.views.toLocaleString(Lang.locale)} view</title></circle>`).join("")}
    <text x="${P}" y="${H - 6}">${hm(t0)}</text><text x="${W - P}" y="${H - 6}" text-anchor="end">${hm(t1)}</text>
    <text x="4" y="14">${num(v1)}</text><text x="4" y="${H - 24}">${num(v0)}</text></svg>`;
}
// ---- 🤖 AI analysis (Claude), shown in the popup
function mdHtml(md) {
  const inline = t => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<i>$2</i>").replace(/_\((.+?)\)_/g, "<i>($1)</i>");
  let out = "", list = null;
  const close = () => { if (list) { out += `</${list}>`; list = null; } };
  for (const raw of (md || "").split("\n")) {
    const l = raw.trimEnd();
    let m;
    if (/^\s*\|.*\|\s*$/.test(l)) {
      if (/^\s*\|[\s:|-]+\|\s*$/.test(l)) continue;  // the |---|---| separator
      const cells = l.trim().slice(1, -1).split("|").map(c => `<td>${inline(c.trim())}</td>`).join("");
      if (list !== "table") { close(); out += `<table class="mdt">`; list = "table"; }
      out += `<tr>${cells}</tr>`; continue;
    }
    if (/^\s*-{3,}\s*$/.test(l)) { close(); out += "<hr>"; continue; }
    if ((m = l.match(/^_(.+)_$/))) { close(); out += `<p class="muted"><i>${inline(m[1])}</i></p>`; continue; }
    if ((m = l.match(/^#{1,4}\s+(.*)/))) { close(); out += `<h5>${inline(m[1])}</h5>`; }
    else if ((m = l.match(/^\s*[-*•]\s+(.*)/))) { if (list !== "ul") { close(); out += "<ul>"; list = "ul"; } out += `<li>${inline(m[1])}</li>`; }
    else if ((m = l.match(/^\s*\d+[.)]\s+(.*)/))) { if (list !== "ol") { close(); out += "<ol>"; list = "ol"; } out += `<li>${inline(m[1])}</li>`; }
    else if (!l.trim()) close();
    else { close(); out += `<p>${inline(l)}</p>`; }
  }
  close(); return out;
}
function aiIdeas(md) {  // the "**idea name**" lines under the 💡 heading
  const part = (md || "").split(/^##[^\n]*💡[^\n]*$/m)[1] || "";
  return [...part.matchAll(/\*\*(.+?)\*\*/g)].map(m => m[1].replace(/[:：]$/, "").replace(/^\d+[.)]\s*/, "").replace(/^[“"]|[”"]$/g, "").trim())
    .filter(t => t.length > 3 && t.length < 90 && !/^(hook|kịch bản|câu kết|cta)/i.test(t)).slice(0, 3);
}
async function aiShow(id) {
  const box = $("#mAi"); if (!box) return;
  const r = await call("v_ai_get", id);
  const j = r.job || {};
  if (j.running) {
    box.innerHTML = `<span class="muted">${esc(j.msg || "Đang phân tích…")}</span>`;
    clearTimeout(V.aiTimer); V.aiTimer = setTimeout(() => { if (!$("#vModal").hidden && $("#mAi")) aiShow(id); }, 1500); return;
  }
  const a = r.saved;
  const model = r.models[r.model] || r.model;
  if (!a) {
    box.innerHTML = (j.error ? `<div style="color:var(--err);margin-bottom:6px">${esc(j.error)}</div>` : "") +
      `<div class="row"><button class="btn primary sm" data-a="ai">${I.spark}Phân tích AI</button>
       <span class="muted grow">Gửi ~6 khung hình + phụ đề + số liệu cho ${esc(model)}. Mỗi lần có tính phí (đổi model trong Cài đặt).</span></div>`;
    return;
  }
  const ideas = aiIdeas(a.result_md);
  box.innerHTML = `<div class="muted" style="margin-bottom:6px">${esc(a.model)} · ${a.frames} khung hình · ${a.has_transcript ? "có phụ đề" : "không có phụ đề"} ·
      ${num(a.input_tokens)} token vào / ${num(a.output_tokens)} ra · ≈ $${(a.cost_usd || 0).toFixed(3)} · ${esc((a.created_at || "").slice(0, 10))}
      <button class="btn ghost sm" data-a="ai2">Phân tích lại</button></div>
    ${j.error ? `<div style="color:var(--err)">${esc(j.error)}</div>` : ""}
    <div class="aimd">${mdHtml(a.result_md)}</div>
    ${ideas.length ? `<div class="row" style="margin-top:6px;flex-wrap:wrap"><span class="muted">Lưu ý tưởng:</span>${ideas.map(t =>
      `<button class="chip" data-a="aiidea" data-t="${esc(t)}">${I.bulb}${esc(t)}</button>`).join("")}</div>` : ""}`;
}
async function scriptShow(id) {
  const box = $("#mScript"); if (!box) return;
  const r = await call("v_script_get", id), j = r.job || {};
  if (j.running) {
    box.innerHTML = `<span class="muted">${esc(j.msg || "Đang viết…")}</span>`;
    clearTimeout(V.scTimer); V.scTimer = setTimeout(() => { if (!$("#vModal").hidden && $("#mScript")) scriptShow(id); }, 1500); return;
  }
  const last = r.scripts[r.scripts.length - 1];
  const btn = r.has_profile
    ? `<button class="btn ${last ? "ghost" : "primary"} sm" data-a="script">${I.pen}${last ? "Viết bản khác" : "Viết kịch bản cho kênh tôi"}</button>
       <span class="muted grow">${esc((r.models || {})[r.model] || r.model)} · có tính phí · ${last ? "đã có " + r.scripts.length + " bản trong sổ Ý tưởng" : "lưu vào sổ Ý tưởng"}</span>`
    : `<span class="muted grow">Điền <b>Cài đặt → Kênh của tôi</b> trước (dán link kênh, bấm “Lấy từ kênh”).</span>`;
  box.innerHTML = (j.error ? `<div style="color:var(--err);margin-bottom:6px">${esc(j.error)}</div>` : "") +
    `<div class="row">${btn}</div>` + (last ? `<div class="aimd" style="margin-top:8px">${mdHtml(last.note)}</div>` : "");
}
async function scriptRun(id) {
  const r = await call("v_script_start", id);
  if (!r.ok) return toast(r.error || "Không bắt đầu được", 5000);
  scriptShow(id);
}
async function aiRun(id, force) {
  if (force && !confirm("Phân tích lại sẽ gọi Claude thêm một lần (có tính phí). Tiếp tục?")) return;
  const r = await call("v_ai_start", id, !!force);
  if (!r.ok) return toast(r.error || "Không bắt đầu được", 5000);
  aiShow(id);
}

async function openDetail(id) {
  const r = await call("v_detail", id); if (!r.ok || !r.video) return toast("Không mở được video");
  const v = r.video, s = r.score || {}, row = rowOf(id) || {}, yt = v.platform === "youtube";
  const nr = s.best_niche && s.niche_rank ? `Hạng #${s.niche_rank}/${num(s.niche_size)} trong ngách ${esc(s.best_niche)}` : "";
  const ageH = row.age_h ?? (s.created_ts ? (Date.now() / 1000 - s.created_ts) / 3600 : null);
  $("#vModalBox").innerHTML = `<button class="x" data-a="close">×</button>
    <h3>${esc(v.description || "(không có mô tả)")}</h3>
    <div class="mgrid"><div>
        <div id="mMedia">${v.cover_url ? `<img referrerpolicy="no-referrer" src="${esc(v.cover_url)}" onerror="this.remove()">` : ""}</div>
        <button class="btn ghost sm" style="width:100%;margin-top:8px" data-a="play">▶ Xem video ngay đây</button>
        <div class="row" style="margin-top:8px"><button class="btn primary sm grow" data-a="dl">Tải video</button><button class="btn ghost sm" data-a="open">Mở ${yt ? "YouTube" : "TikTok"}</button></div></div>
      <div>
        <div class="muted">${yt ? "YouTube Shorts · " : ""}@${esc(v.handle || "")} · ${num(v.followers)} ${yt ? "người đăng ký" : "follower"} · đăng ${ageText(ageH)}${v.music_title ? " · ♪ " + esc(v.music_title) : ""}</div>
        <div class="kv">
          <div><b>${s.score ?? "–"}</b><span>Viral Score</span></div><div><b>${s.niche_score ?? "–"}</b><span>Điểm trong ngách</span></div>
          <div><b>${num(s.velocity)}</b><span>View/giờ ${s.measured ? "(đo thật)" : "(trung bình)"}</span></div>
          <div><b>${s.trend === "up" ? "Tăng tốc" : s.trend === "down" ? "Hạ nhiệt" : s.trend === "flat" ? "Ổn định" : "· Chưa đủ dữ liệu"}</b><span>Xu hướng${s.accel ? " ×" + s.accel.toFixed(2) : ""}</span></div>
          <div><b>${num(s.views)}</b><span>Lượt xem</span></div><div><b>${num(s.likes)}</b><span>Thích</span></div>
          <div><b>${num(s.shares)}</b><span>Chia sẻ</span></div><div><b>${num(s.saves)}</b><span>Lưu</span></div>
          <div><b>${(100 * (s.engagement || 0)).toFixed(2)}%</b><span>Tương tác</span></div><div><b>×${(s.outlier || 0).toFixed(1)}</b><span>View / follower</span></div>
          <div><b>${num(s.comments)}</b><span>Bình luận</span></div><div><b>${r.snaps.length}</b><span>Lần chụp số liệu</span></div>
        </div>
        ${nr ? `<div class="vrank" style="margin-bottom:8px">${nr}</div>` : ""}
        ${chartSvg(r.snaps)}
        <div class="chips" style="margin-top:10px">${r.tags.slice(0, 30).map(t => `<span class="chip">#${esc(t)}</span>`).join("")}</div>
        <div class="muted" style="margin-top:8px">Nguồn: ${r.sources.map(x => "#" + esc(x.hashtag) + (x.niche ? " → " + esc(x.niche) : "")).join(", ") || "–"}</div>
        <div class="msec"><h4>${I.bulb}Ý tưởng từ video này</h4><div id="mIdeas"></div>
          <div class="row" style="margin-top:6px"><input id="miTitle" class="input grow" placeholder="Tên ý tưởng"><select id="miStatus" class="input" style="width:130px">
            <option value="idea">Ý tưởng</option><option value="doing">Đang làm</option><option value="done">Đã đăng</option></select></div>
          <textarea id="miNote" class="input" style="margin-top:6px;min-height:60px" placeholder="Ghi chú: hook, cách quay, điểm muốn học…"></textarea>
          <div class="row end" style="margin-top:6px"><button class="btn primary sm" data-a="iadd">Lưu ý tưởng</button></div></div>
        <div class="msec"><h4>${I.spark}Phân tích AI <small class="muted">(vì sao viral + 3 ý tưởng)</small></h4><div id="mAi"><span class="muted">Đang xem…</span></div></div>
        <div class="msec"><h4>${I.pen}Kịch bản cho kênh tôi <small class="muted">(góc kể, 5 tiêu đề, kịch bản theo giây, mô tả)</small></h4><div id="mScript"><span class="muted">Đang xem…</span></div></div>
        <div class="msec" ${yt ? "hidden" : ""}><h4>${I.msg}Bình luận ${s.comments ? "(" + num(s.comments) + ")" : ""}</h4>
          <div class="row"><button class="btn ghost sm" data-a="cload">Tải bình luận</button>
            <div class="seg" id="cSort"><button data-v="hot" class="on">Nổi bật</button><button data-v="likes">Nhiều like</button></div></div>
          <div id="mCmts"></div></div>
      </div></div>`;
  $("#vModal").hidden = false;
  const C = { items: [], cursor: 0, more: false };
  const renderIdeas = list => $("#mIdeas").innerHTML = list.length ? list.map(i =>
      `<div class="muted">• ${IDEA_LABEL[i.status]} · <b style="color:var(--text)">${esc(i.title)}</b>${i.note ? " — " + esc(i.note.slice(0, 120)) : ""}</div>`).join("")
    : `<div class="muted">Chưa có ý tưởng nào.</div>`;
  renderIdeas(r.ideas || []);
  aiShow(id); scriptShow(id);
  const renderC = () => {
    const by = $("#cSort .on").dataset.v;
    const list = by === "likes" ? [...C.items].sort((a, b) => b.likes - a.likes) : C.items;
    $("#mCmts").innerHTML = list.map(c => `<div class="cmt">${c.avatar ? `<img referrerpolicy="no-referrer" src="${esc(c.avatar)}" onerror="this.remove()">` : "<span></span>"}
      <div><div class="who">${esc(c.author)} @${esc(c.handle)} · ♥ ${num(c.likes)}${c.replies ? " · " + c.replies + " trả lời" : ""}${c.pinned ? " · đã ghim" : ""}${c.author_liked ? " · chủ kênh thích" : ""}</div>
      <div class="tx">${esc(c.text)}</div></div></div>`).join("") +
      (C.more ? `<div class="row" style="justify-content:center;margin-top:6px"><button class="btn ghost sm" data-a="cmore">Xem thêm</button></div>` : "");
  };
  const loadC = async () => {
    $("#mCmts").insertAdjacentHTML("beforeend", `<div class="muted" id="cWait">Đang tải…</div>`);
    const c = await call("v_comments", id, C.cursor);
    $("#cWait")?.remove();
    if (!c.ok) { $("#mCmts").innerHTML = `<div class="muted">${esc(c.error)} <button class="btn ghost sm" data-a="open">Xem bình luận trên TikTok</button></div>`; return; }
    C.items = C.items.concat(c.items); C.cursor = c.cursor; C.more = c.cursor != null; renderC();
  };
  $$("#cSort button").forEach(b => b.onclick = () => { $$("#cSort button").forEach(x => x.classList.toggle("on", x === b)); renderC(); });
  $("#vModalBox").onclick = async e => {
    const a = e.target.closest("[data-a]")?.dataset.a;
    if (a === "close") { $("#vModal").hidden = true; $("#mMedia video")?.pause(); }
    else if (a === "dl") queue([v.url]);
    else if (a === "open") call("open_url", v.url);
    else if (a === "ai" || a === "ai2") aiRun(id, a === "ai2");
    else if (a === "script") scriptRun(id);
    else if (a === "aiidea") {
      const t = e.target.closest("[data-t]").dataset.t;
      await call("v_idea_add", t, "Từ phân tích AI", id, "idea");
      const d = await call("v_detail", id); renderIdeas(d.ideas || []); toast("Đã lưu vào sổ ý tưởng");
    }
    else if (a === "play") {
      const b = e.target.closest("button"); b.disabled = true; b.textContent = "Đang tải bản xem trước…";
      const p = await call("v_preview", id, v.url);
      if (!p.ok) { b.disabled = false; b.textContent = "▶ Xem video ngay đây"; return toast(p.error, 5000); }
      $("#mMedia").innerHTML = `<video controls autoplay playsinline src="${esc(p.src)}"></video>`; b.hidden = true;
    } else if (a === "iadd") {
      const t = $("#miTitle").value.trim(); if (!t) return toast("Nhập tên ý tưởng");
      await call("v_idea_add", t, $("#miNote").value, id, $("#miStatus").value);
      $("#miTitle").value = $("#miNote").value = "";
      const d = await call("v_detail", id); renderIdeas(d.ideas || []);
      const rw = rowOf(id); if (rw) { rw.saved = true; }
      toast("Đã lưu ý tưởng");
    } else if (a === "cload") { e.target.closest("button").hidden = true; C.items = []; C.cursor = 0; loadC(); }
    else if (a === "cmore") { e.target.closest(".row").remove(); loadC(); }
  };
}
const IDEA_LABEL = { idea: "Ý tưởng", doing: "Đang làm", done: "Đã đăng" };
$$(".modal").forEach(m => m.addEventListener("click", e => { if (e.target === m) { m.hidden = true; $("#mMedia video")?.pause(); } }));
document.addEventListener("keydown", e => { if (e.key === "Escape") { $$(".modal").forEach(m => (m.hidden = true)); $("#mMedia video")?.pause(); } });

// ---- watch manager ("Theo dõi tự động"): niches on the left, the chosen niche on the right
const W = { data: null, cur: null, draft: null, onl: null };
const wNiche = () => W.draft || (W.data?.niches || []).find(n => n.niche === W.cur) || null;
const kfmt = x => x == null ? "" : num(x);
async function openWatch(keep = true) {
  const r = await call("v_w_list");
  W.data = r;
  if (!keep || (!W.draft && !r.niches.some(n => n.niche === W.cur))) W.cur = r.niches[0]?.niche || null;
  if (!W.cur && !r.niches.length) W.draft = W.draft || { niche: "", region: "", tags: [], draft: true };
  renderWatch();
  $("#wModal").hidden = false;
}
function wSide() {
  const home = W.data.niches.filter(n => !n.region), away = W.data.niches.filter(n => n.region);
  const item = n => `<div class="wn ${!W.draft && n.niche === W.cur ? "on" : ""} ${n.enabled ? "" : "off"}" data-a="pick" data-n="${esc(n.niche)}">
      <div class="row"><b class="grow">${esc(n.niche)}</b>${n.region ? `<span class="wrg">${esc(rgName(n.region))}</span>` : ""}</div>
      <small class="muted">${n.tags.length} hashtag · ${num(n.videos)} video${n.recent ? ` · <b>${num(n.recent)}</b> mới 7 ngày` : ""}${n.enabled ? "" : " · tạm dừng"}</small></div>`;
  return `<button class="btn primary sm" data-a="new" style="width:100%">+ Ngách mới</button>
    ${W.draft ? `<div class="wn on"><b>${esc(W.draft.niche || "Ngách mới")}</b><br><small class="muted">chưa có hashtag</small></div>` : ""}
    ${home.length ? `<div class="wsec">${esc(rgName(W.data.home))} · trong nước</div>` + home.map(item).join("") : ""}
    ${away.length ? `<div class="wsec">Nước khác</div>` + away.map(item).join("") : ""}`;
}
function wMain(n) {
  if (!n) return `<div class="muted">Chọn một ngách bên trái, hoặc bấm “+ Ngách mới”.</div>`;
  const others = W.data.niches.filter(x => x.niche !== n.niche);
  const tagRow = t => `<tr data-t="${esc(t.tag)}" class="${t.enabled ? "" : "off"}">
      <td><input type="checkbox" data-a="ten" ${t.enabled ? "checked" : ""} title="Bật / tạm dừng hashtag này"></td>
      <td><a href="#" data-a="topen">#${esc(t.tag)}</a> <small class="muted">${esc(t.source)}</small></td>
      <td class="n">${t.videos ? num(t.videos) + (t.recent ? ` <small class="muted">(${num(t.recent)} mới)</small>` : "") : `<small class="muted">chờ lượt thu thập tới</small>`}</td>
      <td class="n">${t.tt_videos != null ? `${kfmt(t.tt_videos)} <small class="muted">video</small>` : `<small class="muted">–</small>`}</td>
      <td><select class="input sm" data-a="tmove"><option value="">Chuyển sang…</option>${others.map(o => `<option value="${esc(o.niche)}">${esc(o.niche)}${o.region ? " · " + esc(rgName(o.region)) : ""}</option>`).join("")}</select></td>
      <td><button class="btn ghost sm" data-a="tdel" title="Bỏ theo dõi hashtag này">${I.x}</button></td></tr>`;
  return `<div class="row wedit">
      <label class="grow">Tên ngách<input class="input" id="wName" value="${esc(n.niche)}" placeholder="vd. Mẹo vặt, Rubik Mỹ"></label>
      <label>Nước<select class="input" id="wRegion">${rgOpts(n.region || "")}</select></label>
      ${n.draft ? "" : `<label class="chk" style="align-self:end"><input type="checkbox" id="wEn" ${n.enabled ? "checked" : ""}> Đang theo dõi</label>
      <button class="btn ghost sm" data-a="ndel" style="align-self:end">Xoá ngách</button>`}</div>
    ${n.mixed ? `<div class="warn">Ngách này có hashtag của nhiều nước. Chọn lại ô Nước để đưa cả ngách về một nước.</div>` : ""}
    ${n.region ? `<div class="muted" style="margin-top:6px">Ngách nước ngoài: dùng hashtag viết bằng tiếng nước đó. Video được chấm điểm riêng, xem bằng ô Nước, không gửi Telegram.</div>` : ""}
    <h4>Hashtag ${n.tags.length ? `<small class="muted">(${n.tags.length})</small>` : ""}</h4>
    ${n.tags.length ? `<div class="tscroll"><table class="ttable wtags"><thead><tr><th></th><th>Hashtag</th><th class="n">Video đã lấy</th><th class="n">Trên TikTok</th><th></th><th></th></tr></thead>
      <tbody>${n.tags.map(tagRow).join("")}</tbody></table></div>
      <div class="row" style="margin-top:6px"><span class="muted grow">“Trên TikTok” = tổng số video dùng hashtag. Hashtag càng lớn càng nhiều video, nhưng dễ lẫn nội dung không liên quan.</span>
      <button class="btn ghost sm" data-a="sizes">Cập nhật số trên TikTok</button></div>` : `<div class="muted">Chưa có hashtag. Thêm ở ô dưới hoặc bấm một gợi ý.</div>`}
    <div class="row" style="margin-top:10px"><input id="wAdd" class="input grow" placeholder="Thêm hashtag, nhiều cái cách nhau bằng dấu phẩy: skincare, duongda, #lamdep">
      <button class="btn primary sm" data-a="add">Thêm</button></div>
    <div class="warn" id="wErr" hidden></div>
    <h4>${I.bulb}Gợi ý hashtag</h4>
    <div class="muted" id="wSugNote">Đang tìm…</div><div class="chips" id="wSug"></div>
    <div class="row" style="margin-top:8px"><span class="muted grow" id="wOnlNote">Tìm thêm từ 30 video mới trên TikTok của một hashtag (2 lượt gọi TikTok).</span>
      <input id="wSeed" class="input" style="width:170px" placeholder="hashtag gốc" value="${esc(n.tags[0]?.tag || "")}">
      <button class="btn ghost sm" data-a="online">${I.search}Tìm trên TikTok</button></div>
    <div class="chips" id="wOnl" style="margin-top:6px"></div>`;
}
const sugChip = s => `<button class="chip sug" data-a="sadd" data-t="${esc(s.tag)}" title="Bấm để thêm vào ngách">+ #${esc(s.tag)}${s.guess ? ` <small>đoán từ tên</small>` : ` <small>${s.n} video${s.median_views ? " · " + kfmt(s.median_views) + " view" : ""}</small>`}</button>`;
async function loadSuggest(n) {
  const name = n.draft ? n.niche : n.niche;
  if (!name) { $("#wSugNote").textContent = "Đặt tên ngách để có gợi ý."; return; }
  const r = await call("v_w_suggest", name);
  if (wNiche() !== n) return;
  const items = r.items || [];
  $("#wSugNote").textContent = !items.length ? "Chưa có gợi ý. Thử “Tìm trên TikTok” bên dưới."
    : r.from === "data" ? "Hashtag hay đi kèm trên các video của ngách này mà bạn chưa theo dõi (số video · view trung vị). Bấm để thêm."
    : "Đoán từ tên ngách (chưa kiểm tra). Bấm để thêm, hoặc tìm trên TikTok cho chắc.";
  $("#wSug").innerHTML = items.map(sugChip).join("");
}
function renderWatch() {
  const n = wNiche();
  $("#wModalBox").classList.add("wide");
  $("#wModalBox").innerHTML = `<button class="x" data-a="close">×</button><h3>Theo dõi tự động</h3>
    <div class="muted">Mỗi lượt thu thập lấy ${W.data.pages} trang (~${W.data.pages * 20} video) của từng hashtag đang bật.
      Tự thu thập: <b>${S.settings.viral_auto ? "bật, mỗi " + S.settings.viral_interval_min + " phút" : "tắt"}</b> (Cài đặt → Săn viral).</div>
    <div class="wgrid"><div class="wside">${wSide()}</div><div class="wmain">${wMain(n)}</div></div>`;
  if (n) { loadSuggest(n); showOnline(n); }
}
function showOnline(n) {
  const o = W.onl; if (!o || o.niche !== (n.draft ? "" : n.niche) && o.niche !== n.niche) return;
  const have = new Set((n.tags || []).map(x => x.tag)), items = o.items.filter(s => !have.has(s.tag));
  $("#wSeed").value = o.seed;
  $("#wOnlNote").textContent = items.length ? `Hashtag hay đi kèm #${o.seed} trên TikTok (số video trong 30 · view trung vị):` : `Đã thêm hết gợi ý của #${o.seed}.`;
  $("#wOnl").innerHTML = items.map(sugChip).join("");
}
async function wAdd(text) {
  const n = wNiche(); if (!n || !text.trim()) return;
  const name = n.draft ? ($("#wName").value.trim()) : n.niche;
  if (!name) { $("#wErr").textContent = "Đặt tên ngách trước."; $("#wErr").hidden = false; $("#wName").focus(); return; }
  const r = await call("v_w_add", name, text, n.draft ? $("#wRegion").value : n.region);
  if (r.added?.length) { toast(`Đã thêm ${r.added.map(t => "#" + t).join(", ")} vào “${name}”`); W.draft = null; W.cur = name; await openWatch(); loadOverview(); }
  if (r.errors?.length) { $("#wErr").innerHTML = r.errors.map(esc).join("<br>"); $("#wErr").hidden = false; }
}
$("#vWatchBtn").onclick = () => openWatch();
$("#wModalBox").addEventListener("click", async e => {
  const el = e.target.closest("[data-a]"); if (!el) return;
  const a = el.dataset.a, n = wNiche(), t = el.closest("tr")?.dataset.t;
  if (a === "close") { $("#wModal").hidden = true; $("#wModalBox").classList.remove("wide"); return; }
  if (a === "pick") { W.draft = null; W.cur = el.dataset.n; renderWatch(); }
  if (a === "new") { W.draft = { niche: "", region: "", tags: [], draft: true }; renderWatch(); $("#wName").focus(); }
  if (a === "add") wAdd($("#wAdd").value);
  if (a === "sadd") { el.disabled = true; await wAdd(el.dataset.t); }
  if (a === "topen") { e.preventDefault(); call("open_url", "https://www.tiktok.com/tag/" + encodeURIComponent(t)); }
  if (a === "tdel" && confirm(`Bỏ theo dõi #${t}? Video đã lấy vẫn giữ lại.`)) { await call("v_watch_set", t, null, null, true); openWatch(); loadOverview(); }
  if (a === "ndel" && confirm(`Xoá ngách “${n.niche}” (${n.tags.length} hashtag)? Video đã lấy vẫn giữ lại.`)) {
    await call("v_w_delete", n.niche); W.cur = null; openWatch(false); loadOverview();
  }
  if (a === "sizes") {
    el.disabled = true; el.textContent = "Đang hỏi TikTok…";
    const r = await call("v_w_sizes", n.tags.map(x => x.tag));
    if (!r.ok) toast(r.error); openWatch();
  }
  if (a === "online") {
    const seed = $("#wSeed").value.trim() || n.niche; el.disabled = true; $("#wOnlNote").textContent = "Đang lấy 30 video của #" + seed + "…";
    const r = await call("v_w_online", seed, n.draft ? $("#wRegion").value : n.region);
    el.disabled = false;
    if (!r.ok) { $("#wOnlNote").textContent = "✗ " + r.error; return; }
    W.onl = { niche: n.draft ? ($("#wName").value.trim() || "") : n.niche, seed: r.seed, items: [{ tag: r.seed, n: 30 }, ...r.items] };
    showOnline(n);
    if (!r.items.length) $("#wOnlNote").textContent = `Không thấy hashtag nào hay đi kèm #${r.seed}.`;
  }
});
$("#wModalBox").addEventListener("keydown", e => { if (e.key === "Enter" && e.target.id === "wAdd") wAdd(e.target.value); });
$("#wModalBox").addEventListener("change", async e => {
  const n = wNiche(); if (!n) return;
  const id = e.target.id, a = e.target.dataset.a, t = e.target.closest("tr")?.dataset.t;
  if (id === "wName") {
    if (n.draft) { n.niche = e.target.value.trim(); return loadSuggest(n); }
    const r = await call("v_w_rename", n.niche, e.target.value);
    if (!r.ok) { toast(r.error); e.target.value = n.niche; return; }
    W.cur = e.target.value.trim(); toast(r.merged ? "Đã gộp vào ngách có sẵn" : "Đã đổi tên ngách"); openWatch(); loadOverview();
  }
  if (id === "wRegion") {
    if (n.draft) { n.region = e.target.value; return; }
    await call("v_niche_region", n.niche, e.target.value);
    toast(e.target.value ? `“${n.niche}” giờ tính là ${rgName(e.target.value)}` : `“${n.niche}” giờ tính là trong nước`); openWatch(); loadOverview();
  }
  if (id === "wEn") { await call("v_w_enable", n.niche, e.target.checked); toast(e.target.checked ? "Đã bật lại ngách" : "Đã tạm dừng ngách"); openWatch(); }
  if (a === "ten") { await call("v_watch_set", t, e.target.checked, null, false); openWatch(); }
  if (a === "tmove" && e.target.value) { await call("v_w_move", t, e.target.value); toast(`Đã chuyển #${t} sang “${e.target.value}”`); openWatch(); loadOverview(); }
});

// ---- settings: import + Windows task
function renderImport(im) {
  if (im.running) $("#impState").innerHTML = `${esc(im.msg || "")} <div class="progress"><i style="width:${im.pct || 0}%"></i></div>`;
  else if (im.error) $("#impState").textContent = "Lỗi: " + im.error;
  else if (im.result) {
    const c = im.result;
    $("#impState").textContent = `Đã nhập ${num(c.videos)} video mới, ${num(c.snapshots)} lần chụp số liệu, ${c.watch} hashtag theo dõi.`;
    V.impWatch = false; V.opened = false;
    if ($("#tab-viral").classList.contains("active")) viralOpen();
  }
  $("#impBtn").disabled = $("#vImportEmpty").disabled = !!im.running;
}
async function startImport() {
  let path = "";
  if (S.native) path = await call("v_pick_db");
  const r = await call("v_import", path);
  if (!r.ok) return toast(r.error);
  toast("Đang nhập " + r.path); V.impWatch = true;
  const t = setInterval(async () => {
    const o = await call("v_overview"); if (!o.ok) return;
    renderImport(o.import);
    if (!o.import.running) { clearInterval(t); renderImport(o.import); }
  }, 700);
}
$("#impBtn").onclick = startImport;
$("#vImportEmpty").onclick = startImport;
async function refreshViralSettings() {
  const o = await call("v_overview"); if (!o.ok) return;
  const t = o.task;
  $("#taskBtn").hidden = !t.supported;
  $("#taskBtn").textContent = t.enabled ? "Tắt" : "Bật"; $("#taskBtn").dataset.on = t.enabled ? "1" : "";
  $("#taskState").innerHTML = t.supported
    ? `Thu thập cả khi app đã tắt (task Windows “MutilDownlader Viral”): <b>${t.enabled ? "đang bật" : "tắt"}</b>.`
    : "Thu thập khi app đã tắt: chỉ có ở bản exe.";
  if (t.old_tvv) $("#taskState").innerHTML += ` <span style="color:var(--warn)">Task cũ TikTokViralCollector vẫn đang bật.</span>`;
}
$("#taskBtn").onclick = async () => {
  const on = !$("#taskBtn").dataset.on;
  const r = await call("v_task", on); toast(r.ok ? (on ? "Đã tạo task Windows" : "Đã xoá task Windows") : "Lỗi: " + r.error, 4000);
  refreshViralSettings();
};

// ---- sub views: trends, leaderboard, ideas
const TSTATUS = { boom: "Bùng nổ", new: "Mới xuất hiện", up: "Đang lên", flat: "Ổn định", down: "Hạ nhiệt" };
V.view = "video";
$$("#vView button").forEach(b => b.onclick = () => {
  $$("#vView button").forEach(x => x.classList.toggle("on", x === b));
  V.view = b.dataset.v;
  $("#vpVideo").hidden = V.view !== "video"; $("#vpOther").hidden = V.view === "video";
  renderView();
});
function renderView() {
  if (V.view === "sound" || V.view === "tag") return renderTrends(V.view);
  if (V.view === "rank") return renderLeaders();
  if (V.view === "ideas") return renderIdeas();
  if (V.view === "acc") return renderAccuracy();
}

const vsBadge = (x, basis) => x == null ? "–" : `<span class="vs ${x >= 2 ? "hot" : x >= 1 ? "ok" : x < 0.5 ? "low" : ""}" title="so với mức thường của kênh (${esc(basis)})">×${x >= 10 ? Math.round(x) : x.toFixed(1)}${x >= 2 ? " " + I.flame : ""}</span>`;
const dt = ts => ts ? new Date(ts * 1000).toLocaleString(Lang.locale, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";
const MY = { cur: "" };
async function renderMyList() {
  const r = await call("my_overview");
  const box = $("#myList");
  const warn = r.has_key ? "" : `<div class="warn">Cần YouTube API key (Cài đặt → YouTube) để thêm và cập nhật kênh.</div>`;
  if (!r.channels.length) { box.innerHTML = warn + `<div class="muted">Chưa có kênh nào. Dán link kênh ở trên rồi bấm “+ Thêm kênh”.</div>`; $("#myDetail").innerHTML = ""; return; }
  if (!r.channels.some(c => c.id === MY.cur)) MY.cur = r.channels[0].id;
  box.innerHTML = warn + `<div class="tscroll"><table class="ttable"><thead><tr><th>Kênh</th><th class="n">Người đăng ký</th><th class="n">Video 7 ngày</th><th class="n">View 7 ngày</th>
      <th class="n">Video 30 ngày</th><th class="n">View thường gặp*</th><th>Video tốt nhất 7 ngày</th><th></th></tr></thead><tbody>
    ${r.channels.map(c => `<tr class="tr ${c.id === MY.cur ? "cur" : ""}" data-c="${esc(c.id)}">
      <td><div class="row" style="gap:8px">${c.thumb ? `<img class="mythumb" style="border-radius:50%" referrerpolicy="no-referrer" src="${esc(c.thumb)}">` : ""}<b style="white-space:nowrap">${esc(c.title || c.url)}</b>
        ${c.url === r.profile_url ? `<small class="muted" title="Hồ sơ dùng cho Viết kịch bản">${I.pen}</small>` : ""}</div></td>
      <td class="n">${num(c.subs)}</td><td class="n">${c.n7}</td><td class="n">${num(c.views7)}</td><td class="n">${c.n30}</td>
      <td class="n">${c.median30 != null ? num(c.median30) : "–"}</td><td class="mytitle">${c.best ? esc(c.best.title) + ` <span class="muted">${num(c.best.views)}</span>` : "–"}</td>
      <td><button class="btn ghost sm" data-rm="${esc(c.id)}" title="Bỏ theo dõi">${I.x}</button></td></tr>`).join("")}</tbody></table></div>
    <div class="muted" style="margin-top:4px">* view trung vị của video đăng trong 30 ngày, đã ra ít nhất 3 ngày.</div>`;
  $$("#myList tr[data-c]").forEach(tr => tr.onclick = e => {
    if (e.target.closest("[data-rm]")) return;
    MY.cur = tr.dataset.c; $$("#myList tr[data-c]").forEach(x => x.classList.toggle("cur", x === tr)); renderMine();
  });
  $$("#myList [data-rm]").forEach(b => b.onclick = async () => {
    const c = r.channels.find(x => x.id === b.dataset.rm);
    if (!confirm(`Bỏ theo dõi kênh “${c.title}”? Số liệu đã lưu của kênh này sẽ bị xoá khỏi app (kênh trên YouTube không bị ảnh hưởng).`)) return;
    await call("my_remove", c.id); if (MY.cur === c.id) MY.cur = ""; renderMyList();
  });
  renderMine();
}
$("#myAdd").onclick = async () => {
  const url = $("#myUrl").value.trim(); if (!url) return toast("Dán link kênh trước");
  const b = $("#myAdd"); b.disabled = true; b.textContent = "Đang thêm…";
  const r = await call("my_add", url);
  b.disabled = false; b.textContent = "+ Thêm kênh";
  if (!r.ok) return toast(r.error, 6000);
  $("#myUrl").value = ""; MY.cur = r.id; toast(`Đã thêm kênh ${r.title}`); renderMyList();
};
$("#mySyncAll").onclick = async () => {
  const b = $("#mySyncAll"); b.disabled = true; b.textContent = "Đang cập nhật…";
  const r = await call("my_overview");
  for (const c of r.channels || []) await call("my_detail", c.id, true);
  b.disabled = false; b.textContent = "Cập nhật tất cả"; renderMyList();
};
const SG = { rows: [], showUsed: false, only: "", cid: "" };
async function renderSuggest(cid) {
  const box = $("#mySug"); if (!box) return;
  if (SG.cid !== cid) { SG.cid = cid; SG.only = ""; }
  const r = await call("my_suggest", cid, SG.showUsed, SG.only);
  if (MY.cur !== cid || !$("#mySug")) return;
  SG.rows = r.rows;
  const kw = r.keywords.map(k => `<span class="chip kwc ${SG.only === k.query ? "on" : ""}" data-q="${esc(k.query)}" title="Bấm để chỉ xem video của từ khoá này">${esc(k.query)}<button class="kwx" data-kw="${esc(k.query)}" title="Bỏ từ khoá">×</button></span>`).join("");
  box.innerHTML = `<div class="card" style="margin-top:12px">
    <div class="row"><b class="grow">${I.target}Gợi ý cho kênh</b><label class="muted"><input type="checkbox" id="sgUsed" ${SG.showUsed ? "checked" : ""}> Hiện cả video đã dùng</label>
      <button class="btn ghost sm" id="sgSearch" title="Tìm Shorts mới trên YouTube theo từng từ khoá">Tìm thêm ngay</button></div>
    <div class="phr" style="align-items:center"><span class="muted">Từ khoá:</span>${kw || `<span class="muted">chưa có</span>`}
      <input class="input" id="sgKw" style="width:170px;padding:4px 8px" placeholder="thêm từ khoá…"><button class="btn ghost sm" id="sgAdd">Thêm</button></div>
    <div class="muted" style="margin:8px 0">Lấy từ tiêu đề các video của kênh (sửa thoải mái). App tìm trong video TikTok/YouTube đã thu thập 7 ngày qua,
      và mỗi 12 giờ tự tìm thêm Shorts trên YouTube theo từng từ khoá (100 đơn vị quota mỗi từ).
      <b>Độ hợp kênh</b> = 50% khớp chủ đề + 40% Viral Score + 10% độ dài gần ${r.usual_seconds ? r.usual_seconds + " giây" : "video của kênh"}.
      ${r.searched ? "Lần tìm gần nhất " + esc(dt(r.searched)) + "." : ""} Nên dùng làm ý tưởng / nguyên liệu và làm lại theo cách của bạn: đăng lại nguyên video dễ bị tính là nội dung tái sử dụng.</div>
    <div class="muted" style="margin-bottom:6px">${r.only ? `Chỉ “${esc(r.only)}” (bấm lại để bỏ lọc) · ` : ""}${num(r.total)} video khớp${r.total > r.rows.length ? `, hiện ${r.rows.length} hợp nhất` : ""}</div>
    <div class="sglist">${r.rows.map(v => `<div class="sg ${v.used ? "used" : ""}" data-id="${esc(v.id)}">
      <div class="sgc">${v.cover_url ? `<img loading="lazy" referrerpolicy="no-referrer" src="${esc(v.cover_url)}" onerror="this.remove()">` : ""}<span class="fit" title="Độ hợp kênh">${v.fit}</span></div>
      <div class="sgb"><div class="vdesc" title="${esc(v.description)}">${esc(v.description || "(không có mô tả)")}</div>
        <div class="muted">${v.platform === "youtube" ? "YouTube" : "TikTok"} · @${esc(v.handle || "")} · ${ageText(v.age_h)}${v.duration_ms ? " · " + Math.round(v.duration_ms / 1000) + "s" : ""}</div>
        <div class="muted"><b>${num(v.views)}</b> view · ${num(v.velocity)}/giờ · Viral <b class="${scoreCls(v.score)}">${Math.round(v.score)}</b> · khớp: ${v.matched.map(esc).join(", ")}</div>
        <div class="vacts">${v.used ? `<span class="tag utag">${I.check}Đã dùng</span>` : ""}${v.downloaded ? `<span class="dl">Đã tải</span>` : ""}<button class="btn primary sm" data-a="dl">${v.downloaded ? "Tải lại" : "Tải"}</button>
          <button class="btn ghost sm" data-a="detail" title="Chi tiết, phân tích, viết kịch bản">${I.pen}</button><button class="btn ghost sm" data-a="open">Mở</button>
          <button class="btn ghost sm" data-a="used">${v.used ? "Bỏ đánh dấu" : "Đã dùng"}</button></div></div></div>`).join("") ||
      `<div class="muted">Chưa có video nào khớp. Thêm từ khoá hoặc bấm “Tìm thêm ngay”.</div>`}</div></div>`;
  $("#sgUsed").onchange = e => { SG.showUsed = e.target.checked; renderSuggest(cid); };
  const addKw = async () => {
    const q = $("#sgKw").value.trim(); if (!q) return;
    const x = await call("my_kw", cid, q, true); if (!x.ok) return toast(x.error);
    renderSuggest(cid);
  };
  $("#sgAdd").onclick = addKw;
  $("#sgKw").onkeydown = e => { if (e.key === "Enter") addKw(); };
  $$("#mySug .kwc").forEach(c => c.onclick = e => {
    if (e.target.closest(".kwx")) return;
    SG.only = SG.only === c.dataset.q ? "" : c.dataset.q; renderSuggest(cid);
  });
  $$("#mySug .kwx").forEach(b => b.onclick = async () => {
    if (SG.only === b.dataset.kw) SG.only = ""; await call("my_kw", cid, b.dataset.kw, false); renderSuggest(cid); });
  $("#sgSearch").onclick = async () => {
    const n = r.keywords.length;
    if (!n) return toast("Thêm từ khoá trước");
    if (!confirm(`Tìm Shorts mới trên YouTube cho ${n} từ khoá? Tốn khoảng ${n * 100} đơn vị quota (miễn phí, giới hạn 10.000/ngày).`)) return;
    const b = $("#sgSearch"); b.disabled = true; b.textContent = "Đang tìm…";
    const x = await call("my_search", cid);
    if (!x.ok) { toast(x.error, 6000); b.disabled = false; b.textContent = "Tìm thêm ngay"; return; }
    toast(`Tìm được ${x.found} Shorts`); renderSuggest(cid);
  };
  $("#mySug .sglist").onclick = async e => {
    const el = e.target.closest(".sg"), a = e.target.closest("[data-a]")?.dataset.a; if (!el || !a) return;
    const v = SG.rows.find(x => x.id === el.dataset.id);
    if (a === "dl") queue([v.url]);
    else if (a === "open") call("open_url", v.url);
    else if (a === "detail") openDetail(v.id);
    else if (a === "used") {
      setUsed((await call("my_used", cid, v.id, !v.used)).used);
      toast(v.used ? "Đã bỏ đánh dấu" : "Đã đánh dấu đã dùng: ẩn khỏi gợi ý"); renderSuggest(cid);
    }
  };
}
async function renderMine(sync) {
  const box = $("#myDetail"), cid = MY.cur;
  if (!cid) { box.innerHTML = ""; return; }
  if (sync) { const b = $("#myRun"); if (b) { b.disabled = true; b.textContent = "Đang cập nhật…"; } }
  else box.innerHTML = `<div class="card muted" style="margin-top:12px">Đang tải…</div>`;
  const r = await call("my_detail", cid, !!sync);
  if (MY.cur !== cid) return;
  if (!r.ok) { box.innerHTML = `<div class="card" style="margin-top:12px">${esc(r.error || "Lỗi")}</div>`; return; }
  const vids = r.videos.slice(0, 60);
  box.innerHTML = `<div class="card" style="margin-top:12px"><div class="row"><b class="grow">${esc(r.info.title || "Kênh")}</b>
      <span class="muted">${r.synced ? "Cập nhật " + esc(dt(r.synced)) : ""}</span><button class="btn ghost sm" id="myRun">Cập nhật ngay</button></div>
    ${r.error ? `<div style="color:var(--err);margin-top:6px">${esc(r.error)}</div>` : ""}
    <div class="mystats">
      <div><b>${r.week_count}</b><span>video 7 ngày qua</span></div>
      <div><b>${num(r.week_views)}</b><span>view của các video đó</span></div>
      <div><b>${r.median24 != null ? num(r.median24) : "–"}</b><span>view thường gặp sau 24 giờ${r.n24 ? ` (${r.n24} video)` : ""}</span></div>
      <div><b>${r.median48 != null ? num(r.median48) : "–"}</b><span>sau 48 giờ${r.n48 ? ` (${r.n48} video)` : ""}</span></div>
      <div><b>${r.median_total != null ? num(r.median_total) : "–"}</b><span>tổng view thường gặp (video ≥ 3 ngày)</span></div>
    </div>
    <div class="muted">App chụp số liệu các video đăng trong 14 ngày ở mỗi lượt thu thập tự động, nên cột 24 giờ / 48 giờ sẽ đầy dần với các video đăng từ hôm nay. “So với thường”: video mới so với mức 24/48 giờ thường gặp; video cũ so với ~10 video đăng gần nó (để không bị lệch vì kênh lớn dần).</div></div>
  <div id="mySug"></div>
  <div class="card" style="margin-top:12px"><b>Video gần đây</b>
    <div class="tscroll"><table class="ttable"><thead><tr><th></th><th>Tiêu đề</th><th>Đăng</th><th class="n">View</th><th class="n">Sau 24 giờ</th><th class="n">Sau 48 giờ</th><th class="n">So với thường</th></tr></thead><tbody>
    ${vids.map(v => `<tr class="tr" data-id="${esc(v.id)}"><td>${v.thumb ? `<img class="mythumb" loading="lazy" referrerpolicy="no-referrer" src="${esc(v.thumb)}">` : ""}</td>
      <td class="mytitle">${esc(v.title)}</td><td class="muted">${esc(dt(v.published_ts))}</td><td class="n">${num(v.views)}</td>
      <td class="n">${v.v24 != null ? num(v.v24) : "–"}</td><td class="n">${v.v48 != null ? num(v.v48) : "–"}</td><td class="n">${vsBadge(v.vs, v.vs_basis)}</td></tr>`).join("")}
    </tbody></table></div></div>
  <div class="card" style="margin-top:12px"><b>Cụm từ trong tiêu đề</b> <span class="muted">· ${r.settled} video ≥ 3 ngày tuổi, mỗi video so với ~10 video đăng gần nó</span>
    <div class="phr">${r.top_phrases.length ? r.top_phrases.map(p => `<span class="chip up" title="${p.n} video, view trung vị ${num(p.median)}">“${esc(p.phrase)}” ×${p.lift} · ${p.n} video</span>`).join("") : `<span class="muted">Chưa đủ dữ liệu.</span>`}</div>
    ${r.low_phrases.length ? `<div class="muted" style="margin-top:8px">Thường kém hơn:</div><div class="phr">${r.low_phrases.map(p => `<span class="chip down" title="${p.n} video">“${esc(p.phrase)}” ×${p.lift} · ${p.n} video</span>`).join("")}</div>` : ""}
    <div class="muted" style="margin-top:8px">Mỗi cụm chỉ có 3–12 video nên đây là gợi ý, chưa phải kết luận. Nút Viết kịch bản tự dùng các cụm hiệu quả này khi đặt tiêu đề.</div>
    <h4>Giờ đăng (giờ Việt Nam)</h4>
    <div class="tscroll"><table class="ttable"><thead><tr><th>Khung giờ</th><th class="n">Số video</th><th class="n">View trung vị</th><th class="n">So với video đăng gần đó</th></tr></thead><tbody>
    ${r.hours.map(h => `<tr><td>${h.slot}</td><td class="n">${h.n}</td><td class="n">${num(h.median)}</td><td class="n">×${h.lift}</td></tr>`).join("")}</tbody></table></div>
    ${r.hours.length && r.hours.every(h => h.lift >= 0.85 && h.lift <= 1.15) ? `<div class="muted" style="margin-top:6px">Giờ đăng hiện chưa tạo khác biệt rõ: nội dung và tiêu đề quan trọng hơn.</div>` : ""}</div>`;
  $("#myRun").onclick = () => renderMine(true);
  renderSuggest(cid);
  $$("#myDetail tr[data-id]").forEach(tr => tr.onclick = () => call("open_url", "https://www.youtube.com/watch?v=" + tr.dataset.id));
}

const rhoText = r => r == null ? "–" : r >= 0.6 ? "mạnh" : r >= 0.4 ? "khá" : r >= 0.2 ? "yếu" : "gần như không";
const rhoBar = r => r == null ? "–" : `<span class="rbar"><i style="width:${Math.max(0, Math.round(r * 100))}%"></i></span> ${r.toFixed(2)}`;
const pct = x => x == null ? "–" : Math.round(x * 100) + "%";
async function renderAccuracy(poll) {
  const box = $("#vpOther");
  const r = await call("v_backtest", false);
  if (V.view !== "acc") return;
  const job = r.job, res = r.result, minScore = +((S.settings || {}).tg_min_score ?? 96);
  let html = `<div class="card" style="margin-top:12px"><div class="row"><b class="grow">${I.target}Viral Score có đoán đúng không?</b>
      <span class="muted" id="btMsg">${job.running ? esc(job.msg) : job.error ? "✗ " + esc(job.error) : res ? "Lần chấm gần nhất: " + esc(hm(Date.parse(res.at) / 1000)) : ""}</span>
      <button class="btn ${res ? "ghost" : "primary"} sm" id="btRun" ${job.running ? "disabled" : ""}>${job.running ? "Đang chấm…" : res ? "Chấm lại" : "Chấm ngay"}</button></div>
    <div class="muted" style="margin-top:6px">Tính lại điểm của từng video <b>chỉ bằng số liệu có tới lúc đó</b> (video ≤ 7 ngày tuổi), rồi so với số view nó thật sự tăng thêm sau đó: <b>TikTok 48 giờ</b> (mốc mỗi 12 giờ), <b>YouTube 24 giờ</b> (mốc mỗi 6 giờ, vì YouTube được thu thập dày hơn và Shorts lên nhanh). Không gọi mạng, không tốn tiền; mất khoảng 30–60 giây.</div></div>`;
  for (const [plat, d] of Object.entries(res?.platforms || {})) {
    const oh = d.out_h || 48, sc = d.features.find(f => f.key === "score"), best = [...d.features].sort((a, b) => (b.rho ?? -1) - (a.rho ?? -1))[0];
    const rows = d.thresholds.map(t => `<tr class="${t.t === minScore ? "cur" : ""}"><td>≥ ${t.t}${t.t === minScore ? " <small class='muted'>(Telegram đang dùng)</small>" : ""}</td>
      <td class="n">${t.per_day}</td><td class="n">${pct(t.precision)}</td><td class="n">${pct(t.recall)}</td><td class="n">${t.lift != null ? "×" + t.lift : "–"}</td></tr>`).join("");
    html += `<div class="card" style="margin-top:12px"><b>${plat === "youtube" ? "YouTube" : "TikTok"}</b>
      <span class="muted"> · ${d.n} video có kết quả · ${d.days} ngày dữ liệu · "bùng" = top 20% tăng view (≥ ${num(Math.round(d.hit_min))} view / ${oh} giờ)</span>
      ${d.days < 3 ? `<div class="btwarn">Mới có ${d.days} ngày dữ liệu: đây là kết quả <b>sơ bộ</b>. Nhóm điểm cao còn rất ít video, và cột "Video / ngày" đang bị đội lên vì lần chấm đầu gom cả video có sẵn. Chấm lại sau vài ngày để có số chắc hơn.</div>` : ""}
      <div class="btv">Điểm càng cao thì ${oh} giờ sau càng tăng nhiều view: tương quan <b>${rhoText(sc.rho)}</b> (${sc.rho ?? "–"}).
        Trong 100 video bất kỳ có ${Math.round(d.base_rate * 100)} video "bùng".
        ${best.key !== "score" ? `<br>Riêng chỉ số <b>${esc(best.label)}</b> đoán đúng hơn cả Viral Score (${best.rho}).` : ""}</div>
      <h4>Theo nhóm điểm</h4><div class="tscroll"><table class="ttable"><thead><tr><th>Điểm lúc đó</th><th class="n">Số video</th><th class="n">View tăng ${oh} giờ (trung vị)</th><th class="n">Tỉ lệ "bùng"</th></tr></thead><tbody>
        ${d.buckets.map(b => `<tr><td>${b.label}</td><td class="n">${b.n}</td><td class="n">${b.median_gain != null ? num(Math.round(b.median_gain)) : "–"}</td><td class="n">${pct(b.hit_rate)}</td></tr>`).join("")}</tbody></table></div>
      <h4>Chọn ngưỡng cảnh báo</h4><div class="tscroll"><table class="ttable"><thead><tr><th>Ngưỡng điểm</th><th class="n">Video / ngày</th><th class="n">Trúng (bùng thật)</th><th class="n">Bắt được (trên tổng số bùng)</th><th class="n">So với chọn ngẫu nhiên</th></tr></thead><tbody>${rows}</tbody></table></div>
      <h4>Chỉ số nào đoán đúng nhất</h4><div class="tscroll"><table class="ttable"><thead><tr><th>Chỉ số</th><th>Với số view tăng thêm</th><th>Với mức tăng theo tỉ lệ <small class="muted">(video nhỏ bật lên)</small></th></tr></thead><tbody>
        ${d.features.map(f => `<tr><td>${esc(f.label)}</td><td>${rhoBar(f.rho)}</td><td>${rhoBar(f.rho_rel)}</td></tr>`).join("")}</tbody></table></div>
      <div class="muted" style="margin-top:8px">Lưu ý: app chụp lại chủ yếu video điểm cao, nên video điểm thấp có ít kết quả hơn. Số liệu sẽ chắc hơn khi dữ liệu dài thêm.</div></div>`;
  }
  if (res && !Object.keys(res.platforms).length) html += `<div class="card muted" style="margin-top:12px">Chưa đủ dữ liệu: cần video được chụp lại sau lần đầu (TikTok 36–72 giờ, YouTube 18–36 giờ).</div>`;
  box.innerHTML = html;
  $("#btRun").onclick = async () => { await call("v_backtest", true); renderAccuracy(true); };
  if (job.running) setTimeout(() => V.view === "acc" && renderAccuracy(true), 1500);
}
const thumb = (url, cls = "ph") => url ? `<img loading="lazy" referrerpolicy="no-referrer" src="${esc(url)}" onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'${cls}'}))">` : `<div class="${cls}"></div>`;
const spark = d => { const m = Math.max(1, ...d); return `<span class="spark" title="Video mới mỗi ngày (7 ngày, cũ → mới): ${d.join(", ")}">${d.map(x => `<i style="height:${Math.max(1, Math.round(22 * x / m))}px"></i>`).join("")}</span>`; };

async function renderTrends(kind) {
  const box = $("#vpOther");
  const niche = V.trendNiche || "";
  box.innerHTML = `<div class="card" style="margin-top:12px"><div class="row">
      <b class="grow">${kind === "sound" ? "Âm thanh" : "Hashtag"} sắp trend</b>
      <label class="muted">Trong ngách <select id="tNiche" class="input" style="width:200px;display:inline-block">
        <option value="">Tất cả ngách</option>${(V.ov?.niches || []).map(n => `<option ${n.niche === niche ? "selected" : ""} value="${esc(n.niche)}">${esc(n.niche)}</option>`).join("")}</select></label></div>
    <div class="muted" style="margin-top:6px">Xếp theo tốc độ được dùng: số video mới mỗi ngày trong dữ liệu đã thu thập (7 ngày), và khi có thì theo số video toàn TikTok tăng/ngày (cần 2 lượt thu thập cách nhau ≥1,5 giờ). Bấm một dòng để xem video tiêu biểu.</div>
    <div id="tBody" class="muted" style="margin-top:10px">Đang tính…</div></div>`;
  $("#tNiche").onchange = e => { V.trendNiche = e.target.value; renderTrends(kind); };
  const r = await call("v_trends", kind, niche);
  if (!r.ok) return ($("#tBody").textContent = r.error);
  if (!r.rows.length) return ($("#tBody").textContent = "Chưa đủ dữ liệu trong 7 ngày gần đây.");
  $("#tBody").outerHTML = `<div class="tscroll"><table class="ttable"><thead><tr><th>${kind === "sound" ? "Âm thanh" : "Hashtag"}</th><th>Trạng thái</th>
      <th class="n">Hôm nay</th><th>7 ngày</th><th class="n">Toàn TikTok</th><th class="n">+video/ngày</th><th class="n">%/ngày</th>
      <th class="n">Video · kênh</th><th class="n">View/giờ</th></tr></thead><tbody>${r.rows.map((t, i) => `
      <tr class="tr" data-i="${i}"><td><b>${esc(t.label)}</b></td><td><span class="badge ${t.status}">${TSTATUS[t.status]}</span></td>
      <td class="n">${t.recent}</td><td>${spark(t.daily)}</td><td class="n">${t.total != null ? num(t.total) : "–"}</td>
      <td class="n">${t.per_day != null ? (t.per_day > 0 ? "+" : "") + num(t.per_day) : "–"}</td><td class="n">${t.pct_day != null ? t.pct_day + "%" : "–"}</td>
      <td class="n">${t.videos} · ${t.creators}</td><td class="n">${num(t.vph)}</td></tr>`).join("")}</tbody></table></div>
    <div class="muted" style="margin-top:6px">Hiện ${r.rows.length}/${r.total}.</div>`;
  $$("#vpOther tr.tr").forEach(tr => tr.onclick = async () => {
    const nx = tr.nextElementSibling;
    if (nx && nx.classList.contains("texp")) return nx.remove();
    const t = r.rows[+tr.dataset.i];
    const vids = await call("v_trend_videos", t.top_ids);
    tr.insertAdjacentHTML("afterend", `<tr class="texp"><td colspan="9"><div class="row"><span class="muted grow">Video tiêu biểu dùng ${esc(t.label)}</span>
      <button class="btn ghost sm" data-u="${esc(t.url)}">Mở trên TikTok</button></div>
      <div class="mini">${(vids.rows || []).map(v => `<div class="m" data-id="${esc(v.id)}">${thumb(v.cover_url)}<b>${Math.round(v.score)}</b> · ${num(v.views)} view<br>@${esc(v.handle || "")}</div>`).join("")}</div></td></tr>`);
    const ex = tr.nextElementSibling;
    ex.querySelector("[data-u]").onclick = e => { e.stopPropagation(); call("open_url", e.target.dataset.u); };
    ex.querySelectorAll(".m").forEach(m => m.onclick = () => openDetail(m.dataset.id));
  });
}

async function renderLeaders() {
  const box = $("#vpOther");
  box.innerHTML = `<div class="muted" style="margin:12px 0">Mỗi video chỉ so với video cùng ngách (điểm trong ngách), nên ngách nhỏ không bị ngách lớn lấn át. Ngách cần ≥ 10 video.</div><div class="lb" id="lb">Đang tính…</div>`;
  const r = await call("v_leaders");
  if (!r.ok) return ($("#lb").textContent = r.error);
  $("#lb").innerHTML = r.niches.map(n => `<div class="card"><h4><span>${esc(n.niche)}</span><span class="muted">${num(n.size)} video</span></h4>
    ${n.rows.map((v, i) => `<div class="lbrow" data-id="${esc(v.id)}"><b>#${i + 1}</b>${thumb(v.cover_url)}
      <div><div class="d">${esc(v.description || "")}</div><div class="muted">@${esc(v.handle || "")} · ${num(v.views)} view · ${num(v.velocity)}/giờ ${TREND[v.trend] || ""}</div></div>
      <span class="score ${scoreCls(v.niche_score)}" style="position:static">${Math.round(v.niche_score)}</span></div>`).join("")}</div>`).join("")
    || `<div class="muted">Chưa có ngách nào đủ 10 video.</div>`;
  $$("#lb .lbrow").forEach(x => x.onclick = () => openDetail(x.dataset.id));
}

async function renderIdeas() {
  const box = $("#vpOther");
  if (!$("#iQ")) box.innerHTML = `<div class="row" style="margin:12px 0"><input id="iQ" class="input grow" placeholder="Tìm trong sổ ý tưởng">
      <button class="btn primary sm" id="iNew">${I.plus}Ý tưởng mới</button><button class="btn ghost sm" id="iMd">Xuất Markdown</button></div>
    <div class="kanban" id="kb"></div>`;
  const r = await call("v_ideas", $("#iQ").value.trim());
  if (!r.ok) return toast(r.error);
  const cols = ["idea", "doing", "done"];
  $("#kb").innerHTML = cols.map((st, ci) => {
    const items = r.rows.filter(i => i.status === st);
    return `<div class="kcol"><h4>${IDEA_LABEL[st]} (${items.length})</h4>${items.map(i => `
      <div class="icard" data-id="${i.id}">${i.video_id ? `<span data-a="vid" data-v="${esc(i.video_id)}">${thumb(i.cover_url)}</span>` : "<span></span>"}
        <div><div class="t">${esc(i.title)}</div>${i.handle ? `<div class="muted">@${esc(i.handle)}</div>` : ""}<div class="no">${esc(i.note || "")}</div></div>
        <div class="acts">${ci > 0 ? `<button data-a="left" title="Lùi trạng thái">◀</button>` : ""}${ci < 2 ? `<button data-a="right" title="Chuyển tiếp">▶</button>` : ""}
          <button data-a="edit">Sửa</button></div></div>`).join("") || `<div class="muted">Trống</div>`}</div>`;
  }).join("");
  const byId = id => r.rows.find(i => i.id == id);
  $("#kb").onclick = async e => {
    const a = e.target.closest("[data-a]")?.dataset.a; const c = e.target.closest(".icard"); if (!a || !c) return;
    const it = byId(c.dataset.id);
    if (a === "vid") return openDetail(e.target.closest("[data-a]").dataset.v);
    if (a === "left" || a === "right") {
      const k = cols.indexOf(it.status) + (a === "right" ? 1 : -1);
      await call("v_idea_update", it.id, { status: cols[k] }); renderIdeas();
    }
    if (a === "edit") editIdea(it);
  };
  $("#iQ").oninput = () => { clearTimeout(V.iqT); V.iqT = setTimeout(renderIdeas, 250); };
  $("#iNew").onclick = () => editIdea(null);
  $("#iMd").onclick = async () => { const p = await call("v_ideas_export"); toast("Đã lưu " + p, 4000); call("reveal", p); };
}

function editIdea(it) {
  $("#iModalBox").innerHTML = `<button class="x" data-a="close">×</button><h3>${it ? "Sửa ý tưởng" : "Ý tưởng mới"}</h3>
    <label class="muted">Tên<input id="ieT" class="input" value="${esc(it?.title || "")}"></label>
    <label class="muted" style="display:block;margin-top:8px">Trạng thái<select id="ieS" class="input">
      ${Object.entries(IDEA_LABEL).map(([k, l]) => `<option value="${k}" ${it?.status === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    <label class="muted" style="display:block;margin-top:8px">Ghi chú<textarea id="ieN" class="input" style="min-height:140px">${esc(it?.note || "")}</textarea></label>
    <div class="row end">${it ? `<button class="btn ghost sm" data-a="del" style="margin-right:auto;color:var(--err)">Xoá</button>` : ""}
      <button class="btn ghost sm" data-a="close">Huỷ</button><button class="btn primary sm" data-a="save">Lưu</button></div>`;
  $("#iModal").hidden = false; $("#ieT").focus();
  $("#iModalBox").onclick = async e => {
    const a = e.target.closest("[data-a]")?.dataset.a;
    if (a === "close") $("#iModal").hidden = true;
    if (a === "del") { const r = await call("v_idea_delete", it.id); $("#iModal").hidden = true; renderIdeas(); toastUndo("Đã chuyển ý tưởng vào Thùng rác.", r.ids); }
    if (a === "save") {
      const f = { title: $("#ieT").value.trim(), note: $("#ieN").value, status: $("#ieS").value };
      if (!f.title) return toast("Nhập tên ý tưởng");
      if (it) await call("v_idea_update", it.id, f); else await call("v_idea_add", f.title, f.note, "", f.status);
      $("#iModal").hidden = true; renderIdeas();
    }
  };
}

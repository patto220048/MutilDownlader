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
function fmtBytes(n) {
  if (!n) return "";
  const u = ["B", "KB", "MB", "GB"]; let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return n.toFixed(i ? 1 : 0) + " " + u[i];
}
function toast(msg, ms = 2200) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), ms);
}

// ---------- tabs ----------
$$(".nav").forEach(b => b.onclick = () => {
  $$(".nav").forEach(x => x.classList.toggle("active", x === b));
  $$(".tab").forEach(x => x.classList.toggle("active", x.id === "tab-" + b.dataset.tab));
  if (b.dataset.tab === "hist") loadHistory();
  if (b.dataset.tab === "set") call("ytdlp_version").then(v => ($("#ytv").textContent = v));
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
async function addText(text, force = $("#force").checked) {
  if (!text.trim()) return toast("Chưa có link.");
  const r = await call("add", text, force);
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
function jobHtml(j) {
  const label = S.labels[j.platform] || j.platform;
  const thumb = j.thumb ? `<img referrerpolicy="no-referrer" src="${esc(j.thumb)}" onerror="this.remove()">` : "";
  let sub = "";
  if (j.status === "running" && j.total) sub = `${fmtBytes(j.done)} / ${fmtBytes(j.total)}${j.speed ? " · " + fmtBytes(j.speed) + "/s" : ""}`;
  else if (j.status === "running" && j.done) sub = fmtBytes(j.done);
  const note = j.note || sub;
  const file = (j.files || [])[0];
  const acts = [];
  if (ACTIVE.has(j.status)) acts.push(`<button class="ic" data-a="pause" title="Tạm dừng">⏸</button>`, `<button class="ic" data-a="cancel" title="Huỷ">✕</button>`);
  if (["paused", "failed", "cancelled"].includes(j.status)) acts.push(`<button class="ic" data-a="resume" title="${j.status === "paused" ? "Tiếp tục" : "Thử lại"}">↻</button>`);
  if (file) acts.push(`<button class="ic" data-a="open" title="Mở file">▶</button>`, `<button class="ic" data-a="reveal" title="Mở thư mục chứa">📁</button>`);
  if (!ACTIVE.has(j.status)) acts.push(`<button class="ic" data-a="remove" title="Xoá khỏi danh sách">🗑</button>`);
  return `<div class="thumb">${thumb || esc(label[0] || "?")}</div>
  <div class="meta">
    <div class="title" title="${esc(j.title || j.url)}">${esc(j.title || j.url)}</div>
    <div class="sub"><span class="tag ${esc(j.platform)}">${esc(label)}</span><span class="st ${j.status}">${STATUS[j.status] || j.status}${j.status === "running" && j.total ? " " + j.pct + "%" : ""}</span><span class="note">${esc(note)}</span></div>
    ${j.status === "failed" ? `<div class="err">${esc(j.hint || "")} ${esc((j.error || "").slice(0, 220))}</div>` : ""}
    <div class="bar"><i style="width:${j.status === "done" || j.status === "skipped" ? 100 : j.pct}%"></i></div>
  </div>
  <div class="acts">${acts.join("")}</div>`;
}

function renderJob(j) {
  let el = document.getElementById("job-" + j.id);
  if (!el) {
    el = document.createElement("div");
    el.id = "job-" + j.id;
    const list = $("#jobs");
    const after = [...list.children].find(c => +c.id.slice(4) < j.id);
    list.insertBefore(el, after || null);
  }
  el.className = "job " + j.status;
  el.innerHTML = jobHtml(j);
}

$("#jobs").addEventListener("click", e => {
  const b = e.target.closest("button[data-a]"); if (!b) return;
  const id = +b.closest(".job").id.slice(4); const j = S.jobs.get(id); const a = b.dataset.a;
  if (a === "open") call("open_file", j.files[0]);
  else if (a === "reveal") call("reveal", j.files[0]);
  else call(a, id).then(kick);
});

function refreshCounts() {
  const all = [...S.jobs.values()];
  const active = all.filter(j => ACTIVE.has(j.status)).length;
  const done = all.filter(j => j.status === "done").length;
  const failed = all.filter(j => j.status === "failed").length;
  $("#counts").textContent = all.length ? `${active} đang chạy/chờ · ${done} xong${failed ? ` · ${failed} lỗi` : ""}` : "";
  $("#badge").hidden = !active; $("#badge").textContent = active;
  $("#empty").hidden = all.length > 0;
}

function applyChanges(r) {
  for (const id of r.removed || []) { S.jobs.delete(id); document.getElementById("job-" + id)?.remove(); }
  for (const j of r.jobs || []) { S.jobs.set(j.id, j); renderJob(j); }
  S.rev = r.rev;
  refreshCounts();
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
$("#btnClear").onclick = () => call("clear_finished").then(kick);
$("#btnOpenDir").onclick = () => call("open_folder");

// ---------- history ----------
let histTimer;
$("#histQ").addEventListener("input", () => { clearTimeout(histTimer); histTimer = setTimeout(loadHistory, 250); });
async function loadHistory() {
  const rows = await call("history", $("#histQ").value);
  $("#histCount").textContent = `${rows.length} mục`;
  $("#hist").innerHTML = rows.map((h, i) => `
    <div class="job done" data-i="${i}">
      <div class="thumb">${h.thumb ? `<img referrerpolicy="no-referrer" src="${esc(h.thumb)}" onerror="this.remove()">` : ""}</div>
      <div class="meta"><div class="title" title="${esc(h.title)}">${esc(h.title || h.url)}</div>
        <div class="sub"><span class="tag ${esc(h.platform)}">${esc(S.labels[h.platform] || h.platform)}</span>
        <span>${new Date(h.finished * 1000).toLocaleString("vi-VN")}</span><span class="note">${esc(h.url)}</span></div></div>
      <div class="acts">
        ${h.files[0] ? `<button class="ic" data-a="open" title="Mở file">▶</button><button class="ic" data-a="reveal" title="Mở thư mục chứa">📁</button>` : ""}
        <button class="ic" data-a="again" title="Tải lại">↻</button>
        <button class="ic" data-a="del" title="Xoá khỏi lịch sử">🗑</button>
      </div></div>`).join("") || `<div class="empty">Chưa có lịch sử.</div>`;
  $("#hist").onclick = e => {
    const b = e.target.closest("button[data-a]"); if (!b) return;
    const h = rows[+b.closest(".job").dataset.i];
    if (b.dataset.a === "open") call("open_file", h.files[0]);
    if (b.dataset.a === "reveal") call("reveal", h.files[0]);
    if (b.dataset.a === "again") call("redownload", h.url).then(() => { toast("Đã thêm vào hàng đợi"); kick(); });
    if (b.dataset.a === "del") call("delete_history", h.platform, h.media_id).then(loadHistory);
  };
}

// ---------- settings ----------
const form = $("#settings");
function fillSettings(s) {
  for (const el of form.elements) {
    if (!el.name || !(el.name in s)) continue;
    if (el.type === "checkbox") el.checked = !!s[el.name]; else el.value = s[el.name];
  }
}
function readSettings() {
  const v = {};
  for (const el of form.elements) {
    if (!el.name) continue;
    v[el.name] = el.type === "checkbox" ? el.checked : el.type === "number" ? Number(el.value) : el.value.trim();
  }
  return v;
}
function setFfmpeg(ok) {
  $("#warnFfmpeg").hidden = ok;
  $("#ffState").textContent = ok ? "✓ đã tìm thấy" : "✗ chưa có";
}
$("#btnSave").onclick = async () => {
  const r = await call("save_settings", readSettings());
  S.settings = r.settings; setFfmpeg(r.ffmpeg);
  $("#saved").textContent = "Đã lưu ✓"; setTimeout(() => ($("#saved").textContent = ""), 2000);
};
$("#pickDir").onclick = async () => {
  if (!S.native) return toast("Hãy gõ đường dẫn thư mục (chế độ trình duyệt).");
  const p = await call("pick_folder", form.out_dir.value); if (p) form.out_dir.value = p;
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
  $("#ver").textContent = "v" + d.version;
  setQuality(d.settings.quality || "best");
  fillSettings(d.settings); setFfmpeg(d.ffmpeg); $("#warnJs").hidden = d.js_runtime;
  applyChanges(d.snapshot);
  poll();
  checkClipboard();
}
window.addEventListener("pywebviewready", boot);
if (new URLSearchParams(location.search).get("mode") === "browser") boot();

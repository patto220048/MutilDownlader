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

// ---------- săn viral ----------
const V = { rows: [], total: 0, sel: new Set(), offset: 0, ov: null, timer: null, opened: false, lastHunt: null };
const num = n => n == null ? "–" : n >= 1e9 ? (n / 1e9).toFixed(1) + "B" : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "K" : String(Math.round(n));
function ageText(h) {
  if (h == null) return "";
  if (h < 1) return "vừa đăng"; if (h < 24) return Math.floor(h) + " giờ trước";
  const d = Math.floor(h / 24); return d < 30 ? d + " ngày trước" : d < 365 ? Math.floor(d / 30) + " tháng trước" : Math.floor(d / 365) + " năm trước";
}
const hm = ts => new Date(ts * 1000).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
const scoreCls = x => x >= 85 ? "s85" : x >= 70 ? "s70" : "";
const TREND = { up: "🚀", down: "📉", flat: "", "": "" };

function filters() {
  return {
    niche: $("#fNiche").value, by_niche: $("#fScale .on").dataset.v === "1", days: +$("#fDays").value,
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
  const st = o.state || {}, lr = o.last_run;
  let t = `${num(o.videos)} video · ${num(o.snapshots)} lần chụp số liệu`;
  if (st.running) t += ` · ⏳ đang thu thập ${st.phase === "refresh" ? "(chụp lại)" : ""} ${st.msg || ""} ${st.done + 1}/${st.total}`;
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

function cardHtml(v) {
  const by = $("#fScale .on").dataset.v === "1";
  const sc = by ? v.niche_score : v.score;
  const rank = v.best_niche && v.niche_rank ? `<span class="vrank">#${v.niche_rank}/${num(v.niche_size)} ${esc(v.best_niche)}</span>` : "";
  return `<div class="vcard ${V.sel.has(v.id) ? "sel" : ""}" data-id="${esc(v.id)}">
    <div class="vcover" data-a="detail">${v.cover_url ? `<img loading="lazy" referrerpolicy="no-referrer" src="${esc(v.cover_url)}" onerror="this.remove()">` : ""}
      <input type="checkbox" class="pick" data-a="pick" ${V.sel.has(v.id) ? "checked" : ""}>
      ${v.downloaded ? `<span class="dl">ĐÃ TẢI</span>` : ""}
      <span class="score ${scoreCls(sc)}">${Math.round(sc)}</span><span class="trend">${TREND[v.trend] || ""}</span>
      <span class="views">▶ ${num(v.views)}</span><span class="vph">${num(v.velocity)}/giờ</span></div>
    <div class="vbody">
      <div class="vdesc" title="${esc(v.description)}">${esc(v.description || "(không có mô tả)")}</div>
      <div class="vauth"><span>@${esc(v.handle || "")}${v.followers ? " · " + num(v.followers) + " fl" : ""}</span><span>${ageText(v.age_h)}</span></div>
      <div class="vstats"><span>♥ <b>${num(v.likes)}</b></span><span>💬 <b>${num(v.comments)}</b></span><span>↗ <b>${num(v.shares)}</b></span>
        <span>🔖 <b>${num(v.saves)}</b></span><span>ER <b>${v.engagement}%</b></span><span>${v.duration_ms ? Math.round(v.duration_ms / 1000) + "s" : ""}</span></div>
      ${rank}
      <div class="vacts"><button class="btn primary sm" data-a="dl">${v.downloaded ? "Tải lại" : "Tải"}</button><button class="btn ghost sm" data-a="open">Mở TikTok</button></div>
    </div></div>`;
}

function renderGrid(appended) {
  if (appended) $("#vGrid").insertAdjacentHTML("beforeend", appended.map(cardHtml).join(""));
  else $("#vGrid").innerHTML = V.rows.map(cardHtml).join("");
  $("#vMeta").textContent = `Hiện ${num(V.rows.length)} / ${V.total.toLocaleString("vi-VN")} video`;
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
  } else if (a === "dl") queue([v.url]);
  else if (a === "open") call("open_url", v.url);
  else if (a === "detail") openDetail(v.id);
});

let fTimer;
const reload = () => { clearTimeout(fTimer); fTimer = setTimeout(() => loadList(), 200); };
["#fNiche", "#fDays", "#fTrend", "#fSort", "#fNotDl"].forEach(id => $(id).addEventListener("change", reload));
["#fScore", "#fViews", "#fQ"].forEach(id => $(id).addEventListener("input", reload));
$$("#fScale button").forEach(b => b.onclick = () => { $$("#fScale button").forEach(x => x.classList.toggle("on", x === b)); reload(); });
$("#vMore").onclick = () => loadList(true);
$("#vAll").onclick = () => {
  const on = V.rows.every(v => V.sel.has(v.id));
  V.rows.forEach(v => on ? V.sel.delete(v.id) : V.sel.add(v.id)); renderGrid();
};
$("#vDl").onclick = () => { queue(V.rows.filter(v => V.sel.has(v.id)).map(v => v.url)); V.sel.clear(); renderGrid(); };
$("#vTop").onclick = () => queue(V.rows.filter(v => !v.downloaded).slice(0, 10).map(v => v.url));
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
    ${pts.map(p => `<circle cx="${x(p.t).toFixed(1)}" cy="${y(p.views).toFixed(1)}" r="2.5" fill="var(--accent2)"><title>${hm(p.t)}: ${p.views.toLocaleString("vi-VN")} view</title></circle>`).join("")}
    <text x="${P}" y="${H - 6}">${hm(t0)}</text><text x="${W - P}" y="${H - 6}" text-anchor="end">${hm(t1)}</text>
    <text x="4" y="14">${num(v1)}</text><text x="4" y="${H - 24}">${num(v0)}</text></svg>`;
}
async function openDetail(id) {
  const r = await call("v_detail", id); if (!r.ok || !r.video) return toast("Không mở được video");
  const v = r.video, s = r.score || {}, row = rowOf(id) || {};
  const nr = s.best_niche && s.niche_rank ? `Hạng #${s.niche_rank}/${num(s.niche_size)} trong ngách ${esc(s.best_niche)}` : "";
  $("#vModalBox").innerHTML = `<button class="x" data-a="close">×</button>
    <h3>${esc(v.description || "(không có mô tả)")}</h3>
    <div class="mgrid"><div>${v.cover_url ? `<img referrerpolicy="no-referrer" src="${esc(v.cover_url)}" onerror="this.remove()">` : ""}
        <div class="row" style="margin-top:8px"><button class="btn primary sm grow" data-a="dl">Tải video</button><button class="btn ghost sm" data-a="open">Mở TikTok</button></div></div>
      <div>
        <div class="muted">@${esc(v.handle || "")} · ${num(v.followers)} follower · đăng ${ageText(row.age_h ?? (s.created_ts ? (Date.now() / 1000 - s.created_ts) / 3600 : null))}${v.music_title ? " · 🎵 " + esc(v.music_title) : ""}</div>
        <div class="kv">
          <div><b>${s.score ?? "–"}</b><span>Viral Score</span></div><div><b>${s.niche_score ?? "–"}</b><span>Điểm trong ngách</span></div>
          <div><b>${num(s.velocity)}</b><span>View/giờ ${s.measured ? "(đo thật)" : "(trung bình)"}</span></div>
          <div><b>${s.trend === "up" ? "🚀 Tăng tốc" : s.trend === "down" ? "📉 Hạ nhiệt" : s.trend === "flat" ? "➡ Ổn định" : "· Chưa đủ dữ liệu"}</b><span>Xu hướng${s.accel ? " ×" + s.accel.toFixed(2) : ""}</span></div>
          <div><b>${num(s.views)}</b><span>Lượt xem</span></div><div><b>${num(s.likes)}</b><span>Thích</span></div>
          <div><b>${num(s.shares)}</b><span>Chia sẻ</span></div><div><b>${num(s.saves)}</b><span>Lưu</span></div>
          <div><b>${(100 * (s.engagement || 0)).toFixed(2)}%</b><span>Tương tác</span></div><div><b>×${(s.outlier || 0).toFixed(1)}</b><span>View / follower</span></div>
          <div><b>${num(s.comments)}</b><span>Bình luận</span></div><div><b>${r.snaps.length}</b><span>Lần chụp số liệu</span></div>
        </div>
        ${nr ? `<div class="vrank" style="margin-bottom:8px">${nr}</div>` : ""}
        ${chartSvg(r.snaps)}
        <div class="chips" style="margin-top:10px">${r.tags.slice(0, 30).map(t => `<span class="chip">#${esc(t)}</span>`).join("")}</div>
        <div class="muted" style="margin-top:8px">Nguồn: ${r.sources.map(x => "#" + esc(x.hashtag) + (x.niche ? " → " + esc(x.niche) : "")).join(", ") || "–"}</div>
      </div></div>`;
  $("#vModal").hidden = false;
  $("#vModalBox").onclick = e => {
    const a = e.target.closest("[data-a]")?.dataset.a;
    if (a === "close") $("#vModal").hidden = true;
    else if (a === "dl") queue([v.url]);
    else if (a === "open") call("open_url", v.url);
  };
}
$$(".modal").forEach(m => m.addEventListener("click", e => { if (e.target === m) m.hidden = true; }));
document.addEventListener("keydown", e => { if (e.key === "Escape") $$(".modal").forEach(m => (m.hidden = true)); });

// ---- watch manager
async function openWatch() {
  await loadOverview();
  const groups = {};
  for (const w of V.ov.watch) (groups[w.niche || "(không nhãn)"] ||= []).push(w);
  $("#wModalBox").innerHTML = `<button class="x" data-a="close">×</button><h3>Theo dõi tự động</h3>
    <div class="muted">Mỗi lượt thu thập lấy ${S.settings.viral_pages || 3} trang (~${(S.settings.viral_pages || 3) * 20} video) của từng hashtag đang bật, rồi chụp lại số liệu tối đa 60 video mới có điểm cao.
    Tự thu thập: <b>${S.settings.viral_auto ? "bật, mỗi " + S.settings.viral_interval_min + " phút" : "tắt"}</b> (đổi trong Cài đặt → Săn viral).</div>
    <div class="wlist">${Object.entries(groups).map(([n, ws]) => `<div class="whead">${esc(n)} · ${ws.length} hashtag</div>` + ws.map(w =>
      `<div class="wrow" data-t="${esc(w.tag)}"><input type="checkbox" data-a="en" ${w.enabled ? "checked" : ""}><span>#${esc(w.tag)} <small class="muted">${esc(w.source || "")}</small></span>
       <input class="input" data-a="niche" value="${esc(w.niche || "")}"><button class="btn ghost sm" data-a="del">Xoá</button></div>`).join("")).join("") ||
      `<div class="muted">Chưa theo dõi hashtag nào. Săn một ngách rồi bấm “☆ Theo dõi tự động”.</div>`}</div>
    <div class="row" style="margin-top:12px"><input id="wNew" class="input grow" placeholder="Thêm hashtag, vd. skincare"><input id="wNewNiche" class="input" style="width:170px" placeholder="Nhãn ngách"><button class="btn primary sm" data-a="add">Thêm</button></div>`;
  $("#wModal").hidden = false;
}
$("#vWatchBtn").onclick = openWatch;
$("#wModalBox").addEventListener("click", async e => {
  const a = e.target.closest("[data-a]")?.dataset.a; const row = e.target.closest(".wrow"); const t = row?.dataset.t;
  if (a === "close") { $("#wModal").hidden = true; return; }
  if (a === "del") { await call("v_watch_set", t, null, null, true); openWatch(); }
  if (a === "en") await call("v_watch_set", t, e.target.checked, null, false);
  if (a === "add") {
    const tag = $("#wNew").value.trim(); if (!tag) return;
    await call("v_follow", $("#wNewNiche").value.trim() || tag.replace(/^#/, ""), [tag]); openWatch();
  }
});
$("#wModalBox").addEventListener("change", async e => {
  if (e.target.dataset.a === "niche") { await call("v_watch_set", e.target.closest(".wrow").dataset.t, null, e.target.value, false); toast("Đã đổi nhãn ngách"); }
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
  $("#taskBtn").textContent = t.enabled ? "Tắt" : "Bật";
  $("#taskState").innerHTML = t.supported
    ? `Thu thập cả khi app đã tắt (task Windows “MutilDownlader Viral”): <b>${t.enabled ? "đang bật" : "tắt"}</b>.`
    : "Thu thập khi app đã tắt: chỉ có ở bản exe.";
  if (t.old_tvv) $("#taskState").innerHTML += ` <span style="color:var(--warn)">Task cũ TikTokViralCollector vẫn đang bật.</span>`;
}
$("#taskBtn").onclick = async () => {
  const on = $("#taskBtn").textContent === "Bật";
  const r = await call("v_task", on); toast(r.ok ? (on ? "Đã tạo task Windows" : "Đã xoá task Windows") : "Lỗi: " + r.error, 4000);
  refreshViralSettings();
};

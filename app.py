"""MutilDownlader - tải video Douyin / TikTok / YouTube / Instagram.

Dùng yt-dlp làm lõi tải, giao diện tkinter (có sẵn trong Python).
Chạy:  python app.py
"""
from __future__ import annotations

import os
import queue
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

try:
    import yt_dlp
except ImportError:  # pragma: no cover
    raise SystemExit("Chưa cài yt-dlp. Chạy: pip install -r requirements.txt")

APP_NAME = "MutilDownlader"
DEFAULT_DIR = Path.home() / "Downloads" / APP_NAME

PLATFORMS = [
    ("Douyin", re.compile(r"douyin\.com|iesdouyin\.com", re.I)),
    ("TikTok", re.compile(r"tiktok\.com", re.I)),
    ("YouTube", re.compile(r"youtube\.com|youtu\.be", re.I)),
    ("Instagram", re.compile(r"instagram\.com", re.I)),
]

FORMATS = {
    "Video tốt nhất (MP4)": {
        "format": "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b",
        "merge_output_format": "mp4",
    },
    "Video 1080p": {
        "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4",
    },
    "Video 720p": {
        "format": "bv*[height<=720]+ba/b[height<=720]/b",
        "merge_output_format": "mp4",
    },
    "Chỉ âm thanh (MP3)": {
        "format": "ba/b",
        "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
        ],
    },
}

BROWSERS = ["Không dùng", "chrome", "edge", "firefox", "brave", "opera", "coccoc"]


def detect_platform(url: str) -> str:
    for name, rx in PLATFORMS:
        if rx.search(url):
            return name
    return "Khác"


class QuietLogger:
    def __init__(self, emit):
        self.emit = emit

    def debug(self, msg):
        if not msg.startswith("[debug]") and "[download]" not in msg:
            self.emit(("log", msg))

    def info(self, msg):
        self.debug(msg)

    def warning(self, msg):
        self.emit(("log", f"⚠ {msg}"))

    def error(self, msg):
        self.emit(("log", f"✖ {msg}"))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} — Douyin · TikTok · YouTube · Instagram")
        self.geometry("860x620")
        self.minsize(720, 520)

        self.events: queue.Queue = queue.Queue()
        self.worker: threading.Thread | None = None
        self.stop_flag = threading.Event()

        self.out_dir = tk.StringVar(value=str(DEFAULT_DIR))
        self.fmt = tk.StringVar(value=list(FORMATS)[0])
        self.browser = tk.StringVar(value=BROWSERS[0])
        self.playlist = tk.BooleanVar(value=False)
        self.no_watermark = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Sẵn sàng")

        self._build_ui()
        self.after(100, self._poll_events)

    # ---------------- UI ----------------
    def _build_ui(self):
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Big.TButton", padding=(14, 6))

        root = ttk.Frame(self, padding=12)
        root.pack(fill="both", expand=True)

        ttk.Label(root, text="Dán link (mỗi dòng một link):").pack(anchor="w")
        url_frame = ttk.Frame(root)
        url_frame.pack(fill="both", expand=False, pady=(4, 8))
        self.url_box = tk.Text(url_frame, height=7, wrap="none", font=("Consolas", 10))
        self.url_box.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(url_frame, command=self.url_box.yview)
        sb.pack(side="right", fill="y")
        self.url_box.configure(yscrollcommand=sb.set)

        btns = ttk.Frame(root)
        btns.pack(fill="x")
        ttk.Button(btns, text="Dán từ clipboard", command=self._paste).pack(side="left")
        ttk.Button(btns, text="Xoá", command=lambda: self.url_box.delete("1.0", "end")).pack(
            side="left", padx=6
        )

        opts = ttk.LabelFrame(root, text="Tuỳ chọn", padding=10)
        opts.pack(fill="x", pady=10)
        opts.columnconfigure(1, weight=1)

        ttk.Label(opts, text="Lưu vào:").grid(row=0, column=0, sticky="w")
        ttk.Entry(opts, textvariable=self.out_dir).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(opts, text="Chọn…", command=self._choose_dir).grid(row=0, column=2)
        ttk.Button(opts, text="Mở thư mục", command=self._open_dir).grid(row=0, column=3, padx=(6, 0))

        ttk.Label(opts, text="Định dạng:").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Combobox(
            opts, textvariable=self.fmt, values=list(FORMATS), state="readonly", width=28
        ).grid(row=1, column=1, sticky="w", padx=6, pady=(8, 0))

        ttk.Label(opts, text="Cookie trình duyệt:").grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Combobox(
            opts, textvariable=self.browser, values=BROWSERS, state="readonly", width=28
        ).grid(row=2, column=1, sticky="w", padx=6, pady=(8, 0))
        ttk.Label(
            opts,
            text="(Instagram / Douyin thường cần đăng nhập — chọn trình duyệt bạn đã đăng nhập)",
            foreground="#666",
        ).grid(row=3, column=1, columnspan=3, sticky="w", padx=6)

        ttk.Checkbutton(opts, text="Tải cả playlist / nhiều bài", variable=self.playlist).grid(
            row=4, column=1, sticky="w", padx=6, pady=(8, 0)
        )
        ttk.Checkbutton(
            opts, text="Ưu tiên bản không logo (TikTok/Douyin)", variable=self.no_watermark
        ).grid(row=5, column=1, sticky="w", padx=6)

        action = ttk.Frame(root)
        action.pack(fill="x")
        self.btn_start = ttk.Button(action, text="⬇ Tải xuống", style="Big.TButton", command=self._start)
        self.btn_start.pack(side="left")
        self.btn_stop = ttk.Button(action, text="Dừng", command=self._stop, state="disabled")
        self.btn_stop.pack(side="left", padx=6)
        ttk.Button(action, text="Cập nhật yt-dlp", command=self._update_ytdlp).pack(side="right")

        self.progress = ttk.Progressbar(root, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(10, 2))
        ttk.Label(root, textvariable=self.status).pack(anchor="w")

        log_frame = ttk.LabelFrame(root, text="Nhật ký", padding=4)
        log_frame.pack(fill="both", expand=True, pady=(8, 0))
        self.log = tk.Text(log_frame, height=8, state="disabled", font=("Consolas", 9), bg="#fafafa")
        self.log.pack(side="left", fill="both", expand=True)
        lsb = ttk.Scrollbar(log_frame, command=self.log.yview)
        lsb.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=lsb.set)

    # ---------------- helpers ----------------
    def _paste(self):
        try:
            text = self.clipboard_get()
        except tk.TclError:
            return
        cur = self.url_box.get("1.0", "end").strip()
        self.url_box.insert("end", ("\n" if cur else "") + text.strip())

    def _choose_dir(self):
        d = filedialog.askdirectory(initialdir=self.out_dir.get())
        if d:
            self.out_dir.set(d)

    def _open_dir(self):
        p = Path(self.out_dir.get())
        p.mkdir(parents=True, exist_ok=True)
        os.startfile(p)  # type: ignore[attr-defined]

    def _write_log(self, msg: str):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _urls(self) -> list[str]:
        raw = self.url_box.get("1.0", "end")
        found = re.findall(r"https?://\S+", raw)
        seen, out = set(), []
        for u in found:
            u = u.rstrip(").,;'\"")
            if u not in seen:
                seen.add(u)
                out.append(u)
        return out

    # ---------------- download ----------------
    def _start(self):
        urls = self._urls()
        if not urls:
            messagebox.showwarning(APP_NAME, "Chưa có link hợp lệ.")
            return
        out = Path(self.out_dir.get())
        out.mkdir(parents=True, exist_ok=True)
        self.stop_flag.clear()
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        opts = dict(
            out=out,
            fmt=self.fmt.get(),
            browser=self.browser.get(),
            playlist=self.playlist.get(),
            no_wm=self.no_watermark.get(),
        )
        self.worker = threading.Thread(target=self._run, args=(urls, opts), daemon=True)
        self.worker.start()

    def _stop(self):
        self.stop_flag.set()
        self.status.set("Đang dừng…")

    def _build_ydl_opts(self, platform: str, opts: dict) -> dict:
        emit = self.events.put
        fmt = dict(FORMATS[opts["fmt"]])
        ydl_opts: dict = {
            "outtmpl": str(opts["out"] / platform / "%(uploader|unknown)s - %(title).80B [%(id)s].%(ext)s"),
            "noplaylist": not opts["playlist"],
            "restrictfilenames": False,
            "windowsfilenames": True,
            "logger": QuietLogger(emit),
            "progress_hooks": [self._hook],
            "retries": 5,
            "fragment_retries": 5,
            "concurrent_fragment_downloads": 4,
            "noprogress": True,
            **fmt,
        }
        if opts["no_wm"] and platform in ("TikTok", "Douyin") and "postprocessors" not in fmt:
            # yt-dlp đánh dấu bản có logo bằng format_note "watermarked" -> ưu tiên bản sạch
            ydl_opts["format"] = "b[format_note!*=watermark]/" + fmt["format"]
        if opts["browser"] != "Không dùng":
            ydl_opts["cookiesfrombrowser"] = (opts["browser"],)
        return ydl_opts

    def _hook(self, d):
        if self.stop_flag.is_set():
            raise yt_dlp.utils.DownloadCancelled("Người dùng dừng")
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            pct = done * 100 / total if total else 0
            speed = d.get("_speed_str", "").strip()
            eta = d.get("_eta_str", "").strip()
            self.events.put(("progress", pct, f"{pct:5.1f}%  {speed}  còn {eta}"))
        elif d["status"] == "finished":
            self.events.put(("progress", 100, "Đang xử lý / ghép file…"))

    def _run(self, urls: list[str], opts: dict):
        ok = fail = 0
        for i, url in enumerate(urls, 1):
            if self.stop_flag.is_set():
                break
            platform = detect_platform(url)
            self.events.put(("log", f"[{i}/{len(urls)}] {platform}: {url}"))
            self.events.put(("status", f"Đang tải {i}/{len(urls)} ({platform})"))
            try:
                with yt_dlp.YoutubeDL(self._build_ydl_opts(platform, opts)) as ydl:
                    info = ydl.extract_info(url, download=True)
                title = (info or {}).get("title", "")
                self.events.put(("log", f"✔ Xong: {title}"))
                ok += 1
            except yt_dlp.utils.DownloadCancelled:
                self.events.put(("log", "■ Đã dừng."))
                break
            except Exception as e:  # noqa: BLE001
                fail += 1
                msg = str(e)
                if platform in ("Instagram", "Douyin") and ("login" in msg.lower() or "cookie" in msg.lower()):
                    msg += "  → Hãy chọn 'Cookie trình duyệt' đã đăng nhập."
                self.events.put(("log", f"✖ Lỗi: {msg}"))
        self.events.put(("done", ok, fail))

    def _update_ytdlp(self):
        import subprocess
        import sys

        def run():
            self.events.put(("log", "Đang cập nhật yt-dlp…"))
            r = subprocess.run(
                [sys.executable, "-m", "pip", "install", "-U", "yt-dlp"],
                capture_output=True, text=True,
            )
            last = (r.stdout or r.stderr).strip().splitlines()[-1:] or [""]
            self.events.put(("log", last[0] + "  (khởi động lại app để áp dụng)"))

        threading.Thread(target=run, daemon=True).start()

    def _poll_events(self):
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "log":
                    self._write_log(ev[1])
                elif kind == "progress":
                    self.progress["value"] = ev[1]
                    self.status.set(ev[2])
                elif kind == "status":
                    self.progress["value"] = 0
                    self.status.set(ev[1])
                elif kind == "done":
                    ok, fail = ev[1], ev[2]
                    self.status.set(f"Hoàn tất: {ok} thành công, {fail} lỗi")
                    self.btn_start.configure(state="normal")
                    self.btn_stop.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(100, self._poll_events)


if __name__ == "__main__":
    App().mainloop()

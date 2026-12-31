"""MutilDownlader - Douyin / TikTok / YouTube / Instagram downloader.

    MutilDownlader            open the desktop app (WebView2 window)
    MutilDownlader --browser  same UI in the default browser (no WebView2 needed)
    MutilDownlader --cli URL [URL...] [-o DIR] [-q best|1080|720|mp3] [--force]
    MutilDownlader --collect          one viral collection pass (for Task Scheduler), then exit
    MutilDownlader --import-tvv PATH  import tiktok-video-virals' data/tiktok.db
"""
from __future__ import annotations

import argparse
import sys
import time

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def run_cli(args) -> int:
    from core.jobs import JobManager
    from core.store import Store
    from engines.base import extract_urls

    store = Store()
    overrides = {}
    if args.out:
        overrides["out_dir"] = args.out
    if args.quality:
        overrides["quality"] = args.quality
    settings = {**store.settings(), **overrides}
    mgr = JobManager(store, resume_unfinished=False)
    mgr.apply_settings(settings)
    urls = extract_urls(" ".join(args.urls)) or args.urls
    ids = set(mgr.add(urls, force=args.force))
    last = {}
    while True:
        snap = {j["id"]: j for j in mgr.snapshot()["jobs"] if j["id"] in ids}
        for jid, j in snap.items():
            line = f"[{j['platform']}] {j['status']:<9} {j['pct']:5.1f}%  {(j['title'] or j['url'])[:60]}  {j['note']}"
            if last.get(jid) != line and (j["status"] not in ("running",) or j["note"]):
                print(line, flush=True)
                last[jid] = line
        if all(j["status"] not in ("queued", "running", "waiting") for j in snap.values()):
            break
        time.sleep(0.5)
    failed = 0
    for j in snap.values():
        if j["status"] == "failed":
            failed += 1
            print(f"  ✖ {j['url']}\n    {j['error']}  {j['hint']}")
        else:
            for f in j["files"]:
                print(f"  ✔ {f}")
    return 1 if failed else 0


def run_collect() -> int:
    from core import http
    from core.store import Store, data_dir
    from viral import collect

    s = Store().settings()
    http.set_proxy(s.get("proxy", ""))
    log_path = data_dir() / "viral.log"
    if log_path.exists() and log_path.stat().st_size > 2_000_000:
        log_path.replace(log_path.with_suffix(".log.1"))
    with open(log_path, "a", encoding="utf-8") as fh:
        def log(msg):
            line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
            fh.write(line + "\n")
            fh.flush()
            print(line, flush=True)
        r = collect.run_once({"pages": s.get("viral_pages") or 3, "region": s.get("viral_region") or "VN",
                              "trends": bool(s.get("viral_trends", True))}, log, settings=s)
        if not r.get("ok") and r.get("error"):
            log(r["error"])
    return 0 if r.get("ok") else 1


def run_import(path: str) -> int:
    from viral import importer, scoring

    res = importer.import_tvv(path, lambda pct, msg: print(f"{pct:3d}% {msg}", flush=True))
    print("Đã nhập:", res)
    print("Chấm điểm:", scoring.refresh(), "video")
    return 0


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--apply-update":  # started by the old version, see core/update.py
        from core import update
        return update.apply(sys.argv[2])
    ap = argparse.ArgumentParser(prog="MutilDownlader")
    ap.add_argument("--cli", dest="urls", nargs="+", help="tải ngay các link này rồi thoát")
    ap.add_argument("-o", "--out", help="thư mục lưu")
    ap.add_argument("-q", "--quality", choices=["best", "1080", "720", "mp3"])
    ap.add_argument("--force", action="store_true", help="tải lại cả link đã tải")
    ap.add_argument("--browser", action="store_true", help="mở giao diện trong trình duyệt")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--collect", action="store_true", help="thu thập viral một lượt rồi thoát")
    ap.add_argument("--import-tvv", metavar="DB", help="nhập dữ liệu tiktok-video-virals")
    args = ap.parse_args()
    if args.collect:
        return run_collect()
    if args.import_tvv:
        return run_import(args.import_tvv)
    if args.urls:
        return run_cli(args)
    from ui_host import start

    return start(browser=args.browser, port=args.port)


if __name__ == "__main__":
    sys.exit(main())

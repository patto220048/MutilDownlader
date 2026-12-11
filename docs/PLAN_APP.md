# Kế hoạch: nâng cấp `F:\douyin-api` thành app MutilDownlader gọn nhẹ, đa nền tảng

Ngày: 2026-12-11

---

## 1. Hiện trạng `F:\douyin-api` (đã khảo sát và chạy thử)

| Thành phần | Mô tả | Đánh giá |
|---|---|---|
| `douyin_downloader.py` (1.684 dòng) | Tải video và album ảnh Douyin không logo. Ký request bằng `ABogus` + `websign` + `ttwid` khách của Evil0ctal; dự phòng bằng trang share `iesdouyin.com`. Có CLI (`-o -n -q --info-only --server -p`) và Web UI HTML nhúng tại `127.0.0.1:3457`. | ✅ **Đang chạy được**: ngày 11/12/2026 thử `--info-only` với id `7706914352277121266` lấy đủ thông tin. Chỉ dùng thư viện chuẩn Python. |
| `tiktok_viral_hunter.py` (965 dòng) | Tìm video TikTok viral theo từ khoá hoặc kênh, có server riêng | Công cụ phụ, sẽ thành tab tuỳ chọn |
| `Evil0ctal_API/` (43 MB, có `.git`) | Bản v5.1.10 (01/11/2026). Script chỉ dùng `src/dtk/signing/native/` (316 KB) | ❌ Mang cả repo là thừa |
| `downloads/` | 5 video đã tải | — |

**Các điểm yếu cần sửa khi chuyển thành app:**
1. Tắt kiểm tra SSL (`CERT_NONE`). Đây là lỗ hổng, phải bật lại.
2. Không giới hạn tốc độ, chỉ thử lại 2 lần, cả app dùng chung một bộ token khách trong 30 phút. Tải nhiều sẽ bị chặn.
3. TLS là của `urllib` trong Python, trong khi UA lại là Chrome 130. Hai thứ không khớp nhau là dấu hiệu bị phát hiện.
4. Toàn bộ nằm trong một file: giao diện, server, engine, CLI trộn lẫn.
5. Chỉ hỗ trợ Douyin. App `MutilDownlader` hiện tại (tkinter + yt-dlp) thì hỗ trợ YouTube, TikTok, Instagram nhưng tải Douyin yếu.

→ **Ý tưởng chính:** gộp hai bên lại. Engine Douyin của `douyin-api` dùng cho Douyin, yt-dlp dùng cho các nền tảng còn lại. Tất cả gói trong **một app desktop nhẹ**.

## 2. Chọn công nghệ giao diện (tiêu chí: nhẹ, mở lên dùng ngay)

| Lựa chọn | RAM khi chạy | Dung lượng exe | Dùng lại Web UI có sẵn | Nhận xét |
|---|---|---|---|---|
| **pywebview + WebView2** *(đề xuất)* | ~60–90 MB | ~15–25 MB | ✅ Dùng lại `HTML_PAGE` | WebView2 có sẵn trong Windows 11, không phải mang theo trình duyệt. Giao diện đẹp như web. Không mở cổng mạng: JS gọi Python trực tiếp qua `js_api`. |
| tkinter (như app.py hiện tại) | ~30–40 MB | ~12 MB | ❌ Viết lại | Nhẹ nhất nhưng xấu, khó làm danh sách tải đẹp |
| Electron / Tauri + Python sidecar | 150–300 MB | 80–150 MB | ✅ | Quá nặng hoặc quá phức tạp |
| Giữ server + mở trình duyệt | Tuỳ trình duyệt | — | ✅ | Không giống app, cổng 3457 có thể trùng |

**Chọn pywebview.** Nếu máy thiếu WebView2 thì tự chuyển sang mở trình duyệt mặc định (chế độ `--server` cũ).

## 3. Nguyên tắc "gọn nhẹ, đỡ tốn tài nguyên"

1. **Chỉ mang theo bộ ký cần dùng**: chép `sm3.py`, `abogus.py`, `websign.py`, `xbogus.py`, `tiktok_sign.py`, `tokens.py` (<300 KB) vào `vendor/dtk_signing/`, kèm `LICENSE`/`NOTICE` Apache-2.0. Bỏ repo 43 MB.
2. **Import lười**: chỉ nạp `yt_dlp` (~1 giây, ~40 MB RAM) khi lần đầu gặp link không phải Douyin. Chỉ tải Douyin thì không bao giờ nạp yt-dlp.
3. **Không chạy nền khi rảnh**: không có thread nào chạy khi không tải; không cần Docker, Postgres hay Redis. Lịch sử lưu bằng **SQLite** (có sẵn trong Python).
4. **Giới hạn song song**: mặc định 2 tác vụ tải cùng lúc. Chunk 1 MB, ghi thẳng ra file, không giữ cả video trong RAM.
5. **ffmpeg không bắt buộc**: không có ffmpeg thì YouTube chọn định dạng gộp sẵn (≤720p). Có ffmpeg (tìm trong PATH hoặc cạnh exe) thì mở khoá 1080p/4K và MP3.
6. **Đóng gói `PyInstaller --onedir`** (khởi động nhanh hơn `--onefile` vì không phải giải nén mỗi lần mở), loại các module thừa (`tkinter`, `unittest`, `pydoc`…). Mục tiêu: thư mục app < 40 MB (chưa kể ffmpeg), mở lên < 2 giây.

## 4. Kiến trúc

```
F:\MutilDownlader\
├─ main.py                     # mở cửa sổ pywebview; --cli / --server giữ tương thích cũ
├─ ui/
│  ├─ index.html               # tách từ HTML_PAGE, thêm tab nền tảng + hàng đợi
│  ├─ app.js  · style.css
├─ core/
│  ├─ api_bridge.py            # các hàm JS gọi được: add_urls, pause, cancel, list_jobs, settings…
│  ├─ router.py                # nhận link → chọn engine (douyin / ytdlp)
│  ├─ jobs.py                  # hàng đợi + worker (ThreadPool 2), sự kiện tiến độ đẩy lên UI
│  ├─ store.py                 # SQLite: jobs, history (platform, id, file, ngày), settings
│  ├─ downloader.py            # tải HTTP: resume bằng Range, thử nhiều URL dự phòng, Referer
│  └─ ratelimit.py             # token bucket + jitter + cooldown lũy thừa (cho API Douyin/TikTok)
├─ engines/
│  ├─ base.py                  # interface: probe(url) -> MediaInfo ; download(info, opts)
│  ├─ douyin/                  # tách từ douyin_downloader.py
│  │  ├─ urls.py               # resolve_short_url, extract_aweme_id
│  │  ├─ tokens.py             # ttwid khách, msToken, verifyFp (cache + làm mới)
│  │  ├─ api.py                # fetch_via_native (ABogus+websign) → fallback iesdouyin
│  │  ├─ classify.py           # ok / không tồn tại / bị chặn / lỗi mạng
│  │  └─ parser.py             # parse_aweme_detail (giữ nguyên logic đã chạy được)
│  └─ ytdlp_engine.py          # YouTube, TikTok, Instagram (+ hơn 1000 trang khác)
├─ vendor/dtk_signing/         # bộ ký Evil0ctal (chỉ file cần) + LICENSE + NOTICE
├─ tools/viral_hunter.py       # (giai đoạn sau) tab tìm viral TikTok
└─ build/MutilDownlader.spec   # cấu hình PyInstaller
```

### Engine theo nền tảng

| Nền tảng | Engine chính | Dự phòng | Ghi chú |
|---|---|---|---|
| **Douyin** | Native của douyin-api (ABogus + websign + ttwid khách) | iesdouyin share → yt-dlp với cookie trình duyệt | Không cần cookie trong đa số trường hợp |
| **TikTok** | yt-dlp | `tiktok_sign` native (giai đoạn sau) | Bản không logo: yt-dlp chọn format không có `watermarked` |
| **YouTube** | yt-dlp | — | Bản yt-dlp mới cần runtime JS (`yt-dlp-ejs` đã cài; cần **deno** hoặc node để giải chữ ký) |
| **Instagram** | yt-dlp + cookie trình duyệt | — | Reels công khai đôi khi tải được không cần đăng nhập; story và bài riêng tư thì cần |
| Khác | yt-dlp generic | — | Facebook, X, Bilibili… dùng được luôn mà không tốn công thêm |

### Chống bị chặn khi tải nhiều Douyin (bản "lite" của docs/PLAN_DOUYIN.md)

- Chỉ giới hạn các **lệnh gọi API thông tin**. Tải file từ CDN thì không bị giới hạn.
- Token bucket cho API detail: burst 5, nạp 0,3/s (khoảng 18 video/phút), cộng jitter ±30%.
- `classify.py`: HTTP 401/403/412/429/444, 200 rỗng, `verify_center`/`captcha` thì tính là **bị chặn**: nghỉ 60 s × 2^n (tối đa 30 phút với app cá nhân), làm mới token khách, rồi thử tiếp. Video xoá hoặc riêng tư thì báo lỗi, **không** nghỉ.
- **Bỏ qua link đã tải** (tra SQLite theo `aweme_id`), không gọi API.
- Dùng `curl_cffi` (đã cài, giả lập TLS Chrome) cho API Douyin nếu có; không có thì quay về urllib. Cập nhật UA và `browser_info` cho khớp phiên bản giả lập.
- Tuỳ chọn trong Cài đặt: cookie riêng, proxy (một proxy gắn với một bộ token).

## 5. Giao diện (một cửa sổ, ba tab)

1. **Tải xuống**: ô dán nhiều link (hoặc nguyên đoạn văn bản chia sẻ, tự lọc link), chọn chất lượng (Tốt nhất / 1080p / 720p / MP3), thư mục lưu. Danh sách hàng đợi hiển thị: ảnh bìa, tiêu đề, nền tảng, %, tốc độ, các nút Dừng/Tiếp/Huỷ/Mở thư mục.
2. **Lịch sử**: tìm kiếm, mở file, tải lại.
3. **Cài đặt**: thư mục mặc định, mẫu tên file (giữ `format_custom_filename` cũ), số tải song song, cookie trình duyệt, proxy, đường dẫn ffmpeg, cập nhật yt-dlp, giới hạn tốc độ API Douyin.
- Tự đọc clipboard khi mở cửa sổ: nếu có link thì hỏi "Tải link này?".
- Kéo thả link hoặc file `.txt` chứa link vào cửa sổ.

## 6. Lộ trình chi tiết

### GĐ 0: Chuẩn bị (0,5 ngày)
- Sao lưu: **không sửa `F:\douyin-api`**, chép code sang `F:\MutilDownlader`.
- `git init` cho `F:\MutilDownlader`, `.gitignore` (downloads, build, dist, *.db).
- Chép bộ ký vào `vendor/dtk_signing/` và kiểm tra import được mà không cần repo gốc.
- **Xong khi:** `python -c "from vendor.dtk_signing import abogus"` chạy được; xoá tạm `Evil0ctal_API` khỏi đường dẫn mà engine vẫn chạy.

### GĐ 1: Tách engine Douyin (1 ngày)
- Tách `douyin_downloader.py` thành `engines/douyin/*`, giữ nguyên logic ký và parse đã chạy được.
- Bật lại kiểm tra SSL (dùng `certifi` hoặc kho chứng chỉ Windows).
- Viết `classify.py` và test replay bằng JSON mẫu: video thường, album ảnh, video bị xoá, phản hồi rỗng.
- **Xong khi:** CLI mới `python main.py --cli <link>` tải được 5 link Douyin mẫu (video, album, link `v.douyin.com`, `modal_id`, id trần) giống bản cũ.

### GĐ 2: Lõi đa nền tảng (1 ngày)
- `engines/base.py`, `router.py`, `ytdlp_engine.py` (import lười), `downloader.py` (Range resume), `jobs.py` (2 worker), `store.py` (SQLite).
- Dùng lại bảng `FORMATS` và logic cookie từ `app.py` hiện tại.
- **Xong khi:** CLI tải được 1 link mỗi loại: Douyin, TikTok, YouTube, Instagram reel công khai. Tắt giữa chừng rồi chạy lại thì tải tiếp, không tải trùng.

### GĐ 3: App desktop pywebview (1,5 ngày)
- Tách `HTML_PAGE` thành `ui/`, thay các `fetch('/api/...')` bằng `window.pywebview.api.*`.
- Đẩy tiến độ từ Python lên UI bằng `window.evaluate_js` (gom lại khoảng 4 lần/giây để không tốn CPU).
- Ba tab, đọc clipboard, kéo thả, nút mở thư mục.
- Dự phòng: không có WebView2 thì chạy server `127.0.0.1` và mở trình duyệt.
- **Xong khi:** mở app < 2 giây, RAM lúc rảnh < 100 MB (đo bằng Task Manager), tải 10 link trộn các nền tảng thành công.

### GĐ 4: Chống chặn Douyin "lite" (1 ngày)
- `ratelimit.py` + cooldown + làm mới token, `curl_cffi` cho API Douyin, hiển thị trạng thái "Đang nghỉ 2:00 để tránh bị chặn" trên UI.
- **Xong khi:** dán 200 link Douyin chạy liên tục không ra lỗi hàng loạt; giả lập phản hồi bị chặn thì app tự nghỉ và tự chạy tiếp.

### GĐ 5: Đóng gói (0,5 ngày)
- `PyInstaller --onedir --windowed`, icon, loại module thừa, tuỳ chọn kèm `ffmpeg.exe`.
- Thêm `MutilDownlader.exe` vào Start Menu/Desktop bằng shortcut (không cần trình cài đặt).
- **Xong khi:** chép thư mục `dist\MutilDownlader` sang máy khác chưa cài Python vẫn mở và tải được.

### GĐ 6: Mở rộng (tuỳ chọn)
- Tab "Tìm viral TikTok" (từ `tiktok_viral_hunter.py`), tải cả kênh hoặc mix Douyin (endpoint `aweme/post` với giới hạn 0,12/s), tự cập nhật bộ ký từ upstream, khay hệ thống (tray), dán link là tự tải.

**Tổng:** khoảng **5,5 ngày công** cho GĐ 0–5 (app dùng được, đóng gói xong).

## 7. Mục tiêu đo được

| Chỉ số | Mục tiêu |
|---|---|
| Thời gian mở app | < 2 giây |
| RAM lúc rảnh / đang tải 2 video | < 100 MB / < 180 MB |
| CPU lúc rảnh | ~0% |
| Dung lượng thư mục app | < 40 MB (không tính ffmpeg ~80 MB) |
| Douyin không logo | ≥ 95% link công khai |
| Không tải trùng | 100% (tra theo id) |

## 8. Rủi ro

| Rủi ro | Xử lý |
|---|---|
| Douyin đổi thuật toán ký | Bộ ký tách riêng trong `vendor/`; dự phòng iesdouyin, rồi yt-dlp; theo dõi upstream (đã có bản 5.2.0, mới hơn 5.1.10 đang dùng) |
| YouTube yêu cầu runtime JS | Hướng dẫn cài deno hoặc kèm sẵn; hiện thông báo rõ trên UI khi thiếu |
| Instagram cần đăng nhập | Cookie từ trình duyệt; báo lỗi kèm gợi ý cụ thể |
| Máy không có WebView2 | Dự phòng bằng chế độ trình duyệt |
| Bản quyền nội dung, điều khoản nền tảng | README ghi rõ chỉ dùng cá nhân, với nội dung được phép |
| Giấy phép Apache-2.0 của bộ ký | Giữ header bản quyền, thêm `NOTICE` |

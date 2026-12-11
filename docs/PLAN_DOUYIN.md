# Kế hoạch: tải Douyin số lượng lớn mà không bị chặn

Ngày: 2026-12-11 · Tham khảo: [Evil0ctal/Douyin_TikTok_Download_API](https://github.com/Evil0ctal/Douyin_TikTok_Download_API) (bản v5.2.0, commit 2026-12-05, giấy phép Apache-2.0)

---

## 1. Hiện trạng

- App hiện gọi thẳng `yt-dlp` cho mọi link. Với Douyin, yt-dlp cần cookie còn hạn. Nó không giới hạn tốc độ, không xoay danh tính và không nhận ra lúc bị chặn. Tải vài chục video liên tục là cookie hoặc IP bị đánh dấu.
- Khi bị chặn, Douyin hiếm khi trả lỗi rõ ràng. Thường gặp các dạng sau (theo `src/dtk/transport/classify.py` của repo):
  - HTTP `401 / 403 / 405 / 412 / 429 / 444`, hoặc bị đóng kết nối mà không có phản hồi.
  - **HTTP 200 nhưng body rỗng hoặc rỗng ruột**, ví dụ `aweme_detail: null`. Đây là dạng khó nhận ra nhất.
  - Trang xác minh: HTML có `verify_center`, `captcha`, `slide_verify`.
  - Chữ ký `a_bogus` / `X-Bogus` sai hoặc thiếu thì bị 403 ở một số endpoint.

## 2. Bài học rút ra từ repo Evil0ctal

Bản v4 (nhánh `v4`) chỉ dán một cookie vào `config.yaml` rồi gửi request thẳng. Cookie hết hạn là API "chết lặng". Bản v5 viết lại từ đầu, gồm các ý chính sau:

| Kỹ thuật | Cách v5 làm | Áp dụng cho app |
|---|---|---|
| **Danh tính (identity)** | Một danh tính gồm cookie, fingerprint (UA, ngôn ngữ, múi giờ, màn hình) và một proxy, **gắn chặt suốt đời**. Không bao giờ chuyển cookie sang IP khác. | ✅ Làm theo |
| **Xoay danh tính** | Mỗi danh tính chỉ chạy 1 request tại một thời điểm. Muốn nhanh hơn thì thêm danh tính, không tăng số luồng. | ✅ |
| **Token bucket theo (danh tính, endpoint)** | Chi tiết video: burst 5, nạp 0,30/s, khoảng 18 video/phút/danh tính. Danh sách bài của tác giả: 0,12/s, khoảng 1 trang mỗi 8 giây. | ✅ Dùng đúng các con số này làm mặc định |
| **Cooldown lũy thừa** | `60s × 2^(số lần bị chặn liên tiếp − 1) × hệ số rủi ro`, tối đa 6 giờ. Thành công một lần thì xoá chuỗi thất bại. | ✅ |
| **Bộ phân loại kết quả** | Tách `ok` / `business_error` (video bị xoá hoặc riêng tư, **không phạt danh tính**) / `network_error` / `risk_control`. | ✅ Quan trọng nhất |
| **Circuit breaker theo endpoint** | Trong 300 giây có ≥20 mẫu, tỷ lệ bị chặn >60% và trải trên ≥3 danh tính thì ngắt 300 giây, mỗi 60 giây chỉ thử 1 request dò. | ✅ Bản rút gọn |
| **TLS fingerprint khớp UA** | Thư viện `wreq` giả lập TLS của Chrome đúng phiên bản trong UA. | ✅ Dùng `curl_cffi` hoặc `wreq` |
| **Ký request** | `a_bogus`, `X-Bogus` viết bằng Python thuần, có fallback chạy trình duyệt. | ✅ Mượn module ký (Apache-2.0, giữ NOTICE) |
| **Tạo danh tính khách tự động** | Chạy trình duyệt headless (CloakBrowser) qua proxy để lấy cookie khách, múi giờ khớp với GeoIP của proxy. | ⚠ Giai đoạn sau, dùng Playwright |
| **Lưu trữ / không tải lại** | PostgreSQL + Redis, lưu mọi thứ đã parse. | ✅ Thay bằng SQLite |
| **Tải file từ CDN** | `douyinvod.com` trả 403 nếu thiếu `Referer: https://www.douyin.com/`. `play_addr` là bản không logo, `download_addr` là bản có logo. | ✅ |

**Kết luận then chốt:** cái bị giới hạn chặt là **API lấy thông tin** (`/aweme/v1/web/aweme/detail/`, `/aweme/post/`…), không phải việc tải file từ CDN. Vì vậy cần tách hai tầng: tầng API thì chậm, có giới hạn và xoay danh tính; tầng tải file chạy song song bình thường.

## 3. Ba hướng triển khai

| Hướng | Mô tả | Ưu | Nhược |
|---|---|---|---|
| **A. Engine Douyin riêng trong app** *(đề xuất)* | Viết module `douyin/` gọn, áp dụng các kỹ thuật ở mục 2, mượn phần ký của v5 | Một file exe, không cần Docker, kiểm soát hoàn toàn | Phải tự theo dõi khi Douyin đổi thuật toán ký |
| B. Chạy server v5 làm backend | `docker compose up` (api, worker, Postgres, Redis, browser), app gọi REST `localhost:8000` | Có sẵn pool, breaker, console | Nặng (3 image + DB), máy người dùng phải có Docker |
| C. Server v4 + cookie | `docker run … V4.1.2`, gắn cookie vào `config.yaml` | Dễ | Không có pool/giới hạn, đúng cái vấn đề cần tránh |

**Đề xuất:** làm hướng A, và thêm một **tuỳ chọn "Backend ngoài"** để ai có server v5 thì app gửi qua đó (hướng B dùng như plugin).

## 4. Kiến trúc mới

```
MutilDownlader/
├─ app.py                  # GUI (giữ), chỉ gọi core
├─ core/
│  ├─ router.py            # chọn engine theo nền tảng
│  ├─ queue.py             # hàng đợi bền (SQLite): pending/running/done/failed, tiếp tục sau khi tắt app
│  ├─ store.py             # SQLite: lịch sử aweme_id đã tải, metadata, danh tính, proxy
│  └─ downloader.py        # tải file CDN: song song 3–4 luồng, resume (Range), Referer theo nền tảng
├─ engines/
│  ├─ ytdlp_engine.py      # YouTube / TikTok / Instagram (như hiện nay)
│  └─ douyin/
│     ├─ resolver.py       # link rút gọn v.douyin.com -> aweme_id / sec_user_id (theo redirect)
│     ├─ api.py            # gọi detail / author_posts / mix
│     ├─ signing/          # a_bogus, X-Bogus (port từ dtk/signing/native, ghi rõ nguồn)
│     ├─ transport.py      # curl_cffi impersonate khớp UA
│     ├─ classify.py       # ok / business / network / risk
│     ├─ identity_pool.py  # danh tính + trạng thái active/cooling/degraded/retired
│     ├─ ratelimit.py      # token bucket (danh tính, endpoint) + jitter
│     ├─ breaker.py        # circuit breaker theo endpoint
│     └─ parser.py         # play_addr / bit_rate / ảnh album / nhạc
└─ docs/PLAN_DOUYIN.md
```

### Luồng xử lý một link Douyin

1. `resolver` đổi link thành `aweme_id`. Nếu `store` đã có id này thì **bỏ qua, không gọi API**.
2. `scheduler` xin một danh tính `active` còn token cho endpoint `content_detail`. Không có thì chờ tối đa 10 giây rồi báo "hết danh tính, đang nghỉ X phút".
3. `api` ký request, gửi bằng transport của chính danh tính đó (cùng cookie, UA, TLS, proxy).
4. `classify` phân loại kết quả, rồi cập nhật danh tính (cooldown hoặc xoá chuỗi thất bại) và breaker.
5. `parser` lấy stream tốt nhất không logo, ảnh (nếu là album) và nhạc. Lưu metadata vào SQLite.
6. `downloader` tải file từ CDN kèm Referer. Tầng này **không** tiêu token API.

## 5. Kế hoạch theo giai đoạn

### Giai đoạn 0: chuẩn bị (0,5 ngày)
- Tách `app.py` thành `core/` + `engines/` + GUI, chưa đổi hành vi.
- Thêm `pytest`, bộ test "replay" bằng JSON phản hồi mẫu (như `tests/replay/` của repo).
- **Xong khi:** app chạy như cũ, test xanh.

### Giai đoạn 1: engine Douyin tối thiểu, 1 danh tính (2 ngày)
- `resolver`, `api.detail`, `parser`, `signing` (port `abogus.py`, `xbogus.py`, `sm3.py`, `tokens.py`), `transport` bằng `curl_cffi`.
- Danh tính đầu tiên lấy từ cookie trình duyệt (dùng lại `cookiesfrombrowser` của yt-dlp để đọc) cùng UA của trình duyệt đó.
- `classify.py` với đủ các dấu hiệu ở mục 1, có test cho trường hợp "200 rỗng".
- Bộ nhớ "đã tải" trong SQLite.
- **Xong khi:** tải đúng 20 link (video, album ảnh, link rút gọn) không lỗi; video riêng tư hoặc đã xoá thì báo đúng lý do, không tính là bị chặn.

### Giai đoạn 2: chống chặn (2 ngày)
- `ratelimit`: token bucket theo bảng ở mục 2, cộng jitter ngẫu nhiên ±30% để không đều như máy.
- `identity_pool`: các trạng thái và cooldown lũy thừa; mỗi danh tính chỉ 1 request tại một thời điểm.
- `breaker`: bản rút gọn (cửa sổ 300 giây, ngưỡng 60%, ≥3 danh tính; nếu chỉ có 1 danh tính thì ngắt theo chuỗi 3 lần liên tiếp).
- Hàng đợi bền: tắt app giữa chừng, mở lại vẫn chạy tiếp.
- GUI: bảng danh tính (trạng thái, lần cuối dùng, thời gian nghỉ còn lại), thanh "tốc độ an toàn" ước tính số video/phút.
- **Xong khi:** chạy 300 link với 1 danh tính mà không bị cooldown quá 1 lần, bằng cách tự giãn còn khoảng 15 video/phút; khi giả lập phản hồi bị chặn thì app nghỉ đúng 1, 2, 4… phút.

### Giai đoạn 3: nhiều danh tính và proxy (2 ngày)
- Trang "Danh tính & Proxy": nhập cookie (dán chuỗi `Cookie:`, JSON từ extension hoặc Netscape cookies.txt), nhập proxy (`http://`, `socks5://`), kiểm tra proxy và GeoIP.
- Quy tắc: **1 danh tính cho mỗi đường ra (IP)**; không bao giờ chuyển cookie sang proxy khác; proxy chết thì cho danh tính nghỉ, xoá proxy thì cho danh tính nghỉ hưu.
- Ưu tiên cookie **khách** (chưa đăng nhập). Chỉ dùng cookie đăng nhập khi cần, kèm cảnh báo có thể bị khoá tài khoản.
- **Xong khi:** với N danh tính thì thông lượng xấp xỉ N × 18 video/phút; một proxy hỏng không làm hỏng các danh tính khác.

### Giai đoạn 4: tải hàng loạt theo tác giả / mix (1,5 ngày)
- Dán link trang cá nhân hoặc mix thì lấy toàn bộ danh sách bằng endpoint `author_posts` (0,12/s), có phân trang `max_cursor` và lưu cursor để tiếp tục.
- Tuỳ chọn "chỉ bài mới từ lần trước" (dựa vào SQLite), giống watchlist của v5.
- **Xong khi:** tải hết một tác giả 500 bài, ngắt giữa chừng rồi tiếp tục được, không tải trùng.

### Giai đoạn 5: tự tạo danh tính khách (tuỳ chọn, 2 ngày)
- Playwright (Chromium) mở `douyin.com` qua từng proxy, chờ cookie `ttwid`, `msToken`, `__ac_nonce`, `s_v_web_id` rồi lưu thành danh tính mới, kèm fingerprint thật của trình duyệt đó.
- Tự bổ sung khi số danh tính `active` xuống dưới ngưỡng (mặc định giữ 3–8). **Không** tạo thêm khi toàn bộ đang bị chặn, vì như vậy chỉ làm tín hiệu "to" hơn.
- **Xong khi:** pool tự hồi phục sau khi danh tính bị loại.

### Giai đoạn 6: bảo trì và dự phòng (liên tục)
- Thứ tự dự phòng: engine riêng → yt-dlp (với cookie của danh tính) → backend v5 ngoài (nếu cấu hình).
- Màn hình "Chẩn đoán": tỷ lệ ok/rủi ro theo endpoint trong 24 giờ, trạng thái breaker.
- Theo dõi repo Evil0ctal: khi họ sửa `signing/` hoặc `classify.py`, cập nhật theo. Nên có script so sánh phiên bản.
- Đóng gói bằng PyInstaller thành `MutilDownlader.exe`, kèm ffmpeg.

**Tổng ước tính:** khoảng 10 ngày công cho giai đoạn 0–4 (dùng được thật); giai đoạn 5–6 làm sau.

## 6. Tham số mặc định (để trong `settings.json`)

| Tham số | Mặc định | Ghi chú |
|---|---|---|
| `detail.burst / refill` | 5 / 0,30 mỗi giây | ~18 video/phút/danh tính |
| `author_posts.burst / refill` | 3 / 0,12 mỗi giây | ~7 trang/phút |
| `jitter` | ±30% | |
| `cooldown_base / max` | 60 giây / 6 giờ | nhân 2 mỗi lần |
| `retire_after_fails` | 10 (chỉ danh tính khách tự tạo) | không tự loại cookie nhập tay |
| `breaker` | 300 giây, 20 mẫu, 60%, 3 danh tính | |
| `cdn.concurrency` | 3 | tầng tải file |
| `max_wait_for_identity` | 10 giây | sau đó báo đang nghỉ |

## 7. Rủi ro và cách xử lý

| Rủi ro | Xử lý |
|---|---|
| Douyin đổi thuật toán `a_bogus` | Tách riêng `signing/`, dự phòng bằng yt-dlp hoặc backend v5, theo dõi upstream |
| Cookie đăng nhập bị khoá | Mặc định chỉ dùng cookie khách; cookie đăng nhập phải bật tay kèm cảnh báo |
| Nhận nhầm "video không tồn tại" thành bị chặn, làm danh tính bị phạt oan | Test replay cho từng loại phản hồi (v5 từng dính lỗi này, đã sửa ngày 2026-09-09) |
| IP Việt Nam bị Douyin hạn chế | Hỗ trợ proxy; múi giờ và ngôn ngữ của danh tính khớp với proxy |
| Giấy phép | Code mượn từ repo theo Apache-2.0: giữ header bản quyền, thêm file `NOTICE` |
| Điều khoản sử dụng / bản quyền nội dung | Ghi chú trong README: chỉ tải nội dung được phép, dùng cá nhân |

## 8. Việc làm ngay tiếp theo

1. Giai đoạn 0: tái cấu trúc thư mục.
2. Giai đoạn 1: port module ký và viết `classify.py` trước, vì đây là phần quyết định có bị chặn oan hay không.

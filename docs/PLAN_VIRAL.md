# Kế hoạch GĐ 7: đưa "Săn video viral" (F:\tiktok-video-virals) vào MutilDownlader

Ngày lập: 2026-12-11 · Trạng thái: **7a, 7b, 7c xong (2026-12-11)**

> Khác kế hoạch ở 7a: dữ liệu viral nằm ở file riêng `viral.db` (cạnh `data.db`, tên bảng giữ như TVV) thay vì bảng tiền tố `v_` trong `data.db`, để bộ thu thập (kể cả tiến trình `--collect` từ Task Scheduler) ghi nhiều không khoá hàng đợi tải. Danh sách video lấy từ cache `scores` bằng SQL (LIMIT/OFFSET), không giữ cả bảng trong RAM.

## 0. Tóm tắt

- `tiktok-video-virals` (gọi tắt là **TVV**) đang chạy tốt nhưng phải có **Docker + dtk + Streamlit + pandas + .venv riêng**.
- Mục tiêu: chuyển phần lõi của TVV vào MutilDownlader theo kiến trúc sẵn có của app: ký TikTok trực tiếp, SQLite, giao diện HTML trong pywebview, exe onedir. Sau đó **chỉ cần một app, không cần Docker**.
- Không sửa gì trong `F:\tiktok-video-virals`. Dữ liệu cũ được **nhập sang**; bản gốc giữ nguyên để quay lại khi cần.
- Chia 3 giai đoạn. Mỗi giai đoạn tự dùng được, có test và build exe riêng:

| GĐ | Nội dung | Ước lượng |
|---|---|---|
| **7a** | Lõi: thu thập, chụp số liệu, Viral Score, săn ngách + hashtag liên quan, theo dõi tự động, tab "Săn viral", nhập dữ liệu cũ | 1–1,5 buổi |
| **7b** | Âm thanh / hashtag sắp trend, bảng xếp hạng theo ngách, sổ ý tưởng, xem trước video, bình luận | 1 buổi |
| **7c** | Tuỳ chọn: Telegram (báo nóng + bản tin 8h), YouTube Shorts, phân tích AI | 1 buổi |

## 1. Hiện trạng TVV (đã kiểm tra 2026-12-11)

| Thành phần | Tệp | Phụ thuộc |
|---|---|---|
| Lấy dữ liệu TikTok | `dtk_client.py` → `/api/v1/tiktok/hashtag`, `hashtag/posts`, `video`, `music`, `video/comments`, `downloads` | dtk trong Docker + `DTK_API_KEY` + file sửa DNS |
| Thu thập 2 giờ/lần | `collector.py` (hashtag trong `config.yaml` + `watchlist.yaml`, 3 trang × 20 video, chụp lại tối đa 60 video ≤7 ngày) | Task Scheduler `TikTokViralCollector` |
| Săn theo từ khoá | `hunt.py` (từ khoá → hashtag → tối đa 3 hashtag liên quan chứa từ khoá) | dtk |
| Chấm điểm | `scoring.py`: velocity 0,35 · outlier 0,25 · engagement 0,15 · freshness 0,10 (bán rã 72h) · acceleration 0,15, xếp theo phần trăm thứ hạng trong từng nền tảng, thêm điểm trong ngách | pandas, numpy |
| Xu hướng | `trends.py`, `trend_collect.py` (45 âm thanh + 30 hashtag, chụp tổng số video toàn TikTok) | dtk, pandas |
| Telegram | `notify.py` (Score ≥85, ≤24h, tối đa 5 tin/lượt; báo khi thu thập hỏng hoặc chạy lại), `digest.py` (8h sáng) | Task Scheduler `TikTokViralDigest` |
| AI | `analyzer.py`: 6 khung hình (ffmpeg) + Whisper `small` + Claude | faster-whisper (~0,5 GB model), anthropic, tính phí |
| YouTube Shorts | `yt_client.py`, `yt_collect.py` (Data API v3, đếm quota) | `YOUTUBE_API_KEY` |
| Ý tưởng, bình luận, tải | `ideas.py`, `comments.py`, `downloader.py` | dtk |
| Giao diện | `app.py` + các `*_view.py` (Streamlit, khoảng 2.000 dòng) | streamlit |

Dữ liệu trong `data/tiktok.db` (48,9 MB):

| Bảng | Số dòng |
|---|---|
| videos | 21.646 (TikTok 21.300, YouTube 346) |
| snapshots | 120.603 (từ 2026-11-26 đến 2026-12-11) |
| video_tags | 87.360 |
| video_sources | 22.784 |
| authors | 13.926 |
| item_snapshots | 196 |
| hashtags | 20 |
| alerts | 15 |
| downloads | 6 |
| ideas | 2 |
| ai_analyses | 1 |

### Đã thử tự ký với API web TikTok (không cần dtk)

| Việc dtk đang làm | API web tự ký | Kết quả |
|---|---|---|
| hashtag | `/api/challenge/detail/` | ✅ chạy (tab Tìm viral đang dùng) |
| hashtag/posts | `/api/challenge/item_list/` | ✅ có authorStats → có follower, tính được outlier |
| video (chụp lại số liệu) | `/api/item/detail/?itemId=` | ✅ trả về stats + music.id |
| music | `/api/music/detail/?musicId=` | ✅ có `videoCount` |
| video/comments | `/api/comment/list/` | ❌ **403 khi dùng danh tính khách** → xem rủi ro R2 |
| downloads | (đã có engine tải TikTok của app qua yt-dlp) | ✅ |

## 2. Kiến trúc trong MutilDownlader

```
engines/tiktok_search.py   (đã có: ký + gọi API, thêm item_detail, music_detail)
viral/
  db.py        schema + migrate, dùng chung data.db của app (bảng tiền tố v_)
  collect.py   thu thập 1 lượt: hashtag → trang video → lưu snapshot; chụp lại video gần đây
  hunt.py      săn từ khoá + hashtag liên quan, theo dõi / bỏ theo dõi
  scoring.py   Viral Score bằng Python thuần (không pandas)
  trends.py    (7b) âm thanh / hashtag sắp trend
  importer.py  nhập tiktok.db của TVV
  scheduler.py vòng thu thập nền khi app mở + lệnh --collect cho Task Scheduler
ui/  tab "Săn viral" thay cho tab "Tìm viral TikTok" hiện có
```

Nguyên tắc:
- **Không thêm thư viện nặng.** Không dùng pandas, numpy hay streamlit. Phần tính điểm chạy trên tối đa vài chục nghìn dòng, dùng SQL + Python thuần là đủ: phần trăm thứ hạng bằng `sorted` + `bisect`, và `exp` lấy từ `math`. Mục tiêu exe vẫn **≤ 50 MB** và RAM lúc rảnh **≤ 200 MB**.
- Mọi request TikTok đi qua **một `Throttle` chung** với tab tìm kiếm. Thu thập dùng nhịp chậm hơn (≈4 giây/request như `delay_seconds` cũ) và có cooldown tăng dần khi bị chặn, giống engine Douyin.
- Thu thập chạy trên **một luồng nền duy nhất**. Giao diện chỉ đọc DB, không bao giờ chờ mạng.
- Danh sách hashtag mặc định và danh sách theo dõi lưu trong bảng `v_watch`, sửa ngay trên giao diện, không cần file YAML nữa.

## 3. GĐ 7a — Lõi

### 3.1 Dữ liệu (`viral/db.py`)
Đặt trong `%LOCALAPPDATA%\MutilDownlader\data.db`, cùng file với hàng đợi tải. Các bảng giữ cấu trúc của TVV để nhập 1:1:
- `v_authors`, `v_videos` (+ `platform`), `v_video_tags`, `v_video_sources`, `v_snapshots`, `v_hashtags`, `v_runs`
- `v_watch(tag, niche, source: default|hunt|manual, added_at, enabled)`
- Index: `v_snapshots(video_id, captured_at)`, `v_videos(created_at)`, `v_video_sources(niche)`
- Bật WAL (đã bật cho app). Ghi dữ liệu theo lô trong một transaction cho mỗi trang video.

### 3.2 Thu thập (`viral/collect.py`)
1. Với mỗi hashtag đang bật trong `v_watch`: tìm `challengeId` (lưu cache trong `v_hashtags`), lấy N trang (mặc định 3 × 20), upsert author, video, tag, source và thêm 1 snapshot.
2. Chụp lại: các video ≤ 7 ngày tuổi có điểm cao nhất chưa xuất hiện ở bước 1, tối đa 60 video, mỗi video gọi `item/detail`.
3. Ghi `v_runs` (số video, số lỗi, ghi chú). Nếu bị chặn: dừng lượt, ghi lỗi; lượt sau chạy lại bình thường.
4. Lịch chạy (`viral/scheduler.py`), người dùng chọn trong Cài đặt:
   - **Khi app đang mở**: luồng nền chạy mỗi 120 phút (đổi được). Có nút "Thu thập ngay" và hiện thời điểm lượt tiếp theo.
   - **Kể cả khi app tắt**: app tạo task Windows `MutilDownlader Viral` gọi `MutilDownlader.exe --collect` (tạo và gỡ bằng `schtasks`, **chỉ khi người dùng bấm bật**).
   - Lệnh `--collect` chạy một lượt rồi thoát, không mở cửa sổ và không tải WebView2.

### 3.3 Viral Score (`viral/scoring.py`)
> **Đổi 2026-12-12 (công thức 2):** backtest (`viral/backtest.py`) cho thấy view/giờ một mình đoán view 48 giờ sau tốt hơn công thức TVV (0,82 so với 0,65), gia tốc không đoán được gì (0,00). Trọng số mới: velocity 0,80 · outlier 0,10 · freshness 0,10; chọn trên nửa đầu dữ liệu, giữ được ở nửa sau (0,63 → 0,77). Điểm dồn lên cao hơn nên ngưỡng Telegram 85 → 96 (cài đặt cũ đang để 85 được tự chuyển). Phần dưới là công thức ban đầu.

Giữ nguyên công thức TVV để điểm cũ và mới so được với nhau:
- `velocity`: tốc độ tăng view/giờ giữa 2 lần chụp gần nhất. Nếu chưa có 2 lần chụp thì lấy view / tuổi video (giờ).
- `engagement` = (like + 2·comment + 3·share + 2·save) / view
- `outlier` = view / max(follower, 100)
- `freshness` = exp(−ln2 · tuổi / 72h)
- `accel`: (v_mới + k) / (v_trước + k). Ngưỡng 🚀 / 📉 và hằng số k chép từ `scoring.py` của TVV.
- Điểm = trọng số × phần trăm thứ hạng (xếp riêng theo nền tảng), thang 0–100. **Điểm trong ngách** dùng cùng công thức nhưng chỉ xếp hạng trong ngách.
- Tính lại sau mỗi lượt thu thập, lưu cache vào bảng `v_scores` để giao diện mở ngay.
- Mục tiêu: 25.000 video tính xong **< 2 giây**. Có test so điểm với `scoring.py` gốc trên cùng dữ liệu, sai lệch ≤ 0,5 điểm.

### 3.4 Săn ngách (`viral/hunt.py`)
- Từ khoá → hashtag (dùng lại `hashtag_candidates`) → 3 trang. Sau đó tìm hashtag liên quan **có chứa từ khoá** trong tag của các video vừa lấy (đếm tần suất), săn thêm tối đa 3 hashtag, tất cả gán cùng nhãn ngách.
- Trả về danh sách hashtag liên quan (kèm số lần xuất hiện) để bấm săn tiếp.
- "☆ Theo dõi": thêm hashtag chính và các hashtag đã săn vào `v_watch` (source=hunt). "Bỏ theo dõi" thì xoá.
- Tìm theo @kênh và tìm đúng cụm từ (có cookie) giữ như tab hiện tại. Kết quả cũng được lưu vào DB, gán ngách là `@kênh`.

### 3.5 Giao diện — tab "Săn viral" (thay tab "Tìm viral TikTok")
- **Thanh trên**:
  - ô săn (ngách / #hashtag / @kênh) + nút Săn
  - chọn ngách (Tất cả + danh sách)
  - công tắc 🌐 Toàn bộ / 🗂 Theo ngách
  - trạng thái thu thập ("lượt trước 10:42 · 1.240 video · lượt sau 12:42", nút Thu thập ngay)
- **Bộ lọc**: tuổi video (24h / 3 ngày / 7 ngày / 30 ngày / mọi lúc), xu hướng (🚀 / 📉 / tất cả), điểm tối thiểu, view tối thiểu, chỉ video chưa tải.
- **Sắp xếp**: Viral Score, 🚀 đang tăng tốc, view/giờ, ER%, mới nhất.
- **Lưới thẻ**:
  - ảnh bìa, huy hiệu điểm (màu theo mức), 🚀/📉
  - view/giờ, view, like, share, save, ER
  - tuổi video, @kênh, follower
  - nút Tải / Mở TikTok / ☆ Lưu ý tưởng (7b)
- Chọn nhiều để tải hàng loạt, nút "Tải top N đang lọc". **Video đã tải được đánh dấu** bằng cách so với lịch sử tải của app.
- Hiện 60 thẻ đầu, cuộn để xem thêm. Lọc và sắp xếp chạy trên máy (SQL có `LIMIT` + `OFFSET`).
- **Popup chi tiết**:
  - biểu đồ view theo thời gian vẽ bằng SVG thuần từ các snapshot, không dùng thư viện
  - "Hạng #3/981 trong ngách rubik"
  - danh sách tag, nhạc nền
- **Quản lý theo dõi** (trong tab, nút ⚙): bật/tắt hashtag, sửa nhãn ngách, đổi số trang mỗi hashtag.
- Xuất CSV danh sách đang lọc (đã có).

### 3.6 Nhập dữ liệu cũ (`viral/importer.py`)
- Trong Cài đặt có nút "Nhập dữ liệu từ tiktok-video-virals…". Chọn file `tiktok.db` (tự gợi ý `F:\tiktok-video-virals\data\tiktok.db`). Có thêm lệnh dòng lệnh `--import-tvv <đường dẫn>`.
- Mở file **chỉ đọc** (`file:...?mode=ro`), chép sang từng bảng bằng `INSERT OR IGNORE`, chạy lại nhiều lần vẫn an toàn.
- Chép watchlist: lấy từ `F:\tiktok-video-virals\watchlist.yaml` và mục `hashtags:` trong `config.yaml`. Đọc bằng parser nhỏ tự viết cho đúng 2 dạng dòng này, để khỏi phải thêm pyyaml.
- Dữ liệu YouTube (346 video) được nhập luôn, nhưng chỉ hiện khi có YouTube (GĐ 7c).
- Bảng `ideas`, `alerts`, `ai_analyses`, `item_snapshots` nhập ở GĐ tương ứng.
- Mục tiêu: 120.000 snapshot nhập xong **< 15 giây**, có thanh tiến độ.

### 3.7 Kiểm thử 7a
- Test offline:
  - chấm điểm, so với kết quả của TVV trên một DB mẫu nhỏ
  - parser trang `challenge/item_list` và `item/detail`
  - importer chạy trên DB mẫu, chạy 2 lần cho kết quả như nhau
  - tìm hashtag liên quan, parser YAML watchlist
- Test thật:
  - 1 lượt thu thập 3 hashtag
  - săn "rubik" kèm hashtag liên quan
  - nhập `tiktok.db` thật, sau đó so số dòng và top 20 điểm với dashboard Streamlit
- Đo trên exe: kích thước, RAM khi rảnh và khi đang thu thập, thời gian mở tab với 25.000 video.

### 3.8 Chuyển đổi
Khi 7a chạy ổn, **bạn** quyết định tắt task cũ `TikTokViralCollector` (lệnh `Disable-ScheduledTask`) để hai bên không cùng gọi TikTok. Docker/dtk lúc đó cũng có thể tắt. Tôi không tự tắt task cũ.

## 4. GĐ 7b — Xu hướng, xếp hạng, ý tưởng, xem video

- **Âm thanh / hashtag sắp trend** (`viral/trends.py`):
  - Mỗi lượt chọn khoảng 45 âm thanh và 30 hashtag có view/giờ cộng dồn cao nhất, cộng những cái đang lên.
  - Gọi `music/detail` / `challenge/detail` để lấy tổng số video toàn TikTok, lưu `v_item_snapshots`.
  - Tính +video/ngày, %/ngày và trạng thái 🔥 Bùng nổ / 📈 Đang lên / 🆕 Mới xuất hiện / 📉 Hạ nhiệt, ngưỡng giữ như TVV.
  - Bấm một dòng → xem các video tiêu biểu.
- **Bảng xếp hạng**: top 5 mỗi ngách (ngách ≥ 10 video), xếp theo điểm trong ngách.
- **Sổ ý tưởng**:
  - Bảng `v_ideas` giữ cấu trúc của TVV.
  - Giao diện 3 cột 💡 Ý tưởng → 🎬 Đang làm → ✅ Đã đăng; nút ☆ trên thẻ để lưu nhanh.
  - Sửa, xoá, tìm kiếm, xuất Markdown.
- **Xem trước video trong popup**: tải tạm vào thư mục cache của app (giữ 40 file gần nhất) qua engine tải TikTok sẵn có, phát bằng `<video>`. Tải lỗi thì chuyển sang trình phát nhúng của TikTok.
- **Bình luận**: tự ký `comment/list` bị 403 nên làm theo thứ tự:
  1. thử lại với cookie `ttwid` của khách (lấy giống cách engine Douyin lấy)
  2. nếu vẫn bị chặn, dùng yt-dlp `getcomments` (API app TikTok)
  3. nếu vẫn không được, dùng cookie TikTok trong Cài đặt

  Mỗi lần lấy 20 bình luận, có nút "Xem thêm", sắp xếp Nổi bật / Nhiều like. Không lưu vào DB.

> **7b đã làm (2026-12-11):** xu hướng khớp bản gốc (âm thanh 156/156 cùng trạng thái và thứ tự top 20; hashtag 2.202/2.210, lệch do bản gốc tách hashtag có dấu cách thành nhiều từ). Bình luận: phương án 1 (cookie khách `ttwid`) vẫn 403, phương án 2 (yt-dlp) trả 0 bình luận → dùng phương án 3 (cookie TikTok trong Cài đặt): đã thử với cookie thật ngày 2026-12-11, lấy được bình luận nhiều trang (mỗi trang 16–17 vì TikTok lọc bớt) và "Đúng cụm từ" cũng chạy. Lỗi 403 khi đọc bình luận không làm bộ thu thập phải chờ.

## 5. GĐ 7c — Tuỳ chọn (bật trong Cài đặt, tắt sẵn)

- **Telegram**:
  - Ô token + nút "Tìm chat id & gửi thử" (làm giống `notify.py --setup`).
  - Báo video nóng: Score ≥ 85, ≤ 24h, đã đo được tốc độ, tối đa 5 tin/lượt, mỗi video chỉ báo một lần. Các tuỳ chọn: chỉ video đang tăng tốc, chỉ ngách theo dõi, dùng điểm trong ngách.
  - Báo khi thu thập hỏng hoặc chạy lại, chỉ khi trạng thái đổi.
  - Bản tin 8:00 gửi trong lượt thu thập đầu tiên sau 8h mỗi ngày, mỗi ngày một lần.
  - Bảng `v_alerts`, `v_notify_state` nhập từ TVV để không báo lại video cũ.
- **YouTube Shorts**:
  - Dùng key Data API v3 dán trong Cài đặt.
  - Gồm: thịnh hành VN ≤ 3 phút, làm mới số liệu, tìm theo từ khoá mỗi 6 giờ.
  - Đếm quota theo ngày, dừng tìm kiếm trước giới hạn.
  - Nút nền tảng Tất cả / TikTok / YouTube. Tải YouTube dùng luôn engine yt-dlp của app, nên **TVV chưa tải được YouTube nhưng app này tải được**.
- **Phân tích AI** (tính phí, chỉ chạy khi bấm):
  - Cắt khung hình bằng ffmpeg sẵn có, gửi Claude kèm số liệu.
  - Model mặc định `claude-opus-5-5`, chọn được `claude-haiku-5-5`. Key lấy từ Cài đặt hoặc biến môi trường. Kết quả lưu `v_ai_analyses`.
  - **Whisper không đóng gói vào exe**: quá nặng (thư viện + model ~0,5 GB). Mặc định chỉ dùng phụ đề có sẵn của video (yt-dlp lấy được phụ đề TikTok/YouTube nếu có). Có thể bật Whisper ở dạng plugin tải riêng; việc này cần bạn đồng ý trước khi làm.
  - Gửi lên Claude chỉ gồm khung hình, số liệu và chữ của video, **không gửi gì khác của máy**.

> **7c đã làm (2026-12-11):** cả ba mục. Telegram và YouTube thử bằng token/key giả (báo lỗi đúng) và test tự động; chưa thử với token/key thật. AI dùng Anthropic SDK chính thức (`claude-opus-5-5`, effort chọn được, `fallbacks: "default"` khi Claude từ chối vì an toàn; Haiku không có fallback). Phụ đề: lấy phụ đề có sẵn, với YouTube chỉ lấy bản gốc / vi / en (bỏ bản dịch máy). Bản phân tích cũ của TVV hiển thị lại được ($0,088/lượt Opus). Exe 46 → 60 MB (pydantic, httpx2 của SDK; bỏ `tzdata` không dùng).

## 6. Rủi ro và cách xử lý

| # | Rủi ro | Cách xử lý |
|---|---|---|
| R1 | TikTok đổi chữ ký hoặc siết danh tính khách → thu thập hỏng | Chữ ký nằm trong `vendor/dtk_signing`, cập nhật từ bản Evil0ctal mới là xong. Có báo trạng thái và ghi lỗi; lượt hỏng không làm hỏng dữ liệu. Chạy tạm bằng dtk/Docker cũ vẫn được vì TVV vẫn còn nguyên. |
| R2 | `comment/list` 403 | Ba phương án ở mục 4. Nếu cả ba thất bại thì ẩn mục bình luận, không ảnh hưởng phần khác. |
| R3 | Bị chặn vì quét nhiều | Throttle chung, nghỉ ≈4 giây/request, cooldown tăng dần, giới hạn số trang. Lượng request mặc định bằng TVV (đã chạy 15 ngày ổn). |
| R4 | DB lớn dần (snapshots tăng ~8.000/ngày) | Gộp snapshot >30 ngày còn 1 bản/ngày; nút "Dọn dữ liệu cũ"; VACUUM khi tắt app nếu file > 200 MB. |
| R5 | Điểm lệch so với TVV | Test so sánh ở mục 3.7 trước khi chuyển đổi. |
| R6 | Hai bộ thu thập chạy cùng lúc (TVV + app) | Ghi rõ ở bước chuyển đổi. App hiện cảnh báo nếu thấy task `TikTokViralCollector` đang bật. |
| R7 | Exe phình | Không thêm thư viện nặng; mỗi GĐ đo lại kích thước và RAM, vượt mục tiêu thì dừng lại xem xét. |

## 7. Ngoài phạm vi
- Instagram và Facebook Reels (`PLAN-reels.md` của TVV): để sau GĐ 7, vì cần token Meta.
- Chia sẻ dashboard qua mạng hoặc nhiều người dùng.
- Đăng lại video của người khác: công cụ chỉ dùng để tham khảo cá nhân.

## 8. Thứ tự làm và điểm dừng
1. 7a → build exe → bạn dùng thử, nhập dữ liệu thật, so với dashboard cũ → **bạn quyết định tắt TVV hay chạy song song**.
2. 7b → build → dùng thử.
3. 7c: chỉ làm những mục bạn chọn (Telegram / YouTube / AI).

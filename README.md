# MutilDownlader

App Windows gọn nhẹ để tải video từ **Douyin, TikTok, YouTube, Instagram** (và Facebook, X, Bilibili… qua yt-dlp).

- **Douyin**: engine riêng, lấy từ `F:\douyin-api` (bộ ký ABogus + websign của Evil0ctal, ttwid khách). Không cần cookie, tải bản không logo, có giới hạn tốc độ và tự nghỉ khi bị chặn.
- **Các nền tảng khác**: yt-dlp, chỉ được nạp khi cần.
- Giao diện: cửa sổ WebView2 (có sẵn trong Windows 11). Nếu máy thiếu WebView2 thì tự mở bằng trình duyệt.

## Chạy

| Cách | Lệnh |
|---|---|
| Bản exe | `dist\MutilDownlader\MutilDownlader.exe` (chép nguyên thư mục đi đâu cũng chạy được, không cần Python) |
| Từ mã nguồn | nhấp đúp `run.bat`, hoặc `python main.py` |
| Giao diện trong trình duyệt | `python main.py --browser` |
| Dòng lệnh | `python main.py --cli <link…> [-o thư_mục] [-q best\|1080\|720\|mp3] [--force]` |
| Build lại exe | `build.bat` |

## Tính năng
- Dán nhiều link hoặc cả đoạn văn bản chia sẻ, kéo thả file `.txt`. Khi mở cửa sổ, app gợi ý tải nếu clipboard đang có link.
- Hàng đợi: tạm dừng, tiếp tục (tải nối tiếp phần đã có), huỷ. Tắt app giữa chừng thì lần mở sau tự chạy tiếp.
- Bỏ qua link đã tải (theo mã video). Tab Lịch sử có tìm kiếm, mở file, tải lại.
- Chất lượng: Tốt nhất / 1080p / 720p / MP3. Douyin ưu tiên H.264 để mở được trên mọi máy.
- Cài đặt: thư mục lưu, mẫu tên file `{author} {title} {id} {date} {platform}`, số video tải cùng lúc, giới hạn Douyin (video/phút), cookie trình duyệt, proxy, đường dẫn ffmpeg.

## Chống bị chặn khi tải nhiều Douyin
- Chỉ giới hạn **lệnh gọi API lấy thông tin** (mặc định 18 video/phút, cho phép dồn 5 lệnh liền, thời gian giữa các lệnh dao động ±30%). Tải file từ CDN thì không giới hạn.
- Phân biệt "bị chặn" (HTTP 403/429…, trả về 200 nhưng rỗng, trang xác minh) với "video không tồn tại". Video không tồn tại thì báo lỗi luôn, không nghỉ.
- Bị chặn thì nghỉ 60 giây, lần sau nghỉ gấp đôi lần trước (tối đa 30 phút), đổi bộ token khách mới rồi thử lại. Nếu đã cấu hình cookie trình duyệt thì chuyển sang yt-dlp.
- Request gửi đi giống Chrome thật (dùng curl_cffi) và kiểm tra SSL bình thường.

## Lưu ý
- **YouTube** cần JS runtime: `deno`, hoặc **Node.js ≥ 22** (Node 20 không được yt-dlp hỗ trợ). Có thể đặt `deno.exe` hoặc `qjs.exe` cạnh file exe. Thiếu thì app hiện cảnh báo, và một số định dạng có thể thiếu hoặc lỗi 403.
- **ffmpeg**: cần cho 1080p trở lên trên YouTube và để xuất MP3. App tự tìm trong PATH, cạnh exe, hoặc theo đường dẫn trong Cài đặt.
- **Instagram** thường bắt đăng nhập: chọn "Cookie trình duyệt" là trình duyệt bạn đã đăng nhập Instagram.
- Dữ liệu (cài đặt, hàng đợi, lịch sử) lưu ở `%LOCALAPPDATA%\MutilDownlader\data.db`.
- Chỉ tải nội dung bạn có quyền sử dụng.

## Cấu trúc
```
main.py            điểm vào (cửa sổ / --browser / --cli)
ui_host.py         cầu nối JS ↔ Python, chế độ trình duyệt dự phòng
ui/                giao diện HTML/CSS/JS
core/              hàng đợi (jobs), SQLite (store), tải HTTP (downloader), ratelimit, http
engines/douyin/    engine Douyin (urls, tokens, api, classify, parser, engine)
engines/ytdlp_engine.py
vendor/dtk_signing bộ ký Evil0ctal (Apache-2.0, xem LICENSE/NOTICE)
tests/             pytest (chạy offline)
```

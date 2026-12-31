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
- Danh sách tải: chọn kiểu Lưới / Danh sách / Gọn và cỡ Nhỏ / Vừa / Lớn (app nhớ lựa chọn), lọc theo trạng thái, tìm theo tên, nhóm theo ngày. Bấm vào ảnh để xem ngay trong app (← → chuyển video, S chọn, Space dừng); nút ▶ mở bằng trình phát của máy. Video H.265 được chuyển sang bản xem nhỏ bằng ffmpeg ngay trong lúc phát (5 phút đầu). Trang Lịch sử có cùng các lựa chọn, lọc theo nền tảng.
- Dự án: nhập tên ở ô “Dự án” trước khi tải, video vào thư mục `<thư mục lưu>\<tên dự án>`. Tích chọn nhiều video (giữ Shift để chọn cả đoạn) để chuyển vào dự án, chép ra thư mục khác, tải lại hoặc xoá khỏi danh sách. Nút “＋” cạnh ô Dự án tạo sẵn thư mục dự án.
- Đổi tên dự án: chọn dự án ở ô lọc rồi bấm ✎. Thư mục trên máy đổi tên theo; app hỏi lại nếu CapCut đang dùng video trong đó, và không đổi gì nếu có file đang mở.
- Thông báo Windows khi tải xong cả hàng chờ, chỉ hiện khi bạn đang ở cửa sổ khác (tắt được trong Cài đặt → Tải).
- “✔ Đã dùng”: đánh dấu video đã làm xong (nút ✔ trên từng video, nút trên thanh chọn nhiều video, hoặc phím D khi xem trước). Lọc theo Chưa dùng / Đang trong CapCut / Đã dùng ở Tải xuống và Lịch sử; nhãn cũng hiện ở Săn viral và Kênh tôi. App không tự đánh dấu. Dấu vẫn còn khi tải lại hoặc xoá khỏi lịch sử. Video đánh dấu ở đây sẽ ẩn khỏi gợi ý của mọi kênh; đánh dấu trong Kênh tôi chỉ ẩn ở kênh đó.
- CapCut (Windows): chọn video rồi bấm “🎬 Đưa vào CapCut” để tạo một dự án CapCut mới có sẵn các clip trên timeline, theo thứ tự đã chọn. Clip được liên kết tới file gốc (không chép), nên video đang dùng trong CapCut (kể cả khi bạn tự kéo vào) có nhãn “🎬 CapCut”, và app hỏi lại trước khi chuyển chúng sang thư mục khác. Dự án CapCut cũ không bị đụng tới.
- Video có file đã bị xoá hoặc dời đi được gắn nhãn “Mất file” và có nút tải lại.
- **Thùng rác**: mục xoá khỏi danh sách tải, lịch sử hoặc sổ ý tưởng vào Thùng rác và khôi phục được (có nút Hoàn tác ngay sau khi xoá). Nút “Xoá cả file” (thanh chọn nhiều video, hoặc phím Delete khi xem trước) chuyển cả file vào thư mục ẩn `.mdl-trash` trong thư mục lưu. Tự xoá vĩnh viễn sau 30 ngày (Cài đặt → Lưu file: 7 / 30 / 90 ngày hoặc không tự dọn).
- **Dung lượng**: thanh bên trái hiện chỗ trống của ổ lưu video (đỏ khi còn dưới 5 GB). Nút “Dọn” cho xem dung lượng của Thùng rác, bản xem trước và video đã tải, rồi xoá hai mục đầu nếu bạn chọn; video đã tải không bị đụng tới.
- **Cập nhật**: bản exe hỏi GitHub Releases khi mở (tắt được trong Cài đặt → Cập nhật). Bấm Cập nhật thì app tải zip, đối chiếu SHA-256, đóng, thay `MutilDownlader.exe` và `_internal` rồi mở lại; lỗi giữa chừng thì trả lại bản cũ. App nhận ra bản mới qua tag `v<phiên bản>-b<số bản>` và file `…-win64.zip` của release.
- Ảnh bìa được lưu vào `%LOCALAPPDATA%\MutilDownlader\thumbs` vì link ảnh của các nền tảng hết hạn sau ít ngày. Video cũ mất ảnh thì lấy một khung hình từ file đã tải (cần ffmpeg).
- Hàng đợi: tạm dừng, tiếp tục (tải nối tiếp phần đã có), huỷ. Tắt app giữa chừng thì lần mở sau tự chạy tiếp.
- Bỏ qua link đã tải (theo mã video). Tab Lịch sử có tìm kiếm, mở file, tải lại.
- Chất lượng: Tốt nhất / 1080p / 720p / MP3. Douyin ưu tiên H.264 để mở được trên mọi máy.
- Độ nét: chọn “Tốt nhất” thì Douyin lấy bản gốc người đăng tải lên khi bản đó nặng hơn hẳn bản nén (tắt được trong Cài đặt → Lưu file). TikTok chỉ cho lấy bản nén của web, app chọn bản có độ phân giải cao nhất. Bản xem trong app của video H.265 tối đa 1080p.
- Ngôn ngữ: Cài đặt → Giao diện → Tiếng Việt / English, đổi ngay không cần mở lại app. Bản dịch nằm ở `ui/en.js` (mỗi dòng: câu tiếng Việt ⇒ câu tiếng Anh), thêm chữ mới vào giao diện thì thêm một dòng ở đó. Tin Telegram, phân tích AI và kịch bản vẫn bằng tiếng Việt.
- Cài đặt: thư mục lưu, mẫu tên file `{author} {title} {id} {date} {platform}`, số video tải cùng lúc, giới hạn Douyin (video/phút), cookie trình duyệt, proxy, đường dẫn ffmpeg.

## Săn viral TikTok (tab ★ Săn viral)
- **Săn ngách:** gõ từ khoá (vd. `rubik`, `decor phòng trọ`), `#hashtag` hoặc `@kênh`. App lấy video của hashtag chính, tự săn thêm tối đa 3 hashtag liên quan có chứa từ khoá, rồi gợi ý các hashtag liên quan khác để bấm săn tiếp vào cùng ngách.
- **Viral Score 0–100** (công thức 2, chỉnh theo màn 🎯 Độ chính xác ngày 12/12/2026): tốc độ tăng view/giờ 80%, view so với follower 10%, độ mới 10%. Công thức cũ của tiktok-video-virals (35/25/15/10/15, có tương tác và gia tốc) đoán view 48 giờ sau kém hơn (tương quan 0,65 so với 0,78); ngưỡng Telegram theo đó đổi 85 → 96.
- **📈 Kênh tôi** (tab riêng): theo dõi nhiều kênh YouTube cùng lúc (thêm bằng link @kênh, cần YouTube API key). Bảng so sánh các kênh (người đăng ký, video và view 7/30 ngày, view thường gặp, video tốt nhất tuần); bấm một kênh để xem view sau 24 / 48 giờ, mỗi video so với mức thường, cụm từ tiêu đề và giờ đăng tốt / kém hơn. Mỗi lượt thu thập tự cập nhật mọi kênh (~2–4 đơn vị quota mỗi kênh).
- **🎯 Gợi ý cho kênh** (trong chi tiết mỗi kênh ở tab Kênh tôi): từ khoá chủ đề tự lấy từ tiêu đề kênh (sửa được), app tìm video TikTok/YouTube 7 ngày qua có nhắc tới, xếp theo Độ hợp kênh (50% khớp chủ đề + 40% Viral Score + 10% độ dài gần video của kênh); mỗi từ khoá tối đa nửa danh sách, bấm từ khoá để lọc. Mỗi 12 giờ tự tìm thêm Shorts trên YouTube theo từng từ khoá (100 đơn vị quota mỗi từ). Nút Tải, ✍️ (chi tiết + viết kịch bản), Đã dùng (ẩn khỏi gợi ý). Không dùng AI, miễn phí.
- **Telegram: bản tin kênh tôi** (mỗi sáng, ngay sau bản tin săn viral; tắt / gửi thử trong Cài đặt → Telegram): mỗi kênh ở tab Kênh tôi một tin — video 3 ngày qua đang vượt mức thường (×1,5 trở lên) hoặc kém (×0,5 trở xuống, sau 24 giờ), và 5 nguyên liệu hợp kênh chưa từng gửi.
- **Tải cả kênh / playlist** (tab Tải xuống): dán link kênh YouTube (`@ten`, `/shorts`, `/channel/…`), playlist (`playlist?list=…`) hoặc trang TikTok `@ten` → danh sách 50–500 video mới nhất kèm lượt xem, ngày đăng, độ dài; lọc (mới nhất / nhiều view, trong 7–365 ngày, chỉ Shorts, view tối thiểu, ẩn video đã tải), chọn rồi tải một lần. YouTube dùng API key nếu có (≈1 đơn vị quota / 50 video), không có thì yt-dlp (không có view / ngày).
- **✍️ Kịch bản cho kênh tôi** (popup video): Claude đọc hồ sơ kênh của bạn (Cài đặt → Kênh của tôi, "Lấy từ kênh" đọc dữ liệu công khai qua YouTube API) cùng số liệu, phụ đề, khung hình hoặc phần phân tích AI đã có, rồi viết góc kể chuyện, 5 tiêu đề theo kiểu kênh, kịch bản theo từng giây, mô tả kèm hashtag và ý phần 2. Lưu vào sổ Ý tưởng; tính phí theo lượt, chọn model riêng (Haiku để viết nháp).
- **Theo dõi tự động** (nút trong tab Săn viral): danh sách ngách bên trái (trong nước / nước khác, số hashtag, video, video mới 7 ngày); bên phải sửa tên ngách (trùng tên thì gộp), đổi nước, tạm dừng, xoá ngách; thêm nhiều hashtag một lần (cách nhau dấu phẩy), bật/tắt, xoá, chuyển hashtag sang ngách khác (kèm video đã lấy). **💡 Gợi ý hashtag**: hashtag hay đi kèm trên video của ngách mà chưa theo dõi (miễn phí), hoặc 🔎 tìm từ 30 video mới của một hashtag trên TikTok (2 lượt gọi). Nút cập nhật tổng số video của hashtag trên TikTok.
- **🎯 Độ chính xác**: chấm lại điểm trên dữ liệu cũ (chỉ dùng số liệu có tới lúc đó) và so với view tăng thật sau đó (TikTok 48 giờ, YouTube 24 giờ vì Shorts lên nhanh và được thu thập dày hơn); có bảng chọn ngưỡng cảnh báo cho từng nền tảng. Có thang **Toàn bộ** và **Theo ngách**; 🚀 tăng tốc / 📉 hạ nhiệt cần ít nhất 3 lần chụp số liệu.
- **Theo dõi tự động:** bấm "☆ Theo dõi tự động" sau khi săn. Bật thu thập trong Cài đặt → Săn viral (mặc định mỗi 120 phút khi app mở). Muốn thu thập cả khi tắt app: bấm "Bật" để tạo task Windows chạy `MutilDownlader.exe --collect` (log ở `%LOCALAPPDATA%\MutilDownlader\viral.log`).
- **Nhập dữ liệu cũ:** Cài đặt → Săn viral → "Nhập dữ liệu…" (hoặc `MutilDownlader --import-tvv F:\tiktok-video-virals\data\tiktok.db`). File cũ chỉ được đọc; nhập lại nhiều lần không bị trùng.
- **🎵 Âm thanh / # Hashtag sắp trend:** xếp theo số video mới mỗi ngày (7 ngày) và, khi có 2 lượt thu thập cách nhau ≥1,5 giờ, theo số video toàn TikTok tăng/ngày: 🔥 Bùng nổ, 🆕 Mới xuất hiện, 📈 Đang lên, 📉 Hạ nhiệt. Bấm một dòng để xem video tiêu biểu.
- **🏆 Top theo ngách:** top 5 mỗi ngách (≥10 video) theo điểm trong ngách.
- **⭐ Sổ ý tưởng:** ☆ trên thẻ để lưu nhanh, hoặc lưu kèm ghi chú trong popup; bảng 💡 Ý tưởng → 🎬 Đang làm → ✅ Đã đăng, xuất Markdown.
- **Popup video:** "▶ Xem video ngay đây" tải bản xem trước H.264 vào bộ nhớ tạm (giữ 40 video, không tính là đã tải). Bình luận cần cookie TikTok đã đăng nhập (Cài đặt), vì TikTok từ chối khách.
- **Tuỳ chọn (Cài đặt → Săn viral, tắt cho tới khi dán key/token):**
  - **Telegram:** báo video nóng sau mỗi lượt (mỗi video một lần), báo khi thu thập hỏng/chạy lại, bản tin 8:00.
  - **YouTube Shorts:** key YouTube Data API v3 miễn phí; bảng thịnh hành + tìm theo từ khoá, đếm quota 10.000/ngày. Bảng thịnh hành đọc theo từng chuyên mục (~300 Shorts mỗi lượt thay vì ~15). **Nhiều nước:** Cài đặt → Săn viral → "Theo dõi thêm nước khác" (tối đa 6; ~270 Shorts và ≈ 500 quota/ngày mỗi nước). Mỗi nước chấm điểm riêng, lọc bằng ô **Nước** trong danh sách, không gửi cảnh báo Telegram. TikTok: nguồn "Dành cho bạn" theo IP của máy, nhưng hashtag thì toàn cầu: trong **Theo dõi tự động** thêm hashtag bằng tiếng nước đó (`lifehack`, `料理`, `먹방`…) và chọn **nước cho ngách**; video của ngách đó chấm điểm riêng, lọc bằng ô Nước, không gửi Telegram. Hashtag chữ Nhật/Hàn/Thái được giữ nguyên. Lọc nền tảng TikTok / YouTube / Tất cả; tải bằng engine yt-dlp của app.
  - **🤖 Phân tích AI** trong popup: gửi ~6 khung hình + phụ đề có sẵn + số liệu cho Claude (mặc định Opus 5.5, ≈ $0,05–0,15/lượt), kết quả lưu lại; không dùng Whisper.
- Không cần Docker/dtk: app tự ký request TikTok. Dữ liệu nằm ở `%LOCALAPPDATA%\MutilDownlader\viral.db`.

## Chống bị chặn khi tải nhiều Douyin
- Chỉ giới hạn **lệnh gọi API lấy thông tin** (mặc định 18 video/phút, cho phép dồn 5 lệnh liền, thời gian giữa các lệnh dao động ±30%). Tải file từ CDN thì không giới hạn.
- Phân biệt "bị chặn" (HTTP 403/429…, trả về 200 nhưng rỗng, trang xác minh) với "video không tồn tại". Video không tồn tại thì báo lỗi luôn, không nghỉ.
- Bị chặn thì nghỉ 60 giây, lần sau nghỉ gấp đôi lần trước (tối đa 30 phút), đổi bộ token khách mới rồi thử lại. Nếu đã cấu hình cookie trình duyệt thì chuyển sang yt-dlp.
- Request gửi đi giống Chrome thật (dùng curl_cffi) và kiểm tra SSL bình thường.

## Lưu ý
- **YouTube** cần JS runtime: `deno`, hoặc **Node.js ≥ 22** (Node 20 không được yt-dlp hỗ trợ). Có thể đặt `deno.exe` hoặc `qjs.exe` cạnh file exe. Thiếu thì app hiện cảnh báo, và một số định dạng có thể thiếu hoặc lỗi 403.
- **ffmpeg**: cần cho 1080p trở lên trên YouTube và để xuất MP3. App tự quét khi mở (đường dẫn trong Cài đặt, cạnh exe, PATH, winget, scoop, chocolatey, `C:\ffmpeg`). Máy chưa có thì hiện nút **Tải FFmpeg**: app tải đúng một bản cố định (kiểm mã SHA-256) vào `%LOCALAPPDATA%\MutilDownlader\ffmpeg`.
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

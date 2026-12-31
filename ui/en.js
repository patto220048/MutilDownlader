// English texts of the interface. One per line: Vietnamese ⇒ English, {} = a value (same order on both sides).
// tests/test_lang.py fails when a text of index.html has no line here.
const EN = `
Tải xuống ⇒ Downloads
Săn viral ⇒ Viral finder
Kênh tôi ⇒ My channels
Lịch sử ⇒ History
Cập nhật ⇒ Updates
Kiểm tra bản mới ⇒ Check for updates
Tự kiểm tra bản mới khi mở app (chỉ hỏi GitHub, không gửi thông tin của bạn) ⇒ Check for a new version when the app opens (only asks GitHub, sends nothing about you)
Có bản mới: bản {} ⇒ New version available: build {}
App tự đóng rồi mở lại. Video đang tải dở sẽ tải tiếp, dữ liệu giữ nguyên. ⇒ The app closes and opens again. Unfinished downloads continue and your data stays.
App sẽ tự đóng rồi mở lại, đừng tắt máy. ⇒ The app will close and open again. Do not turn off the PC.
Cập nhật ({}) ⇒ Update ({})
Để sau ⇒ Later
Đang mở lại app… ⇒ Restarting the app…
Đang kiểm tra file… ⇒ Checking the file…
Đang giải nén… ⇒ Unpacking…
✓ Bạn đang dùng bản mới nhất ⇒ ✓ You have the latest version
Đã cập nhật lên bản {} ⇒ Updated to build {}
Chưa cập nhật được. {} ⇒ The update did not work. {}
✗ {} ⇒ ✗ {}
GitHub đang giới hạn số lần hỏi, thử lại sau một giờ. ⇒ GitHub is limiting requests, try again in an hour.
GitHub trả lời lỗi {}. ⇒ GitHub answered with error {}.
Không đọc được câu trả lời của GitHub. ⇒ GitHub's answer could not be read.
App không ghi được vào thư mục đang cài. Hãy chuyển thư mục app sang chỗ khác (ví dụ ổ D) rồi thử lại. ⇒ The app cannot write to its own folder. Move the app folder somewhere else (for example drive D) and try again.
Ổ đĩa không đủ chỗ trống để cập nhật, hãy dọn bớt rồi thử lại. ⇒ Not enough free disk space to update. Free some up and try again.
File cập nhật không đúng cấu trúc. ⇒ The update file is not laid out as expected.
App vẫn đang chạy ở cửa sổ khác hoặc đang thu thập viral. Đóng lại rồi thử lần nữa. ⇒ The app is still running in another window or collecting viral videos. Close it and try again.
Không chép được bản mới, đã giữ bản cũ: {} ⇒ The new version could not be copied, the old one was kept: {}
Thùng rác ⇒ Trash
Khôi phục tất cả ⇒ Restore all
Dọn sạch thùng rác ⇒ Empty trash
Chuyển video và file vào Thùng rác ⇒ Move the video and its file to Trash
Xoá cả file ⇒ Delete with file
Vẫn xoá? ⇒ Delete anyway?
Tự dọn Thùng rác ⇒ Empty Trash automatically
Sau 7 ngày ⇒ After 7 days
Sau 30 ngày ⇒ After 30 days
Sau 90 ngày ⇒ After 90 days
Không tự dọn ⇒ Never
Hoàn tác ⇒ Undo
Đã chuyển vào Thùng rác, file vẫn còn. ⇒ Moved to Trash, the file is still there.
Đã chuyển {} mục vào Thùng rác, file vẫn còn. ⇒ Moved {} items to Trash, files are still there.
Đã chuyển {} video và file vào Thùng rác ⇒ Moved {} videos with their files to Trash
Đã chuyển ý tưởng vào Thùng rác. ⇒ Idea moved to Trash.
{} video đang tải, chưa xoá ⇒ {} videos still downloading, not deleted
{} video đang mở ở nơi khác, chưa xoá ⇒ {} videos open elsewhere, not deleted
{} file đang dùng trong dự án CapCut “{}”. Xoá file thì CapCut sẽ báo mất media. Bấm lần nữa nếu vẫn muốn xoá. ⇒ {} files are used in the CapCut project “{}”. Deleting them will leave CapCut with missing media. Press again to delete anyway.
{} file đang dùng trong dự án CapCut “{}” và {} dự án khác. Xoá file thì CapCut sẽ báo mất media. Bấm lần nữa nếu vẫn muốn xoá. ⇒ {} files are used in the CapCut project “{}” and {} other projects. Deleting them will leave CapCut with missing media. Press again to delete anyway.
Video này đang dùng trong dự án CapCut “{}”. Xoá file thì CapCut sẽ báo mất media. Bấm lần nữa nếu vẫn muốn xoá. ⇒ This video is used in the CapCut project “{}”. Deleting the file will leave CapCut with missing media. Press again to delete anyway.
Video và file ⇒ Videos with files
Danh sách tải ⇒ Download list
{} mục ⇒ {} items
Còn {} ngày ⇒ {} days left
Khôi phục ⇒ Restore
Xoá vĩnh viễn ⇒ Delete permanently
Mục nào nằm đây quá {} ngày sẽ bị xoá vĩnh viễn, kể cả file. ⇒ Items here for more than {} days are deleted permanently, files included.
Mục trong này được giữ tới khi bạn tự dọn. ⇒ Items stay here until you empty the trash.
Đang chiếm {} ⇒ Using {}
Không tìm thấy mục nào. ⇒ Nothing found.
Thùng rác trống ⇒ Trash is empty
Video, lịch sử và ý tưởng bạn xoá sẽ nằm ở đây để lấy lại khi cần. ⇒ Videos, history and ideas you delete wait here in case you want them back.
Đã khôi phục {} mục ⇒ Restored {} items
{} mục chưa khôi phục được: file đang mở, hoặc ổ đĩa không ghi được ⇒ {} items could not be restored: the file is open, or the drive cannot be written to
Xoá vĩnh viễn {} mục, trong đó {} video có file? Không lấy lại được. ⇒ Permanently delete {} items, {} of them with video files? This cannot be undone.
Xoá vĩnh viễn {} mục? Không lấy lại được. ⇒ Permanently delete {} items? This cannot be undone.
{} mục chưa xoá được: file đang mở, hoặc ổ đĩa chưa cắm ⇒ {} items could not be deleted: the file is open, or the drive is not connected
Dọn ⇒ Clean up
Dọn dung lượng ⇒ Free up space
Chỗ trống trên ổ lưu video ⇒ Free space on the drive your videos are saved to
Còn {} ⇒ {} free
Ổ {} còn {} trống trên tổng {} ⇒ Drive {} has {} free of {}
Đang tính… ⇒ Calculating…
{} mục, xoá vĩnh viễn, không lấy lại được ⇒ {} items, deleted permanently, cannot be undone
Bản xem trước trong app ⇒ In-app preview copies
Tự tạo lại khi bạn xem, không ảnh hưởng video đã tải ⇒ Made again when you watch, your downloads are not affected
Video đã tải ⇒ Downloaded videos
{} video, không bị dọn ở đây ⇒ {} videos, not touched here
trong đó Đã dùng: {} ⇒ marked Used: {}
Xem video đã dùng ⇒ Show used videos
Muốn dọn thêm: mở video đã dùng, chọn rồi bấm “Xoá cả file”. ⇒ To free more: open the used videos, select them and press “Delete with file”.
ổ {} ⇒ drive {}
Dọn {} ⇒ Clean up {}
Không có gì để dọn ⇒ Nothing to clean up
Đang dọn… ⇒ Cleaning…
Dọn cả Thùng rác? {} mục trong đó sẽ bị xoá vĩnh viễn, không lấy lại được. ⇒ Empty the Trash too? Its {} items will be deleted permanently. This cannot be undone.
Đã dọn {} ⇒ Freed {}
{} file đang mở, chưa dọn được ⇒ {} files are open and could not be removed
Đã xoá vĩnh viễn {} mục ⇒ Permanently deleted {} items
Cài đặt ⇒ Settings
Giao diện ⇒ Interface
Ngôn ngữ · Language ⇒ Language · Ngôn ngữ
Tiếng Việt ⇒ Tiếng Việt
{} video ⇒ {} videos
{} view ⇒ {} views
{} follower ⇒ {} followers
{} lần chụp số liệu ⇒ {} measurements
Video ⇒ Videos
View ≥ ⇒ Views ≥
Dán link (hoặc cả đoạn chia sẻ) — mỗi dòng một link, hoặc kéo thả file .txt vào đây. Link kênh YouTube, playlist hoặc trang TikTok @… sẽ mở danh sách video để chọn tải nhiều video một lúc. ⇒ Paste links (or whole share texts), one per line, or drop a .txt file here. A YouTube channel, playlist or TikTok @profile opens a list so you can pick many videos at once.
Video tải về sẽ nằm trong thư mục mang tên dự án. Để trống: lưu như bình thường. ⇒ Videos go into a folder named after the project. Leave empty to save as usual.
Dự án… ⇒ Project…
Tạo thư mục cho dự án đang nhập ⇒ Create the folder for this project
Dán từ clipboard ⇒ Paste from clipboard
File không còn ở chỗ cũ ⇒ The file is no longer where it was
Lọc theo tình trạng sử dụng ⇒ Filter by use
Lọc theo dự án ⇒ Filter by project
Đổi tên dự án này ⇒ Rename this project
Tìm theo tên video… ⇒ Search by title…
Kiểu hiển thị ⇒ View
Lưới: ảnh lớn, xếp ô ⇒ Grid: large pictures
Lưới ⇒ Grid
Danh sách: mỗi video một dòng, có ảnh ⇒ List: one video per row, with picture
Danh sách ⇒ List
Gọn: chỉ có tên, xem được nhiều nhất ⇒ Compact: names only, fits the most
Gọn ⇒ Compact
Cỡ hiển thị ⇒ Size
Cỡ nhỏ ⇒ Small size
Cỡ vừa ⇒ Medium size
Cỡ lớn ⇒ Large size
Săn ngách: rubik, decor phòng trọ, #skincare hoặc @kênh ⇒ Find a niche: rubik, room decor, #skincare or @channel
Âm thanh sắp trend ⇒ Sounds about to trend
Hashtag sắp trend ⇒ Hashtags about to trend
mô tả, @kênh ⇒ caption, @channel
Tìm theo tên, link, mã… ⇒ Search by title, link, ID…
Đóng (Esc) ⇒ Close (Esc)
Video trước (←) ⇒ Previous video (←)
Video sau (→) ⇒ Next video (→)
Tên dự án… ⇒ Project name…
Tạo dự án CapCut mới có sẵn các video này, theo thứ tự bạn đã chọn ⇒ Create a new CapCut project with these videos, in the order you picked them
Đánh dấu video bạn đã làm xong, để không làm trùng ⇒ Mark videos you have finished with, so you don't use them twice
Mục cài đặt ⇒ Settings sections
Kênh làm gì, độ dài video, kiểu tiêu đề, giọng kể, hashtag luôn dùng… ⇒ What the channel does, video length, title style, tone of voice, usual hashtags…
0 = theo hồ sơ kênh ⇒ 0 = as in the channel profile
Để trống = tự tìm ⇒ Empty = find automatically
Tốt nhất ⇒ Best
Tải lại link đã tải ⇒ Download again
Dán ⇒ Paste
YouTube: chưa có JS runtime (deno, hoặc Node.js ≥ 22). Một số định dạng có thể thiếu hoặc bị lỗi 403. Cài ⇒ YouTube: no JS runtime (deno, or Node.js ≥ 22). Some formats may be missing or fail with error 403. Install
hoặc nâng Node.js rồi mở lại app. ⇒ or update Node.js, then reopen the app.
Danh sách video ⇒ Video list
Lấy ⇒ Get
video mới nhất ⇒ newest videos
Đóng ⇒ Close
Mới nhất ⇒ Newest
Nhiều view nhất ⇒ Most viewed
Mọi lúc ⇒ Any time
7 ngày qua ⇒ Last 7 days
30 ngày qua ⇒ Last 30 days
90 ngày qua ⇒ Last 90 days
1 năm qua ⇒ Last year
Chỉ Shorts (≤ 3 phút) ⇒ Shorts only (≤ 3 min)
Ẩn video đã tải ⇒ Hide downloaded videos
Chọn tất cả đang hiện ⇒ Select all shown
Bỏ chọn ⇒ Clear selection
Tải 0 video ⇒ Download 0 videos
Tải ngay ⇒ Download now
Bỏ qua ⇒ Dismiss
Tất cả ⇒ All
Đang tải ⇒ Downloading
Xong ⇒ Done
Lỗi ⇒ Failed
Mất file ⇒ File missing
Nhỏ ⇒ Small
Vừa ⇒ Medium
Lớn ⇒ Large
Tạm dừng hết ⇒ Pause all
Tiếp tục / thử lại ⇒ Resume / retry
Xoá mục đã xong ⇒ Clear finished
Mở thư mục ⇒ Open folder
Chưa có gì trong hàng đợi. Dán link ở trên để bắt đầu. ⇒ Nothing in the queue. Paste a link above to start.
Hashtag / @kênh (không cần đăng nhập) ⇒ Hashtag / @channel (no sign-in needed)
Đúng cụm từ (cần cookie TikTok) ⇒ Exact phrase (needs a TikTok cookie)
YouTube Shorts (cần API key) ⇒ YouTube Shorts (needs an API key)
Săn ngay ⇒ Find now
Thu thập ngay ⇒ Collect now
Theo dõi tự động… ⇒ Auto-tracking…
Âm thanh ⇒ Sounds
Top theo ngách ⇒ Top by niche
Ý tưởng ⇒ Ideas
Độ chính xác ⇒ Accuracy
Nền tảng ⇒ Platform
Nước ⇒ Country
Ngách ⇒ Niche
Thang điểm ⇒ Score scale
Toàn bộ ⇒ Overall
Theo ngách ⇒ By niche
Đăng trong ⇒ Posted within
24 giờ ⇒ 24 hours
3 ngày ⇒ 3 days
7 ngày ⇒ 7 days
30 ngày ⇒ 30 days
Xu hướng ⇒ Trend
Tăng tốc ⇒ Accelerating
Hạ nhiệt ⇒ Cooling down
Điểm ≥ ⇒ Score ≥
Sắp xếp ⇒ Sort by
Đang tăng tốc ⇒ Accelerating
View / giờ ⇒ Views / hour
Tương tác (ER%) ⇒ Engagement (ER%)
Lượt xem ⇒ Views
Tìm ⇒ Search
Chỉ video chưa tải ⇒ Not downloaded only
Chọn tất cả ⇒ Select all
Tải mục đã chọn ⇒ Download selected
Tải top 10 ⇒ Download top 10
Xuất CSV ⇒ Export CSV
Xem thêm ⇒ Show more
Chưa có dữ liệu. Gõ một ngách ở trên rồi bấm ⇒ No data yet. Type a niche above and press
, hoặc ⇒ , or
Nhập dữ liệu từ tiktok-video-virals ⇒ Import data from tiktok-video-virals
Các kênh của tôi ⇒ My channels
+ Thêm kênh ⇒ + Add channel
Cập nhật tất cả ⇒ Update all
Theo dõi bao nhiêu kênh cũng được (YouTube, dữ liệu công khai qua API key trong Cài đặt). Mỗi lượt thu thập tự động cập nhật mọi kênh, tốn ~2–4 đơn vị quota mỗi kênh. Bấm một kênh để xem chi tiết. ⇒ Track as many channels as you like (YouTube, public data through the API key in Settings). Every automatic collection updates all channels, using ~2–4 quota units each. Click a channel for details.
Mở bằng trình phát khác ⇒ Open in another player
Mở thư mục chứa ⇒ Show in folder
← → chuyển video · Shift + ← → tua 5 giây · Space dừng / phát · S chọn · D đã dùng · M tắt tiếng · Delete xoá ⇒ ← → change video · Shift + ← → skip 5 seconds · Space pause / play · S select · D used · M mute · Delete deletes
Đổi tên dự án “ ⇒ Rename project “
Huỷ ⇒ Cancel
Đổi tên ⇒ Rename
Chuyển vào dự án ⇒ Move to project
Đưa vào CapCut ⇒ Send to CapCut
Đã dùng ⇒ Used
Chép ra thư mục… ⇒ Copy to folder…
Tải lại ⇒ Download again
Lưu file ⇒ Saving files
Thư mục lưu ⇒ Save folder
Chọn… ⇒ Choose…
Mẫu tên file ⇒ File name pattern
Tạo thư mục con theo nền tảng ⇒ Create a subfolder per platform
Bỏ qua link đã tải trước đó ⇒ Skip links downloaded before
Douyin: ưu tiên H.264 (mở được trên mọi máy) thay vì H.265 ⇒ Douyin: prefer H.264 (plays everywhere) over H.265
Douyin: tải bản gốc người đăng tải lên khi chọn “Tốt nhất” (nét hơn hẳn, file nặng gấp 5–14 lần) ⇒ Douyin: with “Best”, get the original file as uploaded (much sharper, 5–14 times larger)
Đang tải bản gốc ({} MB)… ⇒ Downloading the original ({} MB)…
Tải ⇒ Download
Số video tải cùng lúc ⇒ Videos downloaded at the same time
Douyin: số video tối đa mỗi phút ⇒ Douyin: most videos per minute
(thấp hơn = ít bị chặn hơn, mặc định 18) ⇒ (lower = blocked less often, default 18)
Gợi ý tải khi clipboard có link ⇒ Offer to download when the clipboard has a link
Thông báo Windows khi tải xong cả hàng chờ (chỉ khi bạn đang ở cửa sổ khác) ⇒ Windows notification when the whole queue is finished (only while you are in another window)
Đăng nhập & mạng ⇒ Sign-in & network
Cookie trình duyệt ⇒ Browser cookies
(Instagram, bài riêng tư; dự phòng cho Douyin) ⇒ (Instagram, private posts; fallback for Douyin)
Không dùng ⇒ Don't use
Cookie Douyin riêng ⇒ Separate Douyin cookie
(tuỳ chọn, chuỗi "a=b; c=d") ⇒ (optional, a string like "a=b; c=d")
(chuỗi cookie khi đã đăng nhập; dùng cho “Đúng cụm từ” và xem bình luận trong tab Săn viral) ⇒ (cookie string from a signed-in session; used for “Exact phrase” and for reading comments in Viral finder)
(vd. http://127.0.0.1:8080 hoặc socks5://…) ⇒ (e.g. http://127.0.0.1:8080 or socks5://…)
Tự thu thập các ngách đang theo dõi khi app đang mở ⇒ Collect the tracked niches automatically while the app is open
Mỗi lượt chụp thêm số video toàn TikTok của ~45 âm thanh và ~30 hashtag đáng chú ý (cho mục “sắp trend”, thêm ~2 phút) ⇒ Each run also records the TikTok-wide video count of ~45 notable sounds and ~30 hashtags (for “about to trend”, adds ~2 minutes)
Mỗi (phút) ⇒ Every (minutes)
Số trang mỗi hashtag ⇒ Pages per hashtag
(~20 video/trang) ⇒ (~20 videos/page)
Khu vực ⇒ Region
Thu thập cả khi app đã tắt: tạo task Windows chạy ⇒ Collect even when the app is closed: create a Windows task that runs
Bật ⇒ Turn on
Nhập video và lịch sử số liệu từ F:\\tiktok-video-virals (file cũ chỉ được đọc, không bị sửa). ⇒ Import videos and their numbers from F:\\tiktok-video-virals (the old file is only read, never changed).
Nhập dữ liệu… ⇒ Import data…
Có thể dán token/key Telegram, YouTube, Claude vào file ⇒ You can put the Telegram, YouTube and Claude tokens/keys in the file
thay cho các ô bên dưới (để trống các ô đó). ⇒ instead of the fields below (leave those empty).
Mở file .env ⇒ Open .env file
Săn viral · Telegram ⇒ Viral finder · Telegram
(tuỳ chọn) ⇒ (optional)
Trên Telegram nhắn ⇒ In Telegram, message
→ nhận token. Mở bot vừa tạo, bấm ⇒ → get a token. Open the new bot, press
, rồi dán token vào đây và bấm “Kết nối”. ⇒ , then paste the token here and press “Connect”.
Kết nối & gửi thử ⇒ Connect & send a test
Gửi thử 1 video nóng ⇒ Send 1 hot video as a test
Gửi bản tin ngay ⇒ Send the digest now
Gửi thử bản tin kênh tôi ⇒ Send my channel digest as a test
Báo video nóng sau mỗi lượt thu thập (mỗi video chỉ báo một lần) ⇒ Alert about hot videos after each collection (each video once)
Đăng chưa quá (giờ) ⇒ Posted within (hours)
Tối đa tin/lượt ⇒ Most messages per run
Chỉ video đang tăng tốc ⇒ Accelerating videos only
Chỉ video thuộc ngách đang theo dõi ⇒ Videos from tracked niches only
So điểm trong từng ngách (ngách nhỏ như rubik cũng được báo) ⇒ Compare scores within each niche (small niches such as rubik get alerts too)
Bản tin sáng: gửi trong lượt thu thập đầu tiên sau 8:00 mỗi ngày ⇒ Morning digest: sent with the first collection after 8:00 each day
Kèm bản tin cho từng kênh ở tab Kênh tôi: video 3 ngày qua vượt / kém mức thường, 5 nguyên liệu hợp kênh mới ⇒ Add a digest for each channel in My channels: videos of the last 3 days above / below usual, and 5 new videos that suit the channel
Săn viral · YouTube Shorts ⇒ Viral finder · YouTube Shorts
(tuỳ chọn, miễn phí) ⇒ (optional, free)
Google Cloud Console → bật ⇒ Google Cloud Console → enable
. Miễn phí 10.000 đơn vị/ngày: mỗi lượt thu thập lấy bảng thịnh hành (1 đơn vị), cứ vài giờ tìm theo từ khoá (100 đơn vị/từ). ⇒ . 10,000 free units a day: each collection reads the trending chart (1 unit), and every few hours searches your keywords (100 units each).
Kiểm tra ⇒ Check
Thu thập YouTube Shorts trong mỗi lượt ⇒ Collect YouTube Shorts in every run
Tìm cả các ngách đang theo dõi ⇒ Also search the tracked niches
Tìm theo từ khoá mỗi (giờ) ⇒ Search keywords every (hours)
Từ khoá ⇒ Keywords
(mỗi dòng: ⇒ (each line:
từ khoá | ngách ⇒ keyword | niche
Theo dõi thêm nước khác ⇒ Track other countries too
(YouTube Shorts thịnh hành của nước đó, ~270 video/nước; mỗi nước ≈ 500 quota/ngày; tối đa 6 nước) ⇒ (that country's trending YouTube Shorts, ~270 videos each; ≈ 500 quota a day per country; 6 countries at most)
TikTok luôn trả video theo địa chỉ IP của máy (đang là Việt Nam), nên phần “nước khác” chỉ áp dụng cho YouTube. Mỗi nước được chấm điểm riêng và không gửi cảnh báo Telegram. ⇒ TikTok always returns videos for this PC's IP address, so “other countries” applies to YouTube only. Each country is scored separately and sends no Telegram alerts.
Săn viral · Phân tích AI ⇒ Viral finder · AI analysis
(tuỳ chọn, tính phí theo lượt) ⇒ (optional, paid per use)
Nút “Phân tích AI” trong popup video gửi cho Claude khoảng 6 khung hình, phụ đề của video (nếu có) và số liệu — không gửi gì khác của máy. Lấy key ở ⇒ The “AI analysis” button in a video's popup sends Claude about 6 frames, the subtitles (if any) and the numbers, and nothing else from this PC. Get a key at
→ API Keys. Để trống thì app dùng biến môi trường ⇒ → API Keys. If empty, the app uses the environment variable
hoặc đăng nhập ⇒ or the sign-in from
nếu có. ⇒ if there is one.
Claude Opus 5.5 (kỹ nhất, ≈ $0,05–0,15/lượt) ⇒ Claude Opus 5.5 (most thorough, ≈ $0.05–0.15 each)
Claude Haiku 5.5 (rẻ ~40 lần, nông hơn) ⇒ Claude Haiku 5.5 (~40× cheaper, less depth)
Độ kỹ ⇒ Depth
Thấp ⇒ Low
Cao ⇒ High
Số khung hình ⇒ Number of frames
Kênh của tôi ⇒ My channel
(cho nút Viết kịch bản) ⇒ (for the Write script button)
Claude viết kịch bản theo đúng hồ sơ này: độ dài, kiểu tiêu đề, giọng kể, hashtag. Dán link kênh rồi bấm “Lấy từ kênh” (đọc dữ liệu công khai qua YouTube API, ~3 đơn vị quota), sau đó sửa thêm cho đúng ý. ⇒ Claude writes scripts to match this profile: length, title style, tone, hashtags. Paste the channel link and press “Read from channel” (public data through the YouTube API, ~3 quota units), then adjust it.
Lấy từ kênh ⇒ Read from channel
Hồ sơ kênh ⇒ Channel profile
Độ dài kịch bản (giây) ⇒ Script length (seconds)
Model viết kịch bản ⇒ Model for scripts
Giống model phân tích ⇒ Same as the analysis model
Claude Opus 5.5 (hay nhất) ⇒ Claude Opus 5.5 (best)
Claude Haiku 5.5 (rẻ nhất, để viết nháp) ⇒ Claude Haiku 5.5 (cheapest, for drafts)
Công cụ ⇒ Tools
Đường dẫn ffmpeg.exe ⇒ Path to ffmpeg.exe
Cập nhật yt-dlp ⇒ Update yt-dlp
Lưu cài đặt ⇒ Save settings
Chờ ⇒ Waiting
Đang chờ ⇒ Waiting
Đã có ⇒ Already saved
Tạm dừng ⇒ Pause
Đã tạm dừng ⇒ Paused
Đã huỷ ⇒ Cancelled
Đang lấy danh sách… ⇒ Getting the list…
TikTok trả danh sách chậm: khoảng 15–40 giây cho 100 video. ⇒ TikTok is slow here: about 15–40 seconds for 100 videos.
Không lấy được danh sách ⇒ Could not get the list
Không có lượt xem / ngày đăng (lấy bằng yt-dlp). Dán YouTube API key trong Cài đặt để lọc theo view và ngày. ⇒ No view counts / dates (read with yt-dlp). Add a YouTube API key in Settings to filter by views and date.
đã tải ⇒ downloaded
Không có video nào khớp bộ lọc. ⇒ No video matches the filter.
Đang hiện {}/{} · đã chọn {} ⇒ Showing {}/{} · {} selected
Tải {} video ⇒ Download {} videos
Đã thêm {} video vào hàng đợi ⇒ Added {} videos to the queue
Các video này đã có trong hàng đợi ⇒ These videos are already in the queue
Chưa có link. ⇒ No link yet.
Đã thêm {} link vào hàng đợi ⇒ Added {} links to the queue
Mở từng kênh một: các link kênh còn lại vẫn để trong ô. ⇒ One channel at a time: the other channel links stay in the box.
Không tìm thấy link hợp lệ. ⇒ No valid link found.
Không đọc được clipboard, hãy dùng Ctrl+V. ⇒ Can't read the clipboard, please use Ctrl+V.
Clipboard có link: {} ⇒ Link in clipboard: {}
Clipboard có {} link ⇒ {} links in clipboard
Bấm để xem ngay trong app ⇒ Click to watch it here
Tiếp tục ⇒ Resume
Thử lại ⇒ Try again
Mở bằng trình phát của máy ⇒ Open in your default player
Xoá khỏi danh sách (không xoá file) ⇒ Remove from the list (keeps the file)
File không còn ở chỗ cũ: {} ⇒ The file is no longer at: {}
Hôm nay ⇒ Today
Hôm qua ⇒ Yesterday
Không có video nào khớp bộ lọc ⇒ No video matches the filter
Thử chọn “Tất cả” hoặc xoá ô tìm kiếm. ⇒ Try “All” or clear the search box.
Chưa có video nào ⇒ No videos yet
Dán link ở trên để bắt đầu. Hỗ trợ Douyin, TikTok, YouTube, Instagram, Facebook, X, Bilibili… ⇒ Paste a link above to start. Works with Douyin, TikTok, YouTube, Instagram, Facebook, X, Bilibili…
Đã thêm vào hàng đợi ⇒ Added to the queue
Video này đang có trong hàng đợi ⇒ This video is already in the queue
Đang dùng trong dự án CapCut: {}. Chuyển hoặc xoá file sẽ làm CapCut mất media. ⇒ Used in the CapCut project: {}. Moving or deleting the file will leave CapCut with missing media.
Mọi tình trạng ⇒ Used or not
Chưa dùng ⇒ Not used
Đang trong CapCut ⇒ In CapCut
{} ({}) ⇒ {} ({})
Đánh dấu ngày {} ⇒ Marked on {}
Bỏ đánh dấu Đã dùng ⇒ Remove the Used mark
Đánh dấu Đã dùng ⇒ Mark as used
Chưa đánh dấu được video này. ⇒ This video can't be marked yet.
Đã đánh dấu Đã dùng ⇒ Marked as used
Đã bỏ đánh dấu ⇒ Mark removed
Dự án: {} ⇒ Project: {}
Chọn (giữ Shift để chọn cả đoạn) ⇒ Select (hold Shift for a range)
Thư mục trên máy cũng được đổi tên theo, video vẫn ở trong đó. ⇒ The folder on this PC is renamed too; the videos stay in it.
Vẫn đổi tên ⇒ Rename anyway
{} file đang dùng trong dự án CapCut “{}”{}. Đổi tên thì CapCut sẽ báo mất media ở các dự án đó. ⇒ {} files are used in the CapCut project “{}”{}. After renaming, CapCut will report missing media there.
và {} dự án khác ⇒ and {} other projects
Đã đổi tên thành “{}” ⇒ Renamed to “{}”
Mọi dự án ⇒ All projects
Chưa có dự án ⇒ No project
File không còn ở chỗ cũ. Bấm nút Tải lại trên video. ⇒ The file is no longer there. Press Download again on the video.
Đã chọn {} video ⇒ {} videos selected
Xoá khỏi danh sách ⇒ Remove from list
Xoá khỏi lịch sử ⇒ Remove from history
Không làm được: {} ⇒ That didn't work: {}
” và {} dự án khác ⇒ ” and {} other projects
{} file đang dùng trong dự án CapCut “{}. Chuyển thư mục thì CapCut sẽ báo mất media. Bấm lần nữa nếu vẫn muốn chuyển. ⇒ {} files are used in the CapCut project “{}. After moving them CapCut will report missing media. Press again to move anyway.
Vẫn chuyển? ⇒ Move anyway?
Nhập tên dự án. Để trống và bấm lần nữa: bỏ khỏi dự án. ⇒ Type a project name. Leave empty and press again to take the videos out of their project.
Đang chuyển… ⇒ Moving…
Đã chuyển {} video {} ⇒ Moved {} videos {}
vào “{}” ⇒ to “{}”
ra khỏi dự án ⇒ out of the project
{} video mất file, chỉ ghi tên dự án ⇒ {} videos have no file, only the project name was saved
{} video đang tải, chưa chuyển ⇒ {} videos are downloading and were not moved
{} video đang mở ở nơi khác hoặc không ghi được, chưa chuyển ⇒ {} videos are open elsewhere or can't be written and were not moved
Nhập tên ở ô Dự án rồi bấm lại. ⇒ Type a name in the Project box, then press again.
Đã tạo thư mục “{}”. Video tải tiếp theo sẽ vào đây. ⇒ Created the folder “{}”. The next downloads go there.
Thư mục “{}” đã có sẵn. Video tải tiếp theo sẽ vào đây. ⇒ The folder “{}” already exists. The next downloads go there.
Đang tạo… ⇒ Creating…
Đã tạo dự án CapCut “{}” với {} clip ⇒ Created the CapCut project “{}” with {} clips
bỏ qua {} file bị mất hoặc không đọc được ⇒ skipped {} missing or unreadable files
{} video chưa chuyển được thư mục ⇒ {} videos could not be moved
về màn hình chính của CapCut để thấy dự án ⇒ go to CapCut's home screen to see the project
đang mở CapCut ⇒ opening CapCut
mở CapCut để thấy dự án ⇒ open CapCut to see the project
Đang lưu… ⇒ Saving…
Đã đánh dấu {} video là Đã dùng ⇒ Marked {} videos as used
Đã bỏ đánh dấu {} video ⇒ Removed the mark from {} videos
{} video chưa tải xong, bỏ qua ⇒ {} videos not finished yet were skipped
Chép vào thư mục nào? Nhập đường dẫn đầy đủ: ⇒ Copy to which folder? Type the full path:
Đang chép… ⇒ Copying…
Đã chép {} video ⇒ Copied {} videos
{} video mất file ⇒ {} videos have no file
{} video chép lỗi ⇒ {} videos failed to copy
Đang thêm… ⇒ Adding…
Các video này đang có trong hàng đợi ⇒ These videos are already in the queue
Đang xoá… ⇒ Removing…
Đã chọn ⇒ Selected
Chọn video này ⇒ Select this video
Đang mở… ⇒ Opening…
Bấm “Mở bằng trình phát khác” để xem. ⇒ Press “Open in another player” to watch it.
Không mở được video. ⇒ Can't open the video.
App không phát được video này. ⇒ The app can't play this video.
Bản xem trong app chỉ có 5 phút đầu. Mở bằng trình phát khác để xem hết. ⇒ The preview here covers the first 5 minutes. Open it in another player to watch it all.
Xoá khỏi lịch sử (không xoá file) ⇒ Remove from history (keeps the file)
Đang hiện 2.000 video mới nhất ⇒ Showing the newest 2,000 videos
Không tìm thấy video nào. ⇒ No videos found.
Chưa có lịch sử. ⇒ No history yet.
✓ đang lấy từ file .env ⇒ ✓ taken from the .env file
✓ đang lấy ⇒ ✓ taken from
Tối đa 6 nước. ⇒ 6 countries at most.
✓ đã tìm thấy: {} ⇒ ✓ found: {}
✗ chưa có ⇒ ✗ not found
FFmpeg đã sẵn sàng ⇒ FFmpeg is ready
{} FFmpeg… ⇒ {} FFmpeg…
Sắp xong ⇒ Almost done
Máy chưa có FFmpeg ⇒ FFmpeg is not on this PC
Cần để tải YouTube từ 1080p, xuất MP3, hiện độ phân giải và đưa vào CapCut. ⇒ Needed for YouTube at 1080p and above, MP3, resolution labels and CapCut projects.
Tải FFmpeg ({}) ⇒ Download FFmpeg ({})
Đã lưu ✓ ⇒ Saved ✓
Hãy gõ đường dẫn thư mục (chế độ trình duyệt). ⇒ Please type the folder path (browser mode).
✓ Đã kết nối Telegram (chat {}) ⇒ ✓ Telegram connected (chat {})
Chưa kết nối. ⇒ Not connected.
Dán token bot (vào ô này hoặc file .env) trước ⇒ Add the bot token first (here or in the .env file)
Đang kết nối… ⇒ Connecting…
Đã kết nối @{} với {} — kiểm tra Telegram ⇒ Connected @{} with {}. Check Telegram
bạn ⇒ you
Đã gửi — kiểm tra Telegram ⇒ Sent. Check Telegram
{} Shorts trong dữ liệu · quota hôm nay {}/{}{} ⇒ {} Shorts collected · quota today {}/{}{}
chưa có key ⇒ no key
Dán API key (vào ô này hoặc file .env) trước ⇒ Add the API key first (here or in the .env file)
Đang kiểm tra… ⇒ Checking…
✓ Key dùng được: bảng thịnh hành có {}/{} Shorts. Bấm Lưu. ⇒ ✓ The key works: {}/{} of the trending chart are Shorts. Press Save.
Đang đọc kênh… ⇒ Reading the channel…
Thay hồ sơ đang có bằng hồ sơ đọc từ kênh? ⇒ Replace the current profile with the one read from the channel?
Đã đọc kênh {}. Sửa thêm nếu cần rồi bấm Lưu cài đặt. ⇒ Read the channel {}. Adjust it if needed, then press Save settings.
{} — sửa xong lưu file, rồi bấm Lưu ở dưới (hoặc mở lại app). ⇒ {}: save the file when done, then press Save below (or reopen the app).
Đang cập nhật… ⇒ Updating…
bản {} {} ⇒ build {} {}
chạy từ code ⇒ from source
Build lúc {}, commit {}{} ⇒ Built {}, commit {}{}
+ thay đổi chưa commit ⇒ + uncommitted changes
vừa đăng ⇒ just posted
{} giờ trước ⇒ {} h ago
{} ngày trước ⇒ {} days ago
{} tháng trước ⇒ {} months ago
{} năm trước ⇒ {} years ago
🇻🇳 Việt Nam ⇒ 🇻🇳 Vietnam
🇺🇸 Mỹ ⇒ 🇺🇸 USA
🇬🇧 Anh ⇒ 🇬🇧 UK
🇯🇵 Nhật ⇒ 🇯🇵 Japan
🇰🇷 Hàn ⇒ 🇰🇷 Korea
🇹🇭 Thái Lan ⇒ 🇹🇭 Thailand
🇮🇳 Ấn Độ ⇒ 🇮🇳 India
🇹🇼 Đài Loan ⇒ 🇹🇼 Taiwan
🇩🇪 Đức ⇒ 🇩🇪 Germany
🇫🇷 Pháp ⇒ 🇫🇷 France
{} (trong nước) ⇒ {} (home)
Tất cả ngách ⇒ All niches
Tất cả nước ⇒ All countries
{} video · {} lần chụp số liệu ⇒ {} videos · {} measurements
đang thu thập {} {} {}/{} ⇒ collecting {} {} {}/{}
(chụp lại) ⇒ (measuring again)
lượt trước {} ({} video{}) ⇒ last run {} ({} videos{})
, {} lỗi ⇒ , {} errors
lượt sau {} ⇒ next run {}
tự thu thập: tắt ⇒ auto-collect: off
lỗi: {} ⇒ error: {}
Dừng lượt: {} ⇒ Run stopped: {}
YouTube: gần hết quota hôm nay — dừng tìm kiếm, mai tiếp tục ⇒ YouTube: today's quota is almost used up, searching continues tomorrow
#{} LỖI {} ⇒ #{} ERROR {}
YouTube LỖI {} ⇒ YouTube ERROR {}
YouTube '{}' LỖI {} ⇒ YouTube '{}' ERROR {}
Task TikTokViralCollector của dự án cũ vẫn đang bật: hai bên sẽ cùng gọi TikTok. ⇒ The old project's TikTokViralCollector task is still on: both will call TikTok.
Lưu vào sổ ý tưởng ⇒ Save to ideas
Lượt thích ⇒ Likes
Bình luận ⇒ Comments
Chia sẻ ⇒ Shares
Lưu ⇒ Save
{}/giờ ⇒ {}/h
Mở TikTok ⇒ Open TikTok
Mở YouTube ⇒ Open YouTube
Đã tải ⇒ Downloaded
(không có mô tả) ⇒ (no caption)
(Không có mô tả) ⇒ (no caption)
Hiện {} / {} video ⇒ Showing {} / {} videos
Tải {} video đã chọn ⇒ Download {} selected videos
Các link này đã có trong hàng đợi ⇒ These links are already in the queue
Đã lưu vào sổ ý tưởng ⇒ Saved to ideas
Đã bỏ lưu ⇒ Removed from ideas
Đã lưu {} ⇒ Saved {}
Bắt đầu thu thập… ⇒ Starting a collection…
Đang có lượt thu thập chạy ⇒ A collection is already running
Nhập một ngách, #hashtag hoặc @kênh. ⇒ Type a niche, #hashtag or @channel.
Đang săn… ⇒ Searching…
Đang lấy video của “{}” và các hashtag liên quan… ⇒ Getting videos for “{}” and related hashtags…
quota hôm nay {}/10K ⇒ quota today {}/10K
Ngách “{}”: {} video{} ⇒ Niche “{}”: {} videos{}
YouTube Shorts “{}”: {} video ⇒ YouTube Shorts “{}”: {} videos
từ {} ⇒ from {}
★ Đang theo dõi ⇒ ★ Tracking
☆ Theo dõi tự động ⇒ ☆ Track automatically
Hashtag liên quan (bấm để săn thêm vào ngách này): ⇒ Related hashtags (click to add their videos to this niche):
Đã theo dõi {} hashtag, thu thập mỗi lượt ⇒ Tracking {} hashtags in every run
Đang săn thêm #{}… ⇒ Getting #{} too…
#{}: {} video thêm vào ngách “{}” ⇒ #{}: {} videos added to the niche “{}”
Mới có {} lần chụp số liệu: cần ít nhất 2 lần để vẽ biểu đồ (thu thập lại sau ~2 giờ). ⇒ Only {} measurement so far: a chart needs at least 2 (collected again in ~2 hours).
Đang phân tích… ⇒ Analysing…
Phân tích AI ⇒ AI analysis
Gửi ~6 khung hình + phụ đề + số liệu cho {}. Mỗi lần có tính phí (đổi model trong Cài đặt). ⇒ Sends ~6 frames, the subtitles and the numbers to {}. Each use costs money (change the model in Settings).
{} · {} khung hình · {} · {} token vào / {} ra · ≈ \${} · {} ⇒ {} · {} frames · {} · {} tokens in / {} out · ≈ \${} · {}
Phân tích lại ⇒ Analyse again
có phụ đề ⇒ with subtitles
không có phụ đề ⇒ no subtitles
Lưu ý tưởng: ⇒ Save an idea:
Đang viết… ⇒ Writing…
{} · có tính phí · {} ⇒ {} · costs money · {}
Viết bản khác ⇒ Write another version
Viết kịch bản cho kênh tôi ⇒ Write a script for my channel
đã có {} bản trong sổ Ý tưởng ⇒ {} already in Ideas
lưu vào sổ Ý tưởng ⇒ saved to Ideas
Điền ⇒ Fill in
Cài đặt → Kênh của tôi ⇒ Settings → My channel
trước (dán link kênh, bấm “Lấy từ kênh”). ⇒ first (paste the channel link, press “Read from channel”).
Không bắt đầu được ⇒ Couldn't start
Phân tích lại sẽ gọi Claude thêm một lần (có tính phí). Tiếp tục? ⇒ Analysing again calls Claude once more (costs money). Continue?
Không mở được video ⇒ Can't open the video
Hạng #{}/{} trong ngách {} ⇒ Rank #{}/{} in the niche {}
Tên ý tưởng ⇒ Idea name
Ghi chú: hook, cách quay, điểm muốn học… ⇒ Notes: hook, how it's filmed, what to learn from it…
▶ Xem video ngay đây ⇒ ▶ Watch it here
Xem video ngay đây ⇒ Watch it here
Tải video ⇒ Download video
Mở {} ⇒ Open {}
{}@{} · {} {} · đăng {}{} ⇒ {}@{} · {} {} · posted {}{}
Điểm trong ngách ⇒ Score in niche
View/giờ {} ⇒ Views/h {}
Xu hướng{} ⇒ Trend{}
Thích ⇒ Likes
Tương tác ⇒ Engagement
Lần chụp số liệu ⇒ Measurements
Nguồn: {} ⇒ Source: {}
Ý tưởng từ video này ⇒ Ideas from this video
Đang làm ⇒ In progress
Đã đăng ⇒ Published
Lưu ý tưởng ⇒ Save idea
(vì sao viral + 3 ý tưởng) ⇒ (why it went viral + 3 ideas)
Đang xem… ⇒ Looking…
Kịch bản cho kênh tôi ⇒ Script for my channel
(góc kể, 5 tiêu đề, kịch bản theo giây, mô tả) ⇒ (angle, 5 titles, script by the second, description)
Bình luận {} ⇒ Comments {}
Tải bình luận ⇒ Load comments
Nổi bật ⇒ Top
Nhiều like ⇒ Most liked
người đăng ký ⇒ subscribers
(đo thật) ⇒ (measured)
(trung bình) ⇒ (average)
Ổn định ⇒ Steady
Chưa đủ dữ liệu ⇒ Not enough data
Chưa có ý tưởng nào. ⇒ No ideas yet.
{} trả lời ⇒ {} replies
đã ghim ⇒ pinned
chủ kênh thích ⇒ liked by the creator
Đang tải… ⇒ Loading…
Xem bình luận trên TikTok ⇒ See the comments on TikTok
Từ phân tích AI ⇒ From the AI analysis
Đang tải bản xem trước… ⇒ Loading the preview…
Nhập tên ý tưởng ⇒ Type a name for the idea
Đã lưu ý tưởng ⇒ Idea saved
mới 7 ngày ⇒ new in 7 days
{} hashtag · {} video ⇒ {} hashtags · {} videos
tạm dừng ⇒ paused
+ Ngách mới ⇒ + New niche
chưa có hashtag ⇒ no hashtags
Ngách mới ⇒ New niche
{} · trong nước ⇒ {} · home
Nước khác ⇒ Other countries
Chọn một ngách bên trái, hoặc bấm “+ Ngách mới”. ⇒ Pick a niche on the left, or press “+ New niche”.
Bật / tạm dừng hashtag này ⇒ Turn this hashtag on / off
Bỏ theo dõi hashtag này ⇒ Stop tracking this hashtag
Chuyển sang… ⇒ Move to…
({} mới) ⇒ ({} new)
chờ lượt thu thập tới ⇒ waiting for the next run
vd. Mẹo vặt, Rubik Mỹ ⇒ e.g. Life hacks, Rubik USA
Thêm hashtag, nhiều cái cách nhau bằng dấu phẩy: skincare, duongda, #lamdep ⇒ Add hashtags, separated by commas: skincare, makeup, #beauty
hashtag gốc ⇒ base hashtag
Tên ngách ⇒ Niche name
Thêm ⇒ Add
Gợi ý hashtag ⇒ Suggested hashtags
Đang tìm… ⇒ Searching…
Tìm thêm từ 30 video mới trên TikTok của một hashtag (2 lượt gọi TikTok). ⇒ Find more in 30 recent TikTok videos of a hashtag (2 calls to TikTok).
Tìm trên TikTok ⇒ Search TikTok
Đang theo dõi ⇒ Tracking
Xoá ngách ⇒ Delete niche
Ngách này có hashtag của nhiều nước. Chọn lại ô Nước để đưa cả ngách về một nước. ⇒ This niche mixes hashtags from several countries. Pick a Country to move the whole niche to one.
Ngách nước ngoài: dùng hashtag viết bằng tiếng nước đó. Video được chấm điểm riêng, xem bằng ô Nước, không gửi Telegram. ⇒ Foreign niche: use hashtags in that country's language. Its videos are scored separately, shown through the Country filter, and send no Telegram alerts.
Video đã lấy ⇒ Videos collected
Trên TikTok ⇒ On TikTok
“Trên TikTok” = tổng số video dùng hashtag. Hashtag càng lớn càng nhiều video, nhưng dễ lẫn nội dung không liên quan. ⇒ “On TikTok” = all videos using the hashtag. Bigger hashtags bring more videos, but more unrelated ones too.
Cập nhật số trên TikTok ⇒ Update TikTok counts
Chưa có hashtag. Thêm ở ô dưới hoặc bấm một gợi ý. ⇒ No hashtags yet. Add one below or click a suggestion.
Bấm để thêm vào ngách ⇒ Click to add to the niche
đoán từ tên ⇒ guessed from the name
Đặt tên ngách để có gợi ý. ⇒ Name the niche to get suggestions.
Chưa có gợi ý. Thử “Tìm trên TikTok” bên dưới. ⇒ No suggestions yet. Try “Search TikTok” below.
Hashtag hay đi kèm trên các video của ngách này mà bạn chưa theo dõi (số video · view trung vị). Bấm để thêm. ⇒ Hashtags often used on this niche's videos that you don't track yet (videos · median views). Click to add.
Đoán từ tên ngách (chưa kiểm tra). Bấm để thêm, hoặc tìm trên TikTok cho chắc. ⇒ Guessed from the niche name (not checked). Click to add, or search TikTok to be sure.
Theo dõi tự động ⇒ Auto-tracking
Mỗi lượt thu thập lấy {} trang (~{} video) của từng hashtag đang bật. Tự thu thập: ⇒ Each run gets {} pages (~{} videos) of every active hashtag. Auto-collect:
(Cài đặt → Săn viral). ⇒ (Settings → Viral finder).
bật, mỗi {} phút ⇒ on, every {} minutes
tắt ⇒ off
Hashtag hay đi kèm #{} trên TikTok (số video trong 30 · view trung vị): ⇒ Hashtags often used with #{} on TikTok (videos out of 30 · median views):
Đã thêm hết gợi ý của #{}. ⇒ All suggestions for #{} added.
Đặt tên ngách trước. ⇒ Name the niche first.
Đã thêm {} vào “{}” ⇒ Added {} to “{}”
Bỏ theo dõi #{}? Video đã lấy vẫn giữ lại. ⇒ Stop tracking #{}? Videos already collected are kept.
Xoá ngách “{}” ({} hashtag)? Video đã lấy vẫn giữ lại. ⇒ Delete the niche “{}” ({} hashtags)? Videos already collected are kept.
Đang hỏi TikTok… ⇒ Asking TikTok…
Đang lấy 30 video của #{}… ⇒ Getting 30 videos of #{}…
Không thấy hashtag nào hay đi kèm #{}. ⇒ No hashtags are often used with #{}.
Đã gộp vào ngách có sẵn ⇒ Merged into the existing niche
Đã đổi tên ngách ⇒ Niche renamed
“{}” giờ tính là {} ⇒ “{}” now counts as {}
“{}” giờ tính là trong nước ⇒ “{}” now counts as home
Đã bật lại ngách ⇒ Niche turned on
Đã tạm dừng ngách ⇒ Niche paused
Đã chuyển #{} sang “{}” ⇒ Moved #{} to “{}”
Lỗi: {} ⇒ Error: {}
Đã nhập {} video mới, {} lần chụp số liệu, {} hashtag theo dõi. ⇒ Imported {} new videos, {} measurements and {} tracked hashtags.
Đang nhập {} ⇒ Importing {}
Tắt ⇒ Turn off
Thu thập cả khi app đã tắt (task Windows “MutilDownlader Viral”): ⇒ Collect even when the app is closed (Windows task “MutilDownlader Viral”):
đang bật ⇒ on
Thu thập khi app đã tắt: chỉ có ở bản exe. ⇒ Collecting while the app is closed needs the exe version.
Task cũ TikTokViralCollector vẫn đang bật. ⇒ The old TikTokViralCollector task is still on.
Đã tạo task Windows ⇒ Windows task created
Đã xoá task Windows ⇒ Windows task removed
Bùng nổ ⇒ Exploding
Mới xuất hiện ⇒ New
Đang lên ⇒ Rising
so với mức thường của kênh ({}) ⇒ compared with the channel's usual ({})
Cần YouTube API key (Cài đặt → YouTube) để thêm và cập nhật kênh. ⇒ A YouTube API key (Settings → YouTube) is needed to add and update channels.
Chưa có kênh nào. Dán link kênh ở trên rồi bấm “+ Thêm kênh”. ⇒ No channels yet. Paste a channel link above and press “+ Add channel”.
Kênh ⇒ Channel
Người đăng ký ⇒ Subscribers
Video 7 ngày ⇒ Videos, 7 days
View 7 ngày ⇒ Views, 7 days
Video 30 ngày ⇒ Videos, 30 days
View thường gặp* ⇒ Usual views*
Video tốt nhất 7 ngày ⇒ Best video, 7 days
* view trung vị của video đăng trong 30 ngày, đã ra ít nhất 3 ngày. ⇒ * median views of videos posted in the last 30 days and at least 3 days old.
Bỏ theo dõi ⇒ Stop tracking
Hồ sơ dùng cho Viết kịch bản ⇒ Profile used by Write script
Bỏ theo dõi kênh “{}”? Số liệu đã lưu của kênh này sẽ bị xoá khỏi app (kênh trên YouTube không bị ảnh hưởng). ⇒ Stop tracking the channel “{}”? Its saved numbers will be deleted from the app (the channel on YouTube is not affected).
Dán link kênh trước ⇒ Paste a channel link first
Đã thêm kênh {} ⇒ Added the channel {}
Bấm để chỉ xem video của từ khoá này ⇒ Click to see only this keyword's videos
Bỏ từ khoá ⇒ Remove keyword
Tìm Shorts mới trên YouTube theo từng từ khoá ⇒ Search YouTube for new Shorts by keyword
thêm từ khoá… ⇒ add a keyword…
Gợi ý cho kênh ⇒ Suggestions for the channel
Hiện cả video đã dùng ⇒ Show used videos too
Tìm thêm ngay ⇒ Find more now
Từ khoá: ⇒ Keywords:
Lấy từ tiêu đề các video của kênh (sửa thoải mái). App tìm trong video TikTok/YouTube đã thu thập 7 ngày qua, và mỗi 12 giờ tự tìm thêm Shorts trên YouTube theo từng từ khoá (100 đơn vị quota mỗi từ). ⇒ Taken from the channel's video titles (edit freely). The app looks through TikTok/YouTube videos collected in the last 7 days, and every 12 hours searches YouTube for more Shorts (100 quota units per keyword).
Độ hợp kênh ⇒ Channel match
= 50% khớp chủ đề + 40% Viral Score + 10% độ dài gần {}. {} Nên dùng làm ý tưởng / nguyên liệu và làm lại theo cách của bạn: đăng lại nguyên video dễ bị tính là nội dung tái sử dụng. ⇒ = 50% topic match + 40% Viral Score + 10% length close to {}. {} Use them as ideas or material and make your own version: re-uploading a video as it is may count as reused content.
{}{} video khớp{} ⇒ {}{} matching videos{}
chưa có ⇒ none yet
{} giây ⇒ {} seconds
video của kênh ⇒ the channel's videos
Lần tìm gần nhất {}. ⇒ Last search {}.
Chỉ “{}” (bấm lại để bỏ lọc) · ⇒ Only “{}” (click again to clear) ·
, hiện {} hợp nhất ⇒ , showing the best {}
Chi tiết, phân tích, viết kịch bản ⇒ Details, analysis, script
view · {}/giờ · Viral ⇒ views · {}/h · Viral
khớp: {} ⇒ matches: {}
Mở ⇒ Open
Bỏ đánh dấu ⇒ Remove mark
Chưa có video nào khớp. Thêm từ khoá hoặc bấm “Tìm thêm ngay”. ⇒ No matching videos yet. Add a keyword or press “Find more now”.
Thêm từ khoá trước ⇒ Add a keyword first
Tìm Shorts mới trên YouTube cho {} từ khoá? Tốn khoảng {} đơn vị quota (miễn phí, giới hạn 10.000/ngày). ⇒ Search YouTube for new Shorts with {} keywords? Uses about {} quota units (free, limit 10,000 a day).
Tìm được {} Shorts ⇒ Found {} Shorts
Đã đánh dấu đã dùng: ẩn khỏi gợi ý ⇒ Marked as used: hidden from suggestions
Cập nhật ngay ⇒ Update now
video 7 ngày qua ⇒ videos in the last 7 days
view của các video đó ⇒ views of those videos
view thường gặp sau 24 giờ{} ⇒ usual views after 24 hours{}
sau 48 giờ{} ⇒ after 48 hours{}
tổng view thường gặp (video ≥ 3 ngày) ⇒ usual total views (videos ≥ 3 days old)
App chụp số liệu các video đăng trong 14 ngày ở mỗi lượt thu thập tự động, nên cột 24 giờ / 48 giờ sẽ đầy dần với các video đăng từ hôm nay. “So với thường”: video mới so với mức 24/48 giờ thường gặp; video cũ so với ~10 video đăng gần nó (để không bị lệch vì kênh lớn dần). ⇒ Each automatic run measures videos posted in the last 14 days, so the 24 h / 48 h columns fill in for videos posted from today on. “Vs usual”: new videos against the usual 24/48 h level; older ones against ~10 videos posted around the same time (so channel growth doesn't skew it).
Video gần đây ⇒ Recent videos
Tiêu đề ⇒ Title
Đăng ⇒ Posted
Sau 24 giờ ⇒ After 24 h
Sau 48 giờ ⇒ After 48 h
So với thường ⇒ Vs usual
Cụm từ trong tiêu đề ⇒ Phrases in titles
{} video ≥ 3 ngày tuổi, mỗi video so với ~10 video đăng gần nó ⇒ {} videos ≥ 3 days old, each compared with ~10 posted around the same time
Mỗi cụm chỉ có 3–12 video nên đây là gợi ý, chưa phải kết luận. Nút Viết kịch bản tự dùng các cụm hiệu quả này khi đặt tiêu đề. ⇒ Each phrase has only 3–12 videos, so treat this as a hint, not a conclusion. Write script uses the phrases that work when it makes titles.
Giờ đăng (giờ Việt Nam) ⇒ Posting time (Vietnam time)
Khung giờ ⇒ Time slot
Số video ⇒ Videos
View trung vị ⇒ Median views
So với video đăng gần đó ⇒ Vs videos posted nearby
Cập nhật {} ⇒ Updated {}
{} video, view trung vị {} ⇒ {} videos, median views {}
Chưa đủ dữ liệu. ⇒ Not enough data.
Thường kém hơn: ⇒ Usually weaker:
Giờ đăng hiện chưa tạo khác biệt rõ: nội dung và tiêu đề quan trọng hơn. ⇒ Posting time makes no clear difference so far: content and titles matter more.
mạnh ⇒ strong
khá ⇒ fair
yếu ⇒ weak
gần như không ⇒ almost none
Viral Score có đoán đúng không? ⇒ Does the Viral Score predict well?
Tính lại điểm của từng video ⇒ Recalculates each video's score
chỉ bằng số liệu có tới lúc đó ⇒ using only the numbers known at that moment
(video ≤ 7 ngày tuổi), rồi so với số view nó thật sự tăng thêm sau đó: ⇒ (videos ≤ 7 days old), then compares it with the views it really gained afterwards:
TikTok 48 giờ ⇒ TikTok 48 hours
(mốc mỗi 12 giờ), ⇒ (one point every 12 hours),
YouTube 24 giờ ⇒ YouTube 24 hours
(mốc mỗi 6 giờ, vì YouTube được thu thập dày hơn và Shorts lên nhanh). Không gọi mạng, không tốn tiền; mất khoảng 30–60 giây. ⇒ (one every 6 hours, because YouTube is collected more often and Shorts rise fast). No network, no cost; takes about 30–60 seconds.
Lần chấm gần nhất: {} ⇒ Last check: {}
Đang chấm… ⇒ Checking…
Chấm lại ⇒ Check again
Chấm ngay ⇒ Check now
(Telegram đang dùng) ⇒ (used by Telegram)
({} video) ⇒ ({} videos)
{} video có kết quả · {} ngày dữ liệu · "bùng" = top 20% tăng view (≥ {} view / {} giờ) ⇒ {} videos with a result · {} days of data · "hit" = top 20% by views gained (≥ {} views / {} h)
Điểm càng cao thì {} giờ sau càng tăng nhiều view: tương quan ⇒ The higher the score, the more views gained {} hours later: correlation
({}). Trong 100 video bất kỳ có {} video "bùng". ⇒ ({}). Out of any 100 videos, {} are a "hit".
Theo nhóm điểm ⇒ By score group
Điểm lúc đó ⇒ Score then
View tăng {} giờ (trung vị) ⇒ Views gained in {} h (median)
Tỉ lệ "bùng" ⇒ Hit rate
Chọn ngưỡng cảnh báo ⇒ Choosing the alert threshold
Ngưỡng điểm ⇒ Score threshold
Video / ngày ⇒ Videos / day
Trúng (bùng thật) ⇒ Correct (real hits)
Bắt được (trên tổng số bùng) ⇒ Caught (of all hits)
So với chọn ngẫu nhiên ⇒ Vs random picks
Chỉ số nào đoán đúng nhất ⇒ Which number predicts best
Chỉ số ⇒ Number
Với số view tăng thêm ⇒ Against views gained
Với mức tăng theo tỉ lệ ⇒ Against relative growth
(video nhỏ bật lên) ⇒ (small videos taking off)
Lưu ý: app chụp lại chủ yếu video điểm cao, nên video điểm thấp có ít kết quả hơn. Số liệu sẽ chắc hơn khi dữ liệu dài thêm. ⇒ Note: the app mostly re-measures high-scoring videos, so low scores have fewer results. The figures get firmer as data builds up.
Mới có {} ngày dữ liệu: đây là kết quả ⇒ Only {} days of data: this is a
sơ bộ ⇒ preliminary
. Nhóm điểm cao còn rất ít video, và cột "Video / ngày" đang bị đội lên vì lần chấm đầu gom cả video có sẵn. Chấm lại sau vài ngày để có số chắc hơn. ⇒ result. High score groups have very few videos, and "Videos / day" is inflated because the first check includes everything already there. Check again in a few days for firmer numbers.
Riêng chỉ số ⇒ On its own,
đoán đúng hơn cả Viral Score ({}). ⇒ predicts better than the Viral Score ({}).
Chưa đủ dữ liệu: cần video được chụp lại sau lần đầu (TikTok 36–72 giờ, YouTube 18–36 giờ). ⇒ Not enough data: videos must be measured again after the first time (TikTok 36–72 hours, YouTube 18–36 hours).
Video mới mỗi ngày (7 ngày, cũ → mới): {} ⇒ New videos per day (7 days, old → new): {}
{} sắp trend ⇒ {} about to trend
Trong ngách ⇒ In niche
Xếp theo tốc độ được dùng: số video mới mỗi ngày trong dữ liệu đã thu thập (7 ngày), và khi có thì theo số video toàn TikTok tăng/ngày (cần 2 lượt thu thập cách nhau ≥1,5 giờ). Bấm một dòng để xem video tiêu biểu. ⇒ Ranked by how fast they spread: new videos per day in the collected data (7 days) and, when known, TikTok-wide videos added per day (needs 2 runs ≥1.5 hours apart). Click a row for example videos.
Đang tính… ⇒ Calculating…
Chưa đủ dữ liệu trong 7 ngày gần đây. ⇒ Not enough data in the last 7 days.
Trạng thái ⇒ Status
Toàn TikTok ⇒ All of TikTok
+video/ngày ⇒ +videos/day
%/ngày ⇒ %/day
Video · kênh ⇒ Videos · channels
View/giờ ⇒ Views/h
Hiện {}/{}. ⇒ Showing {}/{}.
Video tiêu biểu dùng {} ⇒ Example videos using {}
Mở trên TikTok ⇒ Open on TikTok
Mỗi video chỉ so với video cùng ngách (điểm trong ngách), nên ngách nhỏ không bị ngách lớn lấn át. Ngách cần ≥ 10 video. ⇒ Each video is compared only within its niche, so small niches aren't drowned out by big ones. A niche needs ≥ 10 videos.
@{} · {} view · {}/giờ ⇒ @{} · {} views · {}/h
Chưa có ngách nào đủ 10 video. ⇒ No niche has 10 videos yet.
Tìm trong sổ ý tưởng ⇒ Search ideas
Ý tưởng mới ⇒ New idea
Xuất Markdown ⇒ Export Markdown
Sửa ⇒ Edit
Lùi trạng thái ⇒ Move back
Chuyển tiếp ⇒ Move forward
Trống ⇒ Empty
Tên ⇒ Name
Ghi chú ⇒ Notes
Sửa ý tưởng ⇒ Edit idea
Xoá ⇒ Delete
{} ({}) ⇒ {} ({})
Khác ⇒ Other
Không tìm thấy thư mục dự án của CapCut trên máy này. Hãy mở CapCut một lần rồi thử lại. ⇒ CapCut's project folder was not found on this PC. Open CapCut once, then try again.
Cần ffmpeg để đọc độ dài video. ⇒ FFmpeg is needed to read the videos' length.
Không có video nào còn file để đưa vào CapCut. ⇒ None of these videos still has its file.
Không ghi được vào thư mục CapCut: {} ⇒ Can't write to the CapCut folder: {}
Tải thất bại: {} ⇒ Download failed: {}
Không có đường dẫn tải. ⇒ No download address.
Bị ngắt giữa chừng ({}/{} byte) ⇒ Interrupted ({}/{} bytes)
Bài đã bị xoá, để riêng tư hoặc link sai. ⇒ The post was deleted, is private, or the link is wrong.
Nền tảng đang chặn tạm thời, app sẽ tự nghỉ rồi thử lại. ⇒ The platform is blocking us for now. The app will pause and retry.
Lỗi mạng, kiểm tra kết nối hoặc proxy. ⇒ Network error. Check the connection or the proxy.
Cần đăng nhập: chọn 'Cookie trình duyệt' trong Cài đặt. ⇒ Sign-in needed: choose 'Browser cookies' in Settings.
Đang kiểm tra file ⇒ Checking
Đang giải nén ⇒ Unpacking
Ổ đĩa chứa dữ liệu app còn dưới 500 MB, hãy dọn bớt rồi thử lại. ⇒ The drive with the app's data has less than 500 MB free. Make some room, then try again.
File tải về không đúng bản gốc nên đã bị xoá. Hãy thử lại. ⇒ The downloaded file is not the original, so it was deleted. Please try again.
FFmpeg tải về không chạy được trên máy này (có thể bị phần mềm diệt virus chặn). ⇒ The downloaded FFmpeg doesn't run on this PC (an antivirus may be blocking it).
Tải thất bại: {} Lỗi mạng, kiểm tra kết nối hoặc proxy. ⇒ Download failed: {} Check the connection or the proxy.
Đang bắt đầu… ⇒ Starting…
Đã tải trước đó, bỏ qua ⇒ Downloaded before, skipped
Đã tải trước đó, bỏ qua (chưa chuyển vào dự án) ⇒ Downloaded before, skipped (not moved to the project)
(chưa chuyển vào dự án) ⇒ (not moved to the project)
Chuyển sang yt-dlp với cookie trình duyệt… ⇒ Switching to yt-dlp with browser cookies…
Hãy nhập tên thư mục. ⇒ Type a folder name.
Hãy nhập đường dẫn đầy đủ, ví dụ D:\\Video. ⇒ Type the full path, for example D:\\Video.
Không tạo được thư mục: {} ⇒ Can't create the folder: {}
Không tìm thấy dự án này. ⇒ Project not found.
Hãy nhập tên mới. ⇒ Type a new name.
Tên này trùng với thư mục của một nền tảng (TikTok, Douyin…). Hãy dùng tên khác. ⇒ This is the name of a platform folder (TikTok, Douyin…). Use another one.
Đã có dự án hoặc thư mục tên “{}”. Muốn gộp, hãy chọn các video rồi bấm “Chuyển vào dự án”. ⇒ A project or folder named “{}” already exists. To merge, select the videos and press “Move to project”.
Dự án này đang có video tải dở. Đợi tải xong hoặc tạm dừng rồi đổi tên. ⇒ This project has unfinished downloads. Wait or pause them, then rename.
Không đổi tên được: có file trong thư mục đang mở ở nơi khác (trình phát, CapCut, File Explorer). Đóng lại rồi thử lần nữa. ⇒ Can't rename: a file in the folder is open elsewhere (player, CapCut, File Explorer). Close it and try again.
Không ghi được dữ liệu, đã giữ tên cũ: {} ⇒ Can't save the data, the old name was kept: {}
Đang nghỉ {}:{} để tránh bị chặn ⇒ Resting {}:{} to avoid being blocked
Chờ lượt ({}s) ⇒ Waiting its turn ({}s)
(không tiêu đề) ⇒ (untitled)
Đây không phải link kênh / playlist / trang cá nhân. ⇒ This is not a channel, playlist or profile link.
Không tìm thấy kênh này trên YouTube. ⇒ Channel not found on YouTube.
TikTok từ chối ({}, {} byte). Thử lại sau ít phút. ⇒ TikTok refused ({}, {} bytes). Try again in a few minutes.
Kênh @{} ⇒ Channel @{}
Kênh: {} ⇒ Channel: {}
Tìm chính xác cụm từ cần cookie TikTok đã đăng nhập (dán trong Cài đặt). ⇒ Exact phrase search needs a signed-in TikTok cookie (add it in Settings).
Cookie TikTok chưa đăng nhập hoặc đã hết hạn (lỗi 2483). ⇒ The TikTok cookie is not signed in or has expired (error 2483).
Từ khoá: {} ⇒ Keyword: {}
Nhập từ khoá ngách, #hashtag hoặc @kênh. ⇒ Type a niche keyword, #hashtag or @channel.
TikTok trả về dữ liệu lạ ({}). ⇒ TikTok sent unexpected data ({}).
Không tìm thấy hashtag phù hợp cho '{}'. Thử từ ngắn hơn, vd. 'skincare', 'decorphongtro'. ⇒ No hashtag found for '{}'. Try a shorter word, e.g. 'skincare', 'roomdecor'.
Không tìm thấy hashtag cho '{}'. Thử từ ngắn hơn, vd. 'rubik', 'skincare'. ⇒ No hashtag found for '{}'. Try a shorter word, e.g. 'rubik', 'skincare'.
Không tìm thấy kênh @{}. ⇒ Channel @{} not found.
Đang lấy thông tin ({})… ⇒ Getting details ({})…
Bản exe: tải bản app mới để cập nhật yt-dlp. ⇒ In the exe version, get a newer app to update yt-dlp.
Đang xử lý / ghép file… ⇒ Processing / merging…
Douyin trả về rỗng / yêu cầu xác minh. ⇒ Douyin sent nothing or asks for verification.
Không kết nối được tới Douyin. ⇒ Can't connect to Douyin.
Video {} không tồn tại hoặc đã bị ẩn. ⇒ Video {} doesn't exist or is hidden.
Đang lấy thông tin video… ⇒ Getting the video's details…
Đang tải âm thanh… ⇒ Downloading the sound…
Đang tải {}… ⇒ Downloading {}…
Douyin từ chối, nghỉ {}s rồi thử lại ({}/{}) ⇒ Douyin refused, retrying in {}s ({}/{})
Đang tải ảnh {}/{} ⇒ Downloading picture {}/{}
{}p (Mặc định) ⇒ {}p (default)
HD (Mặc định) ⇒ HD (default)
Không tìm thấy mã video Douyin trong: {} ⇒ No Douyin video ID in: {}
Link trống. ⇒ Empty link.
Claude Opus 5.5 (kỹ nhất) ⇒ Claude Opus 5.5 (most thorough)
Claude Haiku 5.5 (rẻ ~40 lần) ⇒ Claude Haiku 5.5 (~40× cheaper)
Đang lấy phụ đề… ⇒ Getting the subtitles…
Đang gửi cho Claude ({})… ⇒ Sending to Claude ({})…
Xong · {} token vào / {} token ra · ≈ \${} ⇒ Done · {} tokens in / {} tokens out · ≈ \${}
Không có video này trong dữ liệu. ⇒ This video is not in the collected data.
Đang lấy video… ⇒ Getting the video…
Claude từ chối xử lý video này. ⇒ Claude declined to process this video.
Chưa có key Claude API: dán key trong Cài đặt → Săn viral (hoặc đăng nhập bằng {}). ⇒ No Claude API key: add one in Settings → Viral finder (or sign in with {}).
Đang cắt khung hình… ⇒ Cutting frames…
Key Claude API không hợp lệ hoặc đã hết hạn (Cài đặt → Săn viral). ⇒ The Claude API key is invalid or expired (Settings → Viral finder).
Tài khoản Claude không được dùng model này: {} ⇒ This Claude account can't use the model: {}
Claude đang giới hạn số lượt gọi, thử lại sau ít phút. ⇒ Claude is limiting requests. Try again in a few minutes.
Lỗi Claude API ({}): {} ⇒ Claude API error ({}): {}
Không kết nối được Claude API: kiểm tra mạng / proxy. ⇒ Can't reach the Claude API: check the network / proxy.
Không tải được video ({}), dùng ảnh bìa. ⇒ Can't get the video ({}), using the cover picture.
Claude từ chối yêu cầu: {} ⇒ Claude rejected the request: {}
Tốc độ view/giờ ⇒ Views per hour
Gia tốc ⇒ Acceleration
Tổng view lúc đó ⇒ Total views then
Hashtag không hợp lệ. ⇒ Invalid hashtag.
ngách “{}”{} ⇒ the niche “{}”{}
#{} đã có trong {}. Một hashtag TikTok cho cùng một danh sách video ở mọi nước, nên không theo dõi lần nữa được. Muốn lấy video của nước khác, dùng hashtag viết bằng tiếng nước đó. ⇒ #{} is already in {}. A TikTok hashtag gives the same videos in every country, so it can't be tracked twice. For another country, use hashtags in its language.
Ngách “{}” đang tính cho nước khác. Đặt nhãn ngách mới, hoặc đổi nước của cả ngách ở ô chọn bên phải tên ngách. ⇒ The niche “{}” counts for another country. Use a new niche name, or change the whole niche's country next to its name.
Không có hashtag #{} ⇒ No hashtag #{}
Đang có một lượt thu thập khác chạy. ⇒ Another collection is running.
{} lần liên tiếp bị chặn / mất mạng: {} ⇒ blocked / offline {} times in a row: {}
{} lỗi, không lấy được video nào. ⇒ {} errors, no videos collected.
chụp lại {} ⇒ measuring {} again
âm thanh / hashtag ⇒ sounds / hashtags
Video của @{} ⇒ Video by @{}
Đã nhập xong ⇒ Import finished
Không thấy {} ⇒ {} not found
Đang nhập {}… ⇒ Importing {}…
Không tải được bản xem trước. ⇒ Can't load the preview.
Không tải được bản xem trước: {} ⇒ Can't load the preview: {}
TikTok chỉ cho xem bình luận khi đã đăng nhập: dán cookie TikTok trong Cài đặt. ⇒ TikTok shows comments only when signed in: add a TikTok cookie in Settings.
TikTok từ chối đọc bình luận: cookie TikTok có thể đã hết hạn. ⇒ TikTok refused the comments: the cookie may have expired.
ffmpeg lỗi ⇒ ffmpeg error
Cần YouTube API key (Cài đặt → YouTube). ⇒ A YouTube API key is needed (Settings → YouTube).
Dán link kênh dạng https://www.youtube.com/@tenkenh ⇒ Paste a channel link like https://www.youtube.com/@name
Chỉ bản exe mới tạo được task Windows. ⇒ Only the exe version can create the Windows task.
Từ khoá quá ngắn ⇒ The keyword is too short
âm thanh gốc ⇒ original sound
nhạc nền ⇒ background music
Trend: chụp {} âm thanh/hashtag ⇒ Trends: measuring {} sounds/hashtags
(không nhãn) ⇒ (no label)
Chưa có tên ngách. ⇒ The niche has no name.
Đã có ngách “{}” cho nước khác. ⇒ The niche “{}” already exists for another country.
TikTok không có hashtag #{}. ⇒ TikTok has no hashtag #{}.
YouTube thịnh hành ⇒ YouTube trending
YouTube thịnh hành {} ⇒ YouTube trending {}
{} Thịnh hành {} ⇒ {} Trending {}
YouTube làm mới số liệu ⇒ YouTube: updating numbers
YouTube: gần hết quota hôm nay, mai thử lại. ⇒ YouTube: today's quota is almost used up, try again tomorrow.
Chưa có API key YouTube (Cài đặt → Săn viral). ⇒ No YouTube API key (Settings → Viral finder).
Không kết nối được YouTube: {} ⇒ Can't connect to YouTube: {}
Việt Nam ⇒ Vietnam
Mỹ ⇒ USA
Nhật ⇒ Japan
Hàn ⇒ Korea
Thái Lan ⇒ Thailand
Ấn Độ ⇒ India
Đài Loan ⇒ Taiwan
Đức ⇒ Germany
Pháp ⇒ France
Bắt đầu… ⇒ Starting…
File không còn ở chỗ cũ. ⇒ The file is no longer there.
Video dạng H.265, cần ffmpeg để xem trong app. ⇒ This is an H.265 video; FFmpeg is needed to watch it here.
Đang nhập. ⇒ An import is running.
Không thấy kênh ⇒ Channel not found
Không chuyển đổi được video: {} ⇒ Can't convert the video: {}
Chưa kết nối Telegram. ⇒ Telegram is not connected.
Đang chấm điểm… ⇒ Scoring…
Chưa có kênh nào ở tab 📈 Kênh tôi. ⇒ No channels in My channels yet.
Chấm lại mốc {}/{} ⇒ Checking point {}/{}
`;

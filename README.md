# MutilDownlader

App desktop tải video từ **Douyin, TikTok, YouTube, Instagram** (lõi: [yt-dlp](https://github.com/yt-dlp/yt-dlp), giao diện tkinter).

## Chạy
- Nhấp đúp `run.bat` (tự cài thư viện rồi mở app), hoặc:
  ```
  pip install -r requirements.txt
  python app.py
  ```
- Cần **ffmpeg** trong PATH để ghép video+audio và xuất MP3.

## Tính năng
- Dán nhiều link một lúc (mỗi dòng một link), tự nhận diện nền tảng.
- Chọn chất lượng: tốt nhất / 1080p / 720p / chỉ MP3.
- File lưu theo thư mục con từng nền tảng: `Downloads\MutilDownlader\<Nền tảng>\`.
- Dùng cookie trình duyệt (Chrome/Edge/Firefox…) cho Instagram/Douyin cần đăng nhập.
- Ưu tiên bản không logo cho TikTok/Douyin (khi nguồn có).
- Thanh tiến độ, nút dừng, nút cập nhật yt-dlp.

## Lưu ý
- Khi một trang đổi cấu trúc, bấm **Cập nhật yt-dlp** rồi mở lại app.
- Chrome/Edge đang mở có thể khoá file cookie — đóng trình duyệt trước nếu báo lỗi cookie, hoặc dùng Firefox.
- Chỉ tải nội dung bạn có quyền sử dụng.

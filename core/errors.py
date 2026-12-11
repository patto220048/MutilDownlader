"""Typed failures, so the job runner knows whether to retry, cool down or give up."""


class DownloadError(Exception):
    """Base class. `user_hint` is shown in the UI next to the message."""

    user_hint = ""


class NotFound(DownloadError):
    """The post is deleted, private or never existed. Not the identity's fault."""

    user_hint = "Bài đã bị xoá, để riêng tư hoặc link sai."


class Blocked(DownloadError):
    """The platform refused us (risk control). Cool down, then retry."""

    user_hint = "Nền tảng đang chặn tạm thời, app sẽ tự nghỉ rồi thử lại."


class NetworkError(DownloadError):
    """The request never got a real answer (DNS, TLS, timeout)."""

    user_hint = "Lỗi mạng, kiểm tra kết nối hoặc proxy."


class NeedLogin(DownloadError):
    user_hint = "Cần đăng nhập: chọn 'Cookie trình duyệt' trong Cài đặt."


class Cancelled(Exception):
    """Raised inside a running job when the user pauses or cancels it."""

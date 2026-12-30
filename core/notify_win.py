"""Windows notification from the desktop window (Windows shows a tray balloon as a normal notification)."""
from __future__ import annotations

import sys

_icon = None  # one tray icon, only visible while a notification is up


def _summary_en(done: int, skipped: int, failed: int, title: str) -> tuple[str, str]:
    def v(k: int) -> str:
        return f"{k} video" + ("" if k == 1 else "s")

    if done:
        head = f"{v(done)} downloaded"
    else:
        head = f"{v(failed)} failed" if failed else "No new videos"
    bits = [title] if done == 1 else []
    if skipped:
        bits.append(f"{v(skipped)} downloaded before, skipped")
    if failed:
        bits.append(f"{v(failed)} failed, open the app to retry" if done else "Open the app to see why and retry")
    return head, "\n".join(b for b in bits if b) or "Click to open the app"


def summary(n: dict, lang: str = "vi") -> tuple[str, str] | None:
    """(title, text) for a finished queue: {"done", "skipped", "failed", "title"}."""
    done, skipped, failed = n.get("done", 0), n.get("skipped", 0), n.get("failed", 0)
    if not done and not skipped and not failed:
        return None
    if lang == "en":
        return _summary_en(done, skipped, failed, " ".join((n.get("title") or "").split())[:120])
    if done:
        head = f"Đã tải xong {done} video"
    else:
        head = f"{failed} video tải lỗi" if failed else "Không có video mới"
    bits = [" ".join((n.get("title") or "").split())[:120]] if done == 1 else []
    if skipped:
        bits.append(f"{skipped} video đã tải trước đó, bỏ qua")
    if failed:
        bits.append(f"{failed} video lỗi, mở app để tải lại" if done else "Mở app để xem lý do và tải lại")
    return head, "\n".join(b for b in bits if b) or "Bấm để mở app"


def show(form, title: str, text: str) -> None:
    """form: the pywebview window (WinForms). Nothing is shown while the user is looking at the app."""
    from System import Func, Type  # pythonnet, already loaded by pywebview

    def go():
        global _icon
        import System.Windows.Forms as WinForms
        from System.Drawing import Icon, SystemIcons

        if WinForms.Form.ActiveForm is not None:
            return
        if _icon is None:
            _icon = WinForms.NotifyIcon()
            try:
                _icon.Icon = Icon.ExtractAssociatedIcon(sys.executable)
            except Exception:  # noqa: BLE001 - any icon will do
                _icon.Icon = SystemIcons.Information
            _icon.Text = "MutilDownlader"

            def hide(*_):
                _icon.Visible = False

            def front(*_):
                hide()
                if form.WindowState == WinForms.FormWindowState.Minimized:
                    form.WindowState = WinForms.FormWindowState.Normal
                form.Activate()

            _icon.BalloonTipClosed += hide
            _icon.BalloonTipClicked += front
            _icon.MouseClick += front
            form.FormClosed += hide  # no dead icon left in the tray
        _icon.Visible = True
        _icon.ShowBalloonTip(8000, title[:63], text[:255], getattr(WinForms.ToolTipIcon, "None"))

    form.BeginInvoke(Func[Type](go))

"""Title bar tự vẽ trên Windows: bỏ caption native, giữ khung (resize, Snap, bóng, animation).

Cách làm (kiểu VS Code/Chrome, đã thử trên WebView2 runtime 158, SDK 1.0.3856):
- Subclass cửa sổ WinForms của pywebview (`SetWindowSubclass`, cài trên GUI thread) và xử lý
  `WM_NCCALCSIZE`: client area giữ mép trên = mép trên cửa sổ -> caption biến mất; trái/phải/dưới
  vẫn là viền resize native. Khi maximize, cửa sổ tràn ra ngoài màn hình đúng bằng độ dày khung
  -> đẩy mép trên xuống từng ấy (`client_top`).
- Kéo cửa sổ: WebView2 `IsNonClientRegionSupportEnabled` + CSS `app-region: drag` trên menu bar
  -> WebView2 trả HTCAPTION cho Windows: kéo, nhấp đúp maximize, Snap đều native.
- 3 nút (frontend `WindowControls.tsx`) gọi `DesktopApi.win_*` -> `WM_SYSCOMMAND`/`WM_CLOSE`
  như nút native (đóng đi qua đúng đường Alt+F4).
"""

from __future__ import annotations

import ctypes
import logging
import sys
from typing import Any

log = logging.getLogger("vulcan_gear.winframe")

WM_NCCALCSIZE = 0x0083
WM_SYSCOMMAND = 0x0112
WM_CLOSE = 0x0010
SC_MINIMIZE = 0xF020
SC_MAXIMIZE = 0xF030
SC_RESTORE = 0xF120
SM_CYFRAME = 33
SM_CXPADDEDBORDER = 92


def client_top(window_top: int, zoomed: bool, frame: int) -> int:
    """Mép trên client area (toạ độ màn hình) cho WM_NCCALCSIZE.

    Thường: trùng mép trên cửa sổ (không caption). Maximize: Windows đặt cửa sổ lệch ra ngoài
    màn hình `frame` px (SM_CYFRAME + SM_CXPADDEDBORDER) -> bù lại để menu bar không bị cắt.
    """
    return window_top + frame if zoomed else window_top


class TitleBar:
    """Giữ subclass proc (ctypes callback phải sống hết đời cửa sổ) + HWND cho các nút."""

    def __init__(self) -> None:
        self.hwnd: int = 0
        self._proc: Any = None

    # --- cài đặt (gọi trên GUI thread, trong `before_show`) ---------------------------------
    def install(self, hwnd: int) -> bool:
        if sys.platform != "win32":
            return False
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        comctl = ctypes.windll.comctl32
        lresult = ctypes.c_ssize_t
        subproc = ctypes.WINFUNCTYPE(
            lresult,
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
            ctypes.c_size_t,
            ctypes.c_size_t,
        )
        comctl.DefSubclassProc.restype = lresult
        comctl.DefSubclassProc.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        comctl.SetWindowSubclass.argtypes = [
            wintypes.HWND,
            subproc,
            ctypes.c_size_t,
            ctypes.c_size_t,
        ]
        comctl.RemoveWindowSubclass.argtypes = [wintypes.HWND, subproc, ctypes.c_size_t]
        user32.IsZoomed.argtypes = [wintypes.HWND]

        def proc(hwnd: int, msg: int, wp: int, lp: int, _uid: int, _data: int) -> int:
            if msg == WM_NCCALCSIZE and wp:
                rc = ctypes.cast(lp, ctypes.POINTER(wintypes.RECT))
                top = rc[0].top
                r = int(comctl.DefSubclassProc(hwnd, msg, wp, lp))
                frame = user32.GetSystemMetrics(SM_CYFRAME) + user32.GetSystemMetrics(
                    SM_CXPADDEDBORDER
                )
                rc[0].top = client_top(top, bool(user32.IsZoomed(hwnd)), frame)
                return r
            return int(comctl.DefSubclassProc(hwnd, msg, wp, lp))

        self._proc = subproc(proc)
        if not comctl.SetWindowSubclass(hwnd, self._proc, 1, 0):
            log.warning("SetWindowSubclass thất bại -> giữ title bar native")
            self._proc = None
            return False
        self.hwnd = hwnd
        # SWP_NOSIZE|NOMOVE|NOZORDER|FRAMECHANGED: tính lại khung ngay
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
        return True

    def uninstall(self) -> None:
        """Trả lại title bar native (vd WebView2 không kéo được cửa sổ)."""
        if not self.hwnd:
            return
        user32 = ctypes.windll.user32
        ctypes.windll.comctl32.RemoveWindowSubclass(self.hwnd, self._proc, 1)
        user32.SetWindowPos(self.hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
        self.hwnd = 0

    @property
    def active(self) -> bool:
        return self.hwnd != 0

    # --- nút ----------------------------------------------------------------------------------
    def _post(self, msg: int, wp: int = 0) -> None:
        if self.hwnd:
            ctypes.windll.user32.PostMessageW(self.hwnd, msg, wp, 0)

    def zoomed(self) -> bool:
        return bool(self.hwnd and ctypes.windll.user32.IsZoomed(self.hwnd))

    def minimize(self) -> None:
        self._post(WM_SYSCOMMAND, SC_MINIMIZE)

    def toggle_maximize(self) -> None:
        self._post(WM_SYSCOMMAND, SC_RESTORE if self.zoomed() else SC_MAXIMIZE)

    def close(self) -> None:
        self._post(WM_CLOSE)


def install(form: Any) -> TitleBar:
    """Gọi trong `window.events.before_show` (GUI thread, form đã tạo, chưa hiện).

    Bật CSS `app-region: drag` của WebView2 khi CoreWebView2 khởi tạo xong — trước lần điều hướng
    đầu (handler của pywebview chỉ gọi Navigate bất đồng bộ trước handler này). Runtime quá cũ
    không có thuộc tính -> trả title bar native để vẫn kéo được cửa sổ.
    """
    tb = TitleBar()
    try:
        # FRAMECHANGED -> WM_SIZE khi form chưa hiện -> WinForms đọc lại trạng thái (chưa maximize)
        # và ghi đè WindowState = Normal -> đặt lại để `maximized=True` vẫn có hiệu lực.
        state = form.WindowState
        tb.install(int(form.Handle.ToInt64()))
        form.WindowState = state
    except Exception:
        log.exception("Không cài được title bar tự vẽ")
        return tb

    def ready(sender: Any, args: Any) -> None:
        if not args.IsSuccess:
            return
        try:
            sender.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
        except Exception:  # WebView2 runtime < 123
            log.exception("WebView2 không hỗ trợ app-region: drag -> title bar native")
            tb.uninstall()

    form.browser.webview.CoreWebView2InitializationCompleted += ready
    return tb

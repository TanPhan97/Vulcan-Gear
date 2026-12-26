# Hướng dẫn: title bar tự vẽ (3 nút cửa sổ cùng hàng menu) — pywebview + WebView2 trên Windows

Áp dụng cho phần mềm desktop dạng **pywebview (WinForms + WebView2) bọc giao diện web**, như Vulcan
Instruct. Kết quả: caption Windows biến mất, menu bar của app kiêm title bar, 3 nút
minimize / maximize-restore / close vẽ bằng HTML kiểu VS Code, nhưng **vẫn giữ hành vi native**: kéo
cửa sổ, nhấp đúp maximize, Aero Snap, resize viền, bóng đổ, animation minimize/maximize.

Code tham chiếu trong repo này:

| File | Vai trò |
| --- | --- |
| `backend/src/vulcan_instruct/winframe.py` | Hook `WM_NCCALCSIZE`, bật drag region WebView2, gửi lệnh nút |
| `backend/src/vulcan_instruct/desktop.py` | Cài hook ở `before_show`; `DesktopApi.win_*` cho JS |
| `frontend/src/WindowControls.tsx` | 3 nút SVG + hook `useWinState()` |
| `frontend/src/MenuBar.tsx`, `styles.css` (mục "title bar tự vẽ") | Menu bar = title bar, CSS `app-region` |
| `backend/tests/test_winframe.py` | Test phần thuần |

## 1. Tại sao không dùng `frameless=True` của pywebview

| | `frameless=True` | Cách trong tài liệu này |
| --- | --- | --- |
| Resize bằng viền | Mất (`FormBorderStyle.None`) | Giữ (viền native trái/phải/dưới) |
| Kéo cửa sổ | JS `mousemove` → Python → di chuyển: giật, không Snap | Native (WebView2 trả `HTCAPTION`) |
| Nhấp đúp maximize, Snap, Win+mũi tên | Không | Có |
| Bóng, bo góc Windows 11, animation | Một phần | Có |
| Công sức | 1 dòng | ~150 dòng Python + 1 component |

## 2. Nguyên lý

1. **Bỏ caption, giữ khung:** subclass HWND của form WinForms, bắt `WM_NCCALCSIZE`. Gọi xử lý mặc
   định (để Windows trừ viền trái/phải/dưới), rồi **đặt lại mép trên client = mép trên cửa sổ** →
   phần caption trở thành client area (WebView2 phủ lên). Khi maximize, Windows đặt cửa sổ tràn ra
   ngoài màn hình đúng `SM_CYFRAME + SM_CXPADDEDBORDER` px → cộng thêm khoảng đó vào mép trên, nếu
   không menu bar bị cắt mất ~8 px.
2. **Kéo cửa sổ:** WebView2 (runtime ≥ 123, SDK ≥ 1.0.2420) có
   `CoreWebView2Settings.IsNonClientRegionSupportEnabled`. Bật lên thì phần tử CSS
   `app-region: drag` được WebView2 báo cho Windows là `HTCAPTION` → kéo / nhấp đúp / Snap đều
   native. Nút, menu bên trong phải `app-region: no-drag`.
3. **3 nút:** HTML gọi `pywebview.api.win_*` → Python `PostMessage` `WM_SYSCOMMAND`
   (`SC_MINIMIZE` / `SC_MAXIMIZE` / `SC_RESTORE`) hoặc `WM_CLOSE` — y như nút native, nên có
   animation và đóng đi qua đúng đường Alt+F4 (sự kiện `closing` của pywebview vẫn chạy).

## 3. Làm từng bước

### Bước 1 — Module hook (Python, chỉ Windows)

Chép nguyên `winframe.py` sang dự án mới. Phần lõi:

```python
def client_top(window_top: int, zoomed: bool, frame: int) -> int:
    return window_top + frame if zoomed else window_top

def proc(hwnd, msg, wp, lp, _uid, _data):
    if msg == WM_NCCALCSIZE and wp:
        rc = ctypes.cast(lp, ctypes.POINTER(wintypes.RECT))
        top = rc[0].top                                   # mép trên cửa sổ
        r = comctl.DefSubclassProc(hwnd, msg, wp, lp)    # Windows trừ viền + caption
        frame = GetSystemMetrics(SM_CYFRAME) + GetSystemMetrics(SM_CXPADDEDBORDER)
        rc[0].top = client_top(top, IsZoomed(hwnd), frame)  # trả caption lại cho client
        return r
    return comctl.DefSubclassProc(hwnd, msg, wp, lp)

SetWindowSubclass(hwnd, proc_cb, 1, 0)
SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED)
```

Lưu ý ctypes:
- Khai báo `argtypes`/`restype` cho `DefSubclassProc`, `SetWindowSubclass`, `RemoveWindowSubclass`
  (`LRESULT` = `c_ssize_t`, 64 bit) — thiếu là tràn số với `lParam` là con trỏ.
- Giữ tham chiếu callback (`self._proc`) suốt đời cửa sổ; bị GC là crash.

Bật drag region khi CoreWebView2 khởi tạo xong (đăng ký **sau** handler của pywebview → chạy trước
khi điều hướng đầu tiên thực sự bắt đầu, không cần reload trang):

```python
def ready(sender, args):
    if args.IsSuccess:
        try:
            sender.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
        except Exception:      # runtime WebView2 quá cũ -> trả caption native, không thì kẹt cửa sổ
            tb.uninstall()

form.browser.webview.CoreWebView2InitializationCompleted += ready
```

### Bước 2 — Cài vào cửa sổ pywebview

```python
window = webview.create_window(TITLE, url, js_api=api, maximized=True, ...)

def before_show(window):              # tham số PHẢI tên `window` (pywebview dò theo tên)
    api._titlebar = winframe.install(window.native)

if sys.platform == "win32" and os.environ.get("APP_NATIVE_TITLEBAR") != "1":
    window.events.before_show += before_show
webview.start(...)
```

`before_show` chạy **đồng bộ trên GUI thread**, sau khi form và control WebView2 đã tạo, trước khi
hiện — đúng chỗ để `SetWindowSubclass` (phải gọi trên thread sở hữu HWND) và đăng ký sự kiện.
Biến môi trường là đường lui khi cần caption native.

### Bước 3 — API cho JS

```python
class DesktopApi:
    def win_state(self):   # custom=False -> frontend không vẽ nút (web mode / đã lui về native)
        tb = self._titlebar
        return {"custom": bool(tb and tb.active), "maximized": bool(tb and tb.zoomed())}
    def win_minimize(self):        self._titlebar.minimize()
    def win_toggle_maximize(self): self._titlebar.toggle_maximize()
    def win_close(self):           threading.Timer(0.2, self._titlebar.close).start()  # xem bẫy 2
```

Thuộc tính không muốn lộ ra JS thì đặt tên bắt đầu bằng `_` (pywebview phơi mọi thuộc tính public).

### Bước 4 — Frontend

- `useWinState()`: gọi `win_state()` lúc `pywebviewready` và mỗi lần `resize` (maximize/restore làm
  đổi kích thước client) → biết có vẽ nút không và nút giữa là Maximize hay Restore.
- Menu bar thêm class `titlebar` khi `custom`, chèn tiêu đề giữa (`flex: 1`) và `<WindowControls>`.
- Nút: rộng 46 px, cao bằng thanh (32 px), glyph SVG 10×10 nét 1 px `shape-rendering: crispEdges`
  (nút X dùng `geometricPrecision` cho đường chéo mịn). Hover nền `--hover`; Close hover `#e81123`
  chữ trắng (màu Windows/VS Code).

```css
.menubar.titlebar { height: 32px; padding: 0 0 0 4px; align-items: center;
  -webkit-app-region: drag; app-region: drag; }
.menubar.titlebar .menubar-item, .menubar.titlebar .menu, .winctl {
  -webkit-app-region: no-drag; app-region: no-drag; }
.winctl { display: flex; align-self: stretch; }
.winctl-btn { width: 46px; border: 0; border-radius: 0; background: transparent; }
.winctl-btn:hover { background: var(--hover); }
.winctl-btn.close:hover { background: #e81123; color: #fff; }
```

Glyph (viewBox `0 0 10 10`, `stroke="currentColor"`, `fill="none"`):

| Nút | SVG |
| --- | --- |
| Minimize | `<path d="M0 5.5H10"/>` |
| Maximize | `<rect x="0.5" y="0.5" width="9" height="9"/>` |
| Restore | `<rect x="0.5" y="2.5" width="7" height="7"/><path d="M2.5 2.5V0.5H9.5V7.5H7.5"/>` |
| Close | `<path d="M0.5 0.5L9.5 9.5M9.5 0.5L0.5 9.5"/>` |

### Bước 5 — Viền cửa sổ theo theme (tuỳ chọn)

Windows 11 vẽ viền 1 px theo màu accent hệ thống nếu bật "Show accent color on title bars" (thường
xanh dương). Đặt theo màu viền theme:

```python
border = ctypes.c_uint(0x453C36)   # COLORREF 0x00BBGGRR của #363c45
DwmSetWindowAttribute(hwnd, 34, byref(border), sizeof(border))   # DWMWA_BORDER_COLOR
DwmSetWindowAttribute(hwnd, 20, byref(c_int(1)), sizeof(c_int))  # DWMWA_USE_IMMERSIVE_DARK_MODE
```

## 4. Bẫy đã gặp

1. **Mất maximize lúc khởi động.** `SetWindowPos(FRAMECHANGED)` khi form chưa hiện sinh `WM_SIZE`;
   WinForms đọc lại trạng thái thật (chưa maximize) và ghi đè `form.WindowState = Normal`.
   Sửa: lưu `form.WindowState` trước khi cài hook, gán lại sau.
2. **Crash lúc thoát khi bấm nút Close** (`InvalidAsynchronousStateException`, exit code lạ).
   pywebview trả kết quả hàm js_api về trang bằng `Invoke` trên GUI thread; đóng cửa sổ ngay trong
   hàm thì `Invoke` rơi vào thread đã chết. Sửa: `WM_CLOSE` muộn ~200 ms (`threading.Timer`).
3. **Vùng `app-region: drag` nuốt sự kiện chuột JS.** Mọi nút/menu/ô nhập trong thanh phải
   `no-drag`; menu thả xuống nằm trong menubar cũng phải `no-drag`. Bấm vào vùng drag không đóng
   được menu đang mở bằng listener `mousedown` của window (chấp nhận được).
4. **Handler sự kiện pywebview dò tham số theo tên:** `def before_show(window)` mới nhận được
   window; tên khác → gọi không đối số → lỗi.
5. **GIL:** subclass proc là callback Python, nên mỗi message tới form phải lấy GIL. Nếu app có job
   nặng C++ (OCP, numpy…) chạy trong thread cùng process mà không nhả GIL, kéo cửa sổ trong lúc đó
   có thể giật / "Not Responding". Kiểm tra bằng cách kéo cửa sổ khi đang chạy job nặng. Nếu bị:
   chuyển job sang process riêng, hoặc viết hook bằng C#/C (không qua Python).
6. **Không cạnh trên để resize:** cạnh trên thuộc client (WebView2) nên không kéo giãn được từ
   cạnh trên; trái/phải/dưới và các góc dưới vẫn được. Snap Layouts khi rê nút maximize cũng không
   có (cần `HTMAXBUTTON`, WebView2 chế độ HWND không hỗ trợ).
7. **Ảnh chụp khi maximize có dải 8 px màu accent ở trên/trái** — đó là phần khung nằm ngoài màn
   hình, người dùng không thấy.

## 5. Kiểm tra

- Tự động, không đụng chuột người dùng: chạy app với
  `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333`, Playwright
  `connect_over_cdp("http://127.0.0.1:9333")`, bấm `.winctl-btn` (maximize → title đổi
  "Restore Down" ↔ "Maximize"; close → process thoát exit 0). Chụp cửa sổ bằng `PrintWindow`
  (`PW_RENDERFULLCONTENT = 2`), không chụp màn hình (cửa sổ khác có thể đè lên).
- Tay: kéo thanh, nhấp đúp, kéo vào mép màn hình (Snap), Win+mũi tên, resize 3 cạnh + góc dưới,
  3 nút, đổi theme, kéo cửa sổ trong lúc chạy job nặng.
- Trình duyệt thường (chế độ web) không có `window.pywebview` → không có nút, giao diện như cũ.

## 6. Sang stack khác

| Stack | Làm gì |
| --- | --- |
| pywebview + WebView2 (WinForms) | Như tài liệu này, chép nguyên `winframe.py` + `WindowControls.tsx` |
| Electron | Có sẵn: `titleBarStyle: "hidden"` + `titleBarOverlay` (nút native) hoặc tự vẽ nút + `-webkit-app-region: drag`; không cần hook |
| Tauri v2 | `decorations: false` + `data-tauri-drag-region`; resize/Snap cần plugin hoặc hook tương tự bước 1 |
| PySide6/Qt (vd Vulcan Plastic) | Không có `app-region`. Cách tương đương: `nativeEvent` bắt `WM_NCCALCSIZE` (như bước 1) + `WM_NCHITTEST` trả `HTCAPTION` cho vùng trống của menu bar và `HTCLIENT` cho widget; nút là `QToolButton` gọi `showMinimized()`/`showMaximized()`/`showNormal()`/`close()` |

# Hướng dẫn dựng giao diện desktop + điều khiển 3D kiểu SolidWorks

Rút ra từ Vulcan Plastic (`src/vulcan_plastic/ui/`), viết để mang sang dự án khác. Stack: **PySide6 + pyvista/pyvistaqt (VTK) + matplotlib**, Windows, đóng gói PyInstaller. Mỗi mục có: cách làm, đoạn code dùng lại được, bẫy đã gặp.

| Mục | Nội dung | File gốc trong Vulcan Plastic |
|---|---|---|
| 1 | Kiến trúc và phụ thuộc | `pyproject.toml` |
| 2 | Cửa sổ chính: layout, action, menu, settings, **splash**, **nhiều cửa sổ 3D** | `ui/app.py`, `ui/splash.py`, `ui/workspace.py` |
| 3 | Theme sáng/tối (QPalette + QSS) | `ui/theme.py` |
| 4 | Icon SVG đổi màu theo theme | `ui/icons.py`, `ui/icons/*.svg` |
| 5 | Song ngữ i18n, đổi ngôn ngữ khi đang chạy | `viz/i18n/`, `app.py::_set_ui_lang` |
| 6 | Tác vụ nặng trên thread, kéo-thả file | `app.py::Worker`, `panels.py::_DropList` |
| 7 | Viewport 3D: tô màu, picking, marker, clip, mặt cắt, **xem trước, kiểu hiển thị, đo** | `ui/viewer.py`, `core/measure.py` |
| 8 | **Điều khiển chuột/phím kiểu SolidWorks**, **view cube**, camera chuyển động mượt | `ui/navigation.py`, `ui/viewcube.py` |
| 9 | SpaceMouse 3Dconnexion (Navigation Library) | `ui/navlib.py` |
| 10 | Panel 2D (matplotlib nhúng), bảng, bộ lọc, panel chỉnh sửa | `ui/panels.py`, `ui/edit_panel.py` |
| 11 | Live link với SolidWorks | `ui/live.py` |
| 12 | Test, đóng gói exe | `tests/test_navigation.py`, `vulcan_plastic.spec` |
| 13 | Checklist khi dựng phần mềm mới | — |

---

## 1. Kiến trúc

```
core/      thuần NumPy: tính toán, không import Qt / VTK / matplotlib
viz/       hình tĩnh matplotlib, i18n YAML, hằng số colormap dùng chung GUI + báo cáo
ui/
  splash.py      màn hình khởi động, nạp thư viện nặng từng bước rồi mới tạo MainWindow
  app.py         MainWindow: toolbar, menu, splitter 3 cột, worker thread, settings, chuyển cửa sổ
  workspace.py   Workspace (tab + bố trí lưới), DocPane, Document, xem trước hình học (PreviewLoader)
  theme.py       bảng màu + QSS + QPalette
  icons.py       SVG -> QIcon theo màu theme
  viewer.py      Viewer(QWidget): thanh điều khiển + QtInteractor + thanh view, kiểu hiển thị, đo
  navigation.py  SolidWorksNavigation + quy ước trục "lên" + nội suy camera (thuần NumPy)
  viewcube.py    ViewCube: khối lập phương góc trên phải, renderer VTK lớp 1
  navlib.py      SpaceMouse qua TDxNavLib.dll (ctypes)
  panels.py      FilePanel, MetricsPanel, FindingsPanel, SectionPanel
  edit_panel.py  EditPanel: chỉ thu tham số, phát Signal op(name, params)
core/measure.py  Probe, Measurement, EdgeSnap (bắt dính góc/cạnh), thuần NumPy
```

Nguyên tắc:
- **Toán camera viết thuần NumPy**, tách khỏi Qt/VTK → test được không cần OpenGL (mục 12).
- Widget giao tiếp bằng `Signal`, không gọi chéo vào nội bộ của nhau. `MainWindow` là nơi nối dây.
- Không chuỗi giao diện nào viết cứng: mọi nhãn qua `T(key)`.
- Import nặng (`pyvistaqt`, `matplotlib`, `vtkmodules`) để trong hàm → app khởi động nhanh, CLI không kéo theo Qt.

Phụ thuộc:

```toml
[project.optional-dependencies]
gui = ["PySide6>=6.7", "pyvista>=0.44", "pyvistaqt"]
[project.gui-scripts]          # gui-scripts: không bật console trên Windows
myapp-gui = "myapp.ui.app:main"
[tool.setuptools.package-data]
myapp = ["ui/*.ico", "ui/icons/*.svg", "viz/i18n/*.yaml"]
```

---

## 2. Cửa sổ chính

### 2.1 Bố cục

```
┌ QToolBar (icon + chữ, không di chuyển) ────────────────────────────────┐
├ QSplitter(Horizontal) ─────────────────────────────────────────────────┤
│ QScrollArea           │ card: Workspace (mục 2.6)   │ QTabWidget       │
│  card "FILES"         │  [tab 1|tab 2 ✕][⊞][▭ ▥ ▤ ▦]│  Chỉ số          │
│  card "ANALYSIS"(form)│  DocPane → Viewer:          │  Phát hiện (n ●) │
│  card "EXPORT"        │  [mode][part][range][auto]  │  Mặt cắt         │
│  [Run] (primary)      │  QStackedWidget:            │  Chỉnh sửa       │
│  progress + step text │   0 = trang trống / loading │  Ghi chú         │
│                       │   1 = QtInteractor + cube   │                  │
│                       │  [Iso ±X…][style][Đo]…      │                  │
├ QStatusBar (giá trị pick, thông báo) ──────────────────────────────────┤
```

- Splitter: `setSizes([340, 760, 480])`, `setStretchFactor(1, 1)` để chỉ viewport giãn.
- Cột trái bọc trong `QScrollArea` (`setWidgetResizable(True)`, tắt cuộn ngang, `setMinimumWidth(inner.minimumSizeHint().width() + 14)`), để màn hình nhỏ không bị bóp form.
- "Card" = `QFrame` có `objectName("card")` + tiêu đề viết hoa `objectName("cardTitle")`; QSS lo phần nhìn:

```python
def _card(self, title, inner) -> QFrame:
    f = QFrame(); f.setObjectName("card")
    v = QVBoxLayout(f); v.setContentsMargins(10, 8, 10, 10); v.setSpacing(6)
    lab = QLabel(title.upper()); lab.setObjectName("cardTitle"); v.addWidget(lab)
    v.addWidget(inner, 1) if isinstance(inner, QWidget) else v.addLayout(inner)
    return f
```

- **Trang trống** (empty state) trong `QStackedWidget` index 0: tiêu đề, mô tả, nút "Mở file" (primary) + nút phụ. Có dữ liệu thì `stack.setCurrentIndex(1)`. Tránh viewport đen trống lúc mới mở.

### 2.2 Action, phím tắt, toolbar, menu

Một `QAction` dùng chung cho toolbar, menu và phím tắt; tooltip tự ghép phím tắt:

```python
def act(key, fn, icon=None, shortcut=None):
    a = QAction(self.T(key), self)
    if icon: icons.set_icon(a, icon)
    if shortcut:
        a.setShortcut(QKeySequence(shortcut))
        a.setToolTip(f"{self.T(key)}  ({QKeySequence(shortcut).toString()})")
    a.triggered.connect(fn)
    return a
```

Phím tắt Vulcan Plastic dùng: `Ctrl+O` mở file, `Ctrl+Shift+O` mở case, `F5` chạy, `Ctrl+E` xuất, `Ctrl+Shift+P` chụp hình, `Ctrl+,` cài đặt, `Ctrl+T` đổi theme, `Ctrl+L` bật live, `Ctrl+Q` thoát; cửa sổ 3D: `Ctrl+N` mới, `Ctrl+W` đóng, `Ctrl+Tab` / `Ctrl+Shift+Tab` chuyển, `Ctrl+Shift+N` mở part vào cửa sổ mới; `Ctrl+M` đo, `Ctrl+Z` / `Ctrl+Y` hoàn tác/làm lại chỉnh sửa, `Ctrl+Shift+E` tab Chỉnh sửa. Không dùng `Ctrl+1..7` và các phím `F`, `Z` (không Ctrl), mũi tên, `Esc` cho action toàn cục vì viewport cần (mục 8, 7.10).

Phím tắt chỉ có hiệu lực trong một widget (vd. `Delete` trong danh sách file):

```python
a = QAction(self); a.setShortcut(QKeySequence.Delete)
a.setShortcutContext(Qt.WidgetShortcut); a.triggered.connect(self.remove_selected)
self.list.addAction(a)
```

### 2.3 Lưu trạng thái giữa các phiên (`QSettings`)

```python
self.settings = QSettings("Org", "App")
geo = self.settings.value("geometry")
if geo is None or not self.restoreGeometry(geo): self.resize(1560, 940)
if (s := self.settings.value("splitter")) is not None: self.split.restoreState(s)
# closeEvent: settings.setValue("geometry", saveGeometry()); setValue("splitter", split.saveState())
```

Lưu thêm: theme, ngôn ngữ, thư mục mở gần nhất (`last_dir`).

### 2.4 Khởi động trên Windows

```python
def main(files=None):
    os.environ.setdefault("QT_API", "pyside6")          # để pyvistaqt chọn PySide6
    if sys.platform == "win32":                          # icon taskbar riêng, không phải python.exe
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Org.App")
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("App"); app.setOrganizationName("Org")
    app.setWindowIcon(QIcon(str(ICON)))
    w = MainWindow(files if files is not None else sys.argv[1:])
    app._main_window = w                                 # giữ tham chiếu, tránh bị GC
    w.show(); return app.exec()
```

`closeEvent`: hỏi xác nhận nếu worker còn chạy, dừng thread live, lưu layout, **đóng viewer** (`plotter.close()`, đóng SpaceMouse) trước `super().closeEvent`, nếu không VTK có thể crash khi thoát. Có nhiều cửa sổ 3D thì đóng **mọi** viewer; thread nạp xem trước không ngắt được thì `wait()` cho xong trước khi đóng.

`main()` trong Vulcan Plastic chỉ gọi `splash.run(files)` (mục 2.5), các bước ở trên nằm trong đó.

### 2.5 Màn hình khởi động (splash)

Import `numpy/scipy`, `pyvista/vtk` và tạo `QtInteractor` (OpenGL) mất vài giây ở lần chạy đầu. Nếu không có gì hiện lên, người dùng sẽ bấm đúp `.bat` thêm lần nữa. Cách làm: **trước khi hiện splash chỉ import PySide6 và module i18n nhẹ**, sau đó import từng nhóm và cập nhật thanh tiến độ.

```python
def run(files=None):
    t0 = time.perf_counter()
    app = QApplication.instance() or QApplication(sys.argv)       # + AppUserModelID, icon như 2.4
    settings = QSettings("Org", "App")
    T = lambda key, **kw: tr(str(settings.value("ui_lang", "vi")), f"ui.{key}", **kw)
    splash = Splash(T, __version__, theme.colors(str(settings.value("theme", "dark"))))  # màu theo theme đã lưu
    splash.show()
    splash.step(T("splash_numeric"), 10); import numpy, scipy.spatial
    splash.step(T("splash_3d"), 30);      import pyvista, pyvistaqt
    splash.step(T("splash_modules"), 60); from .app import MainWindow   # import nặng để ở đây, không ở đầu file
    splash.step(T("splash_window"), 80);  w = MainWindow(files or sys.argv[1:]); app._main_window = w
    splash.step(T("splash_ready"), 100)
    if (rest := 0.6 - (time.perf_counter() - t0)) > 0: time.sleep(rest)   # tránh splash chớp tắt
    w.show(); splash.close(); return app.exec()
```

- `Splash(QWidget)` với cờ `Qt.SplashScreen | FramelessWindowHint | WindowStaysOnTopHint` + `WA_TranslucentBackground`, bên trong là một `QFrame` bo góc 12 px có QSS cục bộ (theme chưa `apply` lúc này). Đặt giữa `primaryScreen().availableGeometry()`.
- `step()` gọi `QApplication.processEvents()`: event loop chưa chạy, không có lệnh này thì splash không vẽ lại.
- `theme.colors(name)` trả dict màu mà **không** đụng tới `QApplication` → dùng được trước `theme.apply`.

### 2.6 Nhiều cửa sổ 3D (workspace)

Tối đa `MAX_WINDOWS = 4` cửa sổ 3D trong vùng giữa. Mỗi cửa sổ có danh sách part, tùy chọn phân tích và kết quả riêng. Panel trái/phải **chỉ có một bộ**, luôn hiển thị cửa sổ đang chọn.

| Lớp | Vai trò |
|---|---|
| `Document` | 1 cửa sổ: `viewer`, `pane`, `state` (snapshot panel khi đang không active), cache mesh, stack undo/redo |
| `DocPane(QFrame#pane)` | khung chứa viewer + header (tiêu đề, ✕) chỉ hiện khi xếp lưới; nhận kéo-thả riêng |
| `Workspace(QFrame#card)` | `QTabBar` + nút cửa sổ mới + 4 nút bố trí (`single`, `cols`, `rows`, `grid`) + `QGridLayout` |

**Chuyển cửa sổ = lưu/nạp state của panel:**

```python
def activate(self, doc):
    if doc is self.doc: return
    if self.doc is not None: self.doc.state = self._doc_state()   # files, opts, res, scal, tab, progress…
    self.doc = doc
    self.workspace.set_active(doc.pane)
    self._apply_state(doc.state)        # None = cửa sổ mới: xóa danh sách, giữ tùy chọn phân tích
    self._update_title()

def _apply_state(self, s):
    self._loading = True                # signal "đổi file/tùy chọn" của panel bị bỏ qua khi đang nạp
    try: ...set widget từ s...
    finally: self._loading = False
    self._fill_panels()
```

- Mọi slot "dữ liệu đổi" kiểm tra `if self._loading: return`, nếu không thì nạp state sẽ đánh dấu dirty hoặc xóa kết quả.
- **Viewer không cần lưu state**: mỗi cửa sổ có `Viewer` riêng nên camera, số đo, mặt cắt tự giữ nguyên.
- Click vào bất kỳ đâu trong pane (kể cả widget VTK) chọn cửa sổ đó: `pane.watch_clicks(workspace)` cài event filter lên pane và **mọi con** của nó, bắt `MouseButtonPress`/`FocusIn`, trả `False` để sự kiện vẫn đi tiếp.
- Worker chạy cho một cửa sổ: lưu `_job_doc = self.doc` lúc bắt đầu; `finished_ok`/`failed` gọi `activate(_job_doc)` **trước** slot `done`, vì slot ghi kết quả vào panel đang active. Trong lúc chạy vẫn xem được cửa sổ khác; dòng tiến độ ghi `[n]`. Không cho đóng cửa sổ đang chạy job hoặc đang live.
- Đóng cửa sổ cuối cùng = xóa nội dung (`clear()`), không đóng.
- Số cửa sổ: lấy số nhỏ nhất còn trống `min({1..4} - used)`, để tab giữ "1 · 2 · 3" ổn định.
- Đổi ngôn ngữ (mục 5) giờ gom **toàn bộ** cửa sổ: `_bundle()` = list `{state, meshes, view: {mode, part}}` + cửa sổ active + bố trí, rồi `_restore_bundle()` tạo lại từng cửa sổ.

**Bẫy quan trọng — không bao giờ đổi parent của widget VTK:**

```python
def relayout(self):                     # chỉ đổi Ô trong lưới, không reparent
    for p in self.panes: self.grid.removeWidget(p)
    for k in range(MAX_WINDOWS): self.grid.setRowStretch(k, 0); self.grid.setColumnStretch(k, 0)
    tiled = self.mode != "single" and len(self.panes) > 1
    for p, (r, c, rs, cs) in zip(self.panes, self.cells(len(self.panes))):
        show = tiled or p is self.active
        p.header.setVisible(tiled)
        if show:
            self.grid.addWidget(p, r, c, rs, cs)
            self.grid.setRowStretch(r, 1); self.grid.setColumnStretch(c, 1)
        p.setVisible(show)
```

Render window VTK gắn vào native window của widget; Qt tạo lại native window khi reparent → màn hình đen hoặc crash. Vì vậy chế độ "một cửa sổ" **không** dùng `QStackedWidget` hay `QTabWidget` chứa viewer: mọi pane cùng nằm trong một `QGridLayout`, chỉ `setVisible`. `cells()` là hàm thuần (lưới 2 × 2 với số pane lẻ: pane cuối chiếm cả hàng dưới), test được không cần GUI.

Viền cam cho pane active: dynamic property + QSS, nhớ polish lại (mục 3):

```python
pane.setProperty("active", on)
pane.style().unpolish(pane); pane.style().polish(pane)
```
```css
QFrame#pane {{ background: {panel}; border: 1px solid {border}; border-radius: 6px; }}
QFrame#pane[active="true"] {{ border: 2px solid {accent}; }}
```

Chỉ đặt `active=True` khi có > 1 cửa sổ, để một cửa sổ đơn không bị viền cam.

**Mở part vào đâu**: hàm `_choose_target(target)`: `"current"` | `"new"` | `None` = theo cài đặt (`ask` mặc định). Cửa sổ hiện tại còn trống thì luôn dùng nó. `ask` → `QMessageBox` với 2 nút tùy chỉnh (`addButton(text, AcceptRole)`) + `setCheckBox(QCheckBox("Ghi nhớ"))`; tick thì lưu `QSettings` và đồng bộ `QActionGroup` trong menu *Cửa sổ › Khi mở part*. Đủ 4 cửa sổ thì hỏi có mở vào cửa sổ hiện tại không.

### 2.7 Nút toolbar có mũi tên menu

```python
tb.addAction(self.a_open)
btn = tb.widgetForAction(self.a_open)
if isinstance(btn, QToolButton):
    btn.setMenu(open_menu)                            # "vào cửa sổ hiện tại", "vào cửa sổ mới", "mở case"
    btn.setPopupMode(QToolButton.MenuButtonPopup)     # bấm thân = action mặc định, bấm mũi tên = menu
```

Các action trong menu cũng nằm trong menu *File*, cùng một `QAction` nên phím tắt và trạng thái enable đồng bộ.

---

## 3. Theme sáng/tối

Một bảng màu dạng dict → vừa đổ vào `QPalette`, vừa format vào QSS, vừa dùng cho nền viewport và matplotlib.

```python
ACCENT = "#E69138"
THEMES = {
  "dark":  dict(window="#1d2025", base="#16191d", alt="#1b1e23", panel="#23272e", raised="#2b3038",
                text="#e4e7eb", muted="#939ca7", border="#363c45", hover="#323843", accent=ACCENT,
                accent_text="#1b1b1b", view_top="#2f353e", view_bottom="#121417", mesh="#c9ced5",
                plot_bg="#16191d", grid="#3a414b"),
  "light": dict(window="#eef0f3", base="#ffffff", alt="#f6f7f9", panel="#ffffff", raised="#f3f4f6",
                text="#1d2228", muted="#5d5d60", border="#cfd4da", hover="#e6e9ee", accent=ACCENT,
                accent_text="#ffffff", view_top="#ffffff", view_bottom="#d9dee5", mesh="#b4bcc6",
                plot_bg="#ffffff", grid="#d5d9df"),
}

def apply(app, name):
    c = THEMES.get(name, THEMES["dark"])
    app.setStyle("Fusion")                      # Fusion tôn trọng palette + QSS nhất quán
    pal = QPalette()
    for role, key in ((QPalette.Window, "window"), (QPalette.Base, "base"), (QPalette.AlternateBase, "alt"),
                      (QPalette.Button, "raised"), (QPalette.WindowText, "text"), (QPalette.Text, "text"),
                      (QPalette.ButtonText, "text"), (QPalette.Highlight, "hover"),
                      (QPalette.HighlightedText, "text"), (QPalette.PlaceholderText, "muted"),
                      (QPalette.Link, "accent")):
        pal.setColor(role, QColor(c[key]))
    for r in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        pal.setColor(QPalette.Disabled, r, QColor(c["muted"]))
    app.setPalette(pal)
    app.setStyleSheet(QSS.format(icons=ICON_DIR_POSIX, **c))
    icons.recolor(c["text"], c["muted"])        # mục 4
    return c
```

Các rule QSS đáng giữ (dấu `{{ }}` vì dùng `str.format`):

```css
QWidget {{ color: {text}; font-size: 9.5pt; }}
QToolBar {{ background: {panel}; border: none; border-bottom: 1px solid {border}; padding: 4px; }}
QToolBar QToolButton:hover {{ background: {hover}; }}
QFrame#card {{ background: {panel}; border: 1px solid {border}; border-radius: 8px; }}
QLabel#cardTitle {{ font-weight: 600; font-size: 8.5pt; color: {muted}; letter-spacing: 0.5px; }}
QLabel#muted {{ color: {muted}; }}
QPushButton, QToolButton#flat {{ background: {raised}; border: 1px solid {border}; border-radius: 5px; padding: 5px 10px; }}
QToolButton#flat:checked {{ border-color: {accent}; color: {accent}; }}         /* nút bật/tắt */
QPushButton#primary {{ background: {accent}; color: {accent_text}; border: none; font-weight: 600; padding: 8px; }}
QToolButton#chip {{ border: 1px solid {border}; border-radius: 11px; padding: 2px 10px; }}  /* chip lọc */
QToolButton#chip:!checked {{ color: {muted}; }}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {{ border-color: {accent}; }}
QComboBox::down-arrow {{ image: url({icons}/arrow_down.svg); width: 10px; height: 10px; }}
QAbstractSpinBox::up-arrow {{ image: url({icons}/arrow_up.svg); width: 8px; height: 8px; }}
QTabBar::tab {{ color: {muted}; padding: 7px 14px; border: none; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {text}; border-bottom: 2px solid {accent}; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 3px; }}
QCheckBox::indicator:checked {{ background: {accent}; image: url({icons}/check.svg); }}
QScrollBar::handle:vertical {{ background: {border}; border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
```

Đổi theme khi đang chạy: `theme.apply(...)` rồi gọi `set_theme(c)` cho các phần không theo QSS: nền viewport (`plotter.set_background(c["view_bottom"], top=c["view_top"])`, gradient), màu chữ thanh màu, hình matplotlib (`style_axes`: facecolor, spines, tick, grid).

**Bẫy:**
- Ghi đè mũi tên combobox/spinbox bằng QSS thì phải tự cung cấp ảnh mũi tên, nếu không mũi tên biến mất. Đường dẫn trong `url()` phải dùng `/` (`Path.as_posix()`).
- Muốn tô màu riêng một nút sau khi đã có QSS toàn cục thì dùng `setStyleSheet` cục bộ với selector cụ thể (vd. chip P1 đỏ: `QToolButton#chip:checked { color: #d64545; }`).
- Selector theo dynamic property (`QFrame#pane[active="true"]`) **không tự cập nhật** khi `setProperty` đổi giá trị: phải `style().unpolish(w); style().polish(w)` cho chính widget đó (và từng widget con có selector riêng, vd. `QLabel#paneTitle[active="true"]`).
- Tách `colors(name) -> dict` khỏi `apply(app, name)` để màn hình khởi động và các widget tạo trước `apply` lấy được màu.

---

## 4. Icon SVG đổi màu theo theme

SVG kiểu line icon 24×24, `stroke="currentColor"`:

```xml
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none"
     stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
  <path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/></svg>
```

**QtSvg bỏ qua `currentColor`** → thay chuỗi trước khi render; registry `weakref` để đổi màu lại toàn bộ khi đổi theme:

```python
_registry, _color = [], {"normal": "#e4e7eb", "disabled": "#6b737d"}

@cache
def _pixmap(name, color, size):
    svg = (DIR / f"{name}.svg").read_text(encoding="utf-8").replace("currentColor", color)
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, size, size)); p.end()
    return pm

def icon(name, color=None):
    ic = QIcon()
    for s in (16, 20, 24, 32, 48):                       # nhiều size: nét sắc ở mọi DPI
        ic.addPixmap(_pixmap(name, color or _color["normal"], s), QIcon.Normal)
        ic.addPixmap(_pixmap(name, _color["disabled"], s), QIcon.Disabled)
    return ic

def set_icon(target, name, color=None):                 # QAction hoặc QAbstractButton
    target.setIcon(icon(name, color)); _registry.append((weakref.ref(target), name, color))

def recolor(normal, disabled):
    _color.update(normal=normal, disabled=disabled)
    alive = []
    for ref, name, color in _registry:
        t = ref()
        if t is None: continue
        try: t.setIcon(icon(name, color))
        except RuntimeError: continue                    # object C++ đã bị xóa
        alive.append((ref, name, color))
    _registry[:] = alive
```

Nút primary truyền màu cố định (`set_icon(btn_run, "play", c["accent_text"])`) để icon không đổi theo theme.

Icon Vulcan Plastic đang có: open, case, folder, plus, trash, up/down, swap, play, export, camera, refresh, live, solidworks, theme, info, auto, clip, edges, fit, iso, copy, check, arrow_up/down, mcp, measure, window_new; bố trí `layout_single/cols/rows/grid`; kiểu hiển thị `ds_shaded`, `ds_shaded_edges`, `ds_hlr`, `ds_hlv`, `ds_wireframe`.

Icon trong item của `QComboBox` (`addItem(icon, text, data)`) **không** có trong registry `weakref` → khi đổi theme phải gọi `setItemIcon(i, icons.icon(name))` lại cho từng item (xem `Viewer.set_theme`). Tooltip từng item: `setItemData(i, tip, Qt.ToolTipRole)`.

---

## 5. Song ngữ (i18n)

```python
# viz/i18n/__init__.py — vi.yaml / en.yaml, khóa lồng nhau "ui.open_stl"
@cache
def strings(lang): return yaml.safe_load((_DIR / f"{lang}.yaml").read_text(encoding="utf-8"))

def tr(lang, key, **kw):
    val = strings(lang)
    for k in key.split("."): val = val[k]
    return val.format(**kw) if kw and isinstance(val, str) else val
```

Trong cửa sổ: `def T(self, key, **kw): return tr(self.lang, f"ui.{key}", **kw)`; truyền `T` vào constructor của mọi panel con.

**Đổi ngôn ngữ khi đang chạy:** không đi `setText` lại từng widget. Thay vào đó gom state (`_state()`: danh sách file, tùy chọn form, kết quả phân tích, mode/part/tab đang xem) → tạo `MainWindow(state=state)` mới → `show()` → `close()` cửa sổ cũ. Kết quả tính toán là object Python nên chuyển sang không mất gì. Không cho đổi khi worker đang chạy. Có nhiều cửa sổ 3D thì state là bundle của mọi cửa sổ (mục 2.6).

---

## 6. Thread và kéo-thả

### 6.1 Worker chung cho mọi tác vụ nặng

```python
class Worker(QThread):
    progress = Signal(str, float); finished_ok = Signal(object); failed = Signal(str)
    def __init__(self, fn): super().__init__(); self.fn = fn
    def run(self):
        try: self.finished_ok.emit(self.fn(lambda m, f: self.progress.emit(m, f)))
        except Exception as e:
            import traceback; self.failed.emit(f"{e}\n\n{traceback.format_exc()}")

def _start(self, fn, done, label):
    self._set_busy(True, label)       # disable nút/action, đổi chữ nút Run, BusyCursor
    self.worker = Worker(fn)
    self.worker.progress.connect(self._progress)   # progress bar + "bước · 12 s"
    self.worker.finished_ok.connect(done); self.worker.failed.connect(self._failed)
    self.worker.start()
```

- Hàm `fn(progress)` chạy trong thread **không được động vào widget**; chỉ trả kết quả, UI cập nhật ở slot `done` (thread chính).
- Lỗi: `QMessageBox` hiện dòng đầu, `setDetailedText` chứa traceback.
- Chuỗi tác vụ: `run(then=self.export)` → sau khi phân tích xong gọi `QTimer.singleShot(0, then)`.
- Cờ `_dirty`: đổi tùy chọn sau khi đã có kết quả thì hiện "kết quả cũ", bấm Xuất sẽ hỏi chạy lại.

### 6.2 Kéo-thả

- Cửa sổ: `setAcceptDrops(True)` + `dragEnterEvent` (`hasUrls` → `acceptProposedAction`) + `dropEvent` (`u.toLocalFile()`); thư mục thì lấy các file hợp lệ bên trong.
- `QListWidget` vừa sắp xếp nội bộ vừa nhận file từ Explorer: `DragDropMode.DragDrop` + `MoveAction`; trong `dragEnter/dragMove/drop` nếu `hasUrls` thì tự xử lý, ngược lại gọi `super()`. Thứ tự đổi → `model().rowsMoved` → đánh lại nhãn.

### 6.3 Đặt giá trị widget bằng code

Luôn bọc `blockSignals(True/False)` khi set giá trị từ code để không kích hoạt slot (vẽ lại 2 lần, hoặc đánh dấu dirty sai). Ví dụ slider ↔ spinbox đồng bộ hai chiều trong `SectionPanel`.

---

## 7. Viewport 3D (pyvistaqt)

### 7.1 Khung

```python
from pyvistaqt import QtInteractor
self.plotter = QtInteractor(self)
self.plotter.add_axes(color=c["text"])                                  # trục nhỏ ở góc
self.navigation = SolidWorksNavigation(self.plotter, self._fit, self)  # mục 8
self.spacemouse = navlib.SpaceMouse(self.plotter, self.navigation, self._model_extents, self._hit, self)
self.cube = ViewCube(self.plotter, self.view_direction, self)           # mục 8.6
self.plotter.interactor.installEventFilter(self)                         # dừng animation, Esc khi đo
self.stack.addWidget(self.plotter.interactor)
```

Thanh trên: `mode` (Độ dày / Sai lệch / Draft / …), `part` (tất cả / từng part), `vmin–vmax` (`QDoubleSpinBox`, `setKeyboardTracking(False)` để chỉ vẽ khi nhấn Enter hoặc rời ô), nút *Auto* (percentile 2–98, làm tròn 0.25). Thanh dưới: Iso ±X ±Y ±Z, Fit, Cắt 3D (checkable), Cạnh (checkable), nhãn giá trị pick (`TextSelectableByMouse`). Disable toàn bộ khi chưa có dữ liệu.

### 7.2 Vẽ lại mà giữ camera

```python
def redraw(self, reset=False):
    key = tuple(p.name for p in parts)
    reset = reset or key != self._key                      # đổi tập part → về iso
    cam = None if reset else pl.camera_position
    pl.clear_plane_widgets(); pl.clear()
    if not pl.renderer.lights: pl.enable_lightkit()       # clear() xóa đèn: chỉ còn headlight, mặt iso sáng như nhau
    for i, p in enumerate(parts):
        kw = dict(show_edges=edges, edge_color=c["border"], name=p.name, specular=0.15, ambient=0.15,
                  scalars=mode, preference="cell", cmap=CMAPS[mode], clim=(lo, hi), nan_color=NAN_COLOR,
                  show_scalar_bar=(i == 0),               # 1 thanh màu cho cả cảnh
                  scalar_bar_args=dict(vertical=True, position_x=0.915, position_y=0.15, height=0.65,
                                       width=0.04, fmt="%.2f", n_labels=5, color=c["text"]))
        actor = pl.add_mesh_clip_plane(mesh, **kw) if clip else pl.add_mesh(mesh, **kw)
    ...
    if cam is None: self.set_view("iso")
    else: pl.camera_position = cam; pl.render()
```

- Nhiều part: đặt cạnh nhau theo X (`shift`, khe 10 mm), nhãn tên part phía trên (`add_point_labels(..., always_visible=True)`). Lưu `(part, shift, placement)` để đổi tọa độ view ↔ part khi pick (`_to_view`, `_to_part`).
- Đặt `name=` cho mọi actor để thay thế/xóa theo tên (`remove_actor("finding")`).
- Chế độ live (cập nhật liên tục): `set_result(..., keep_camera=True)` chỉ tô màu lại, không reset view.
- Mesh không có pháp tuyến theo góc đỉnh (STL thô, bản xem trước): `smooth_shading=True, split_sharp_edges=True, feature_angle=40`. Không tách cạnh sắc thì mặt phẳng lớn bị nội suy pháp tuyến với mặt bên cạnh, thành một mảng sáng đều, mất cảm giác khối.

### 7.3 View chuẩn theo quy ước trục "lên"

Trục "lên" trên màn hình là **quy ước hiển thị** (Z lên mặc định, Y lên như SolidWorks), độc lập với hướng rút khuôn. Toán ở `navigation.py` (mục 8.5):

```python
def set_view(self, key, animate=False):          # "iso", "+x", "-y", ...
    if key == "iso":
        vec, vu = navigation.named_view("iso", self.up_axis)
    else:
        vec = zeros(3); vec["xyz".index(key[1])] = 1 if key[0] == "+" else -1
        vec, vu = navigation.view_toward(vec, self.up_axis)   # nhìn dọc trục "lên" → viewup = cạnh front
    self._go(lambda: (pl.view_vector(vec, viewup=vu), pl.reset_camera()), animate)   # mục 8.7
```

Nhìn dọc đúng trục "lên" thì viewup phải đổi sang trục khác, nếu không VTK báo lỗi view-up song song. `view_toward` xử lý: nhìn từ trên thì cạnh front nằm dưới, nhìn từ dưới thì cạnh front nằm trên (giống `Ctrl+5` / `Ctrl+6` của SolidWorks).

### 7.4 Picking (chỉ nút trái)

```python
pl.enable_point_picking(self._on_pick, use_picker=True, show_message=False, show_point=True,
                        left_clicking=True, color=c["accent"], point_size=10)   # gọi 1 lần duy nhất
```

Trong `_on_pick`: đổi điểm về tọa độ part, tra `cKDTree` trên tâm tam giác để lấy giá trị mọi scalar, hiện ở nhãn + status bar, lưu `last_pick` cho chức năng "thêm ghi chú tại điểm".

### 7.5 Marker và nhảy camera tới vị trí

```python
# Di chuyển CAMERA, giữ hướng nhìn; đừng dùng vtkCamera.SetDistance (nó dời focal point).
pos, old_focal, up = pl.camera_position
d = unit(pos - old_focal)
pl.camera_position = [focal + d * max(8 * r, 0.45 * diag, 30), focal, up]
pl.reset_camera_clipping_range(); pl.render()
```

Marker: cầu mờ (opacity 0.3) + cầu wireframe + nhãn `always_visible=True` màu theo mức độ (P1 đỏ, P2 cam, P3 xám), nên vẫn thấy vị trí khi bị che. Mọi actor phụ đặt `pickable=False` để không chặn picking.

### 7.6 Mặt cắt

- *Cắt 3D*: `add_mesh_clip_plane` (widget kéo bằng nút trái, không xung đột với điều hướng ở mục 8).
- Xem trước mặt cắt từ tab 2D: vẽ hình chữ nhật bán trong suốt (`opacity=0.22`, `lighting=False`, viền accent) tại `axis = value`, rộng hơn bbox 8 % + 1 mm. Chỉ hiện khi tab Mặt cắt đang mở.

### 7.7 Chụp hình

`plotter.screenshot(path, scale=2)` (scale 2 cho ảnh nét để đưa vào báo cáo). Không có cửa sổ render (headless) thì fallback render off-screen. Ẩn view cube khi chụp (`cube.set_visible(False)` trong `try/finally`) để ảnh báo cáo sạch.

### 7.8 Xem trước hình học trước khi phân tích

Mở part là thấy hình ngay; phân tích (vài giây đến vài chục giây) chỉ chạy khi bấm *Phân tích*.

- `PreviewResult` có cùng interface với kết quả thật (`parts()`, `case.pull_direction`) cộng thêm cờ `preview = True`. Viewer đọc `getattr(res, "preview", False)`: chế độ `geometry`, khóa combobox mode/thang màu, pick chỉ báo tọa độ.
- Nạp file trong `PreviewLoader(QThread)` (STEP tessellation có thể mất vài giây). Viewer hiện `set_loading(text)`: trên trang trống thì là nhãn + `QProgressBar` chạy vô hạn (`setRange(0, 0)`), nếu đã có mô hình thì hiện ở dòng pick.
- **Số thế hệ** chống kết quả cũ: mỗi lần danh sách file đổi thì `doc.preview_gen += 1`; loader mang `gen` của nó, slot bỏ qua nếu `gen != doc.preview_gen` hoặc cửa sổ đã đóng. Không cần hủy thread (QThread không hủy an toàn được).
- Giữ tham chiếu thread trong `self._threads` (set) tới khi `finished`, nếu không Python GC thu hồi `QThread` đang chạy → crash.
- Cache mesh theo `(path đã resolve, offset, units)`: loader chỉ **đọc** bản sao cache, trả về dict mới chứa đúng các entry đang dùng; slot thay cache trên thread chính → mesh của part đã bỏ ra được giải phóng, không cần khóa.
- Khi kết quả phân tích tới cho đúng các part đang xem trước, giữ camera (`same and was_preview`) để góc nhìn người dùng đã xoay không bị reset.
- Gọi nạp bằng `QTimer.singleShot(0, ...)` sau khi danh sách đổi: các handler khác (vd. `load_case` gán `self.case`) chạy xong trước.

### 7.9 Kiểu hiển thị (Display Style kiểu SolidWorks)

`QComboBox` có icon: `shaded`, `shaded_edges` (mặc định), `hlr` (ẩn nét khuất), `hlv` (nét khuất nét đứt), `wireframe`. Chỉ hai kiểu đầu giữ tô màu scalar.

| Kiểu | Bề mặt | Cạnh mô hình |
|---|---|---|
| Shaded | tô bóng (scalar) | không |
| Shaded with edges | tô bóng (scalar) | đen, kéo về phía camera |
| HLR | trắng, `lighting=False` (che cạnh khuất bằng depth buffer) | đen |
| HLV | như HLR | đen + cạnh khuất xám nét đứt vẽ xuyên mặt |
| Wireframe | `opacity=0` (**vẫn pick được**) | màu chữ, vẽ xuyên mặt |

"Cạnh mô hình" ≠ cạnh tam giác: STEP/IGES dùng cạnh B-rep chính xác; STL thì hàn đỉnh rồi lấy feature edges:

```python
welded = base.copy(deep=True); welded.clear_data()
welded = welded.clean(tolerance=1e-6, absolute=False)    # STL là tam giác rời: không hàn thì cạnh nào cũng là boundary
lines = welded.extract_feature_edges(feature_angle=40, boundary_edges=True, non_manifold_edges=True,
                                     feature_edges=True, manifold_edges=False)
```

Cache theo tên part (tính lại tốn thời gian với mesh lớn). Vẽ đường lên trên bề mặt trùng chỗ bằng **polygon offset** của mapper, không dùng renderer phụ:

```python
def front(actor, units):                      # units âm = kéo về phía camera trong depth buffer
    m = actor.mapper
    m.SetResolveCoincidentTopologyToPolygonOffset()
    m.SetRelativeCoincidentTopologyLineOffsetParameters(0.0, units)
front(visible, -30)       # cạnh thấy được: vừa đủ thắng mặt chứa nó
front(hidden, -1e6)       # cạnh khuất (HLV): thắng mọi mặt → vẽ xuyên
hidden.prop.SetLineStipplePattern(0xF0F0); hidden.prop.SetLineStippleRepeatFactor(2)   # nét đứt
```

Cùng kỹ thuật cho mặt tô màu chồng lên mặt part (vùng chọn ở tab Chỉnh sửa): `SetRelativeCoincidentTopologyPolygonOffsetParameters(-2, -60)`, `opacity=0.75`, `pickable=False`.

### 7.10 Đo khoảng cách

Bật nút *Đo* (checkable) → nút trái chọn điểm thứ nhất, rồi điểm thứ hai → thêm một `Measurement`. `Esc` hủy điểm đang chọn, nhấn lần nữa thì thoát chế độ đo (bắt `Esc` trong event filter của viewer, trả `True`).

1. **Điểm chính xác trên mặt**: point picker của pyvista chỉ trả đỉnh mesh gần nhất. Lấy tọa độ màn hình `picker.GetSelectionPoint()`, `DisplayToWorld` ở `z = 0` và `z = 1` thành một tia, rồi `vtkCellLocator.IntersectWithLine(..., cell)`. Locator dựng một lần trên `vtkAppendPolyData` của mọi part đã đặt vị trí, theo thứ tự `_placed`, nên `cellId` trả về cho biết part nào (cộng dồn `n_cells`). Locator này dùng chung với tâm xoay SpaceMouse; đặt `_locator = None` mỗi lần `redraw`.
2. **Bắt dính góc/cạnh** (`core/measure.py::EdgeSnap`, thuần NumPy): đổi `SNAP_PX = 12` px ra mm **tại độ sâu của điểm** (`WorldToDisplay` → dịch 12 px → `DisplayToWorld`). Góc (đầu cạnh, hoặc chỗ gấp > 30° dọc cạnh) ưu tiên hơn điểm trên cạnh; điểm trên cạnh = hình chiếu lên đoạn gần nhất. Đỉnh tessellation dọc cung tròn không phải góc, nên bấm gần cung thì rơi đúng lên cung. Giữ `Alt` = không bắt dính.
3. **Hệ tọa độ**: lưu điểm theo tọa độ part (`_to_part`), vẽ theo tọa độ view (`_to_view`), nên số đo giữ nguyên khi đổi part hiển thị hoặc các part được đặt cạnh nhau. Hai part ở chế độ lắp ghép thì lưu thêm điểm world (`frame="assembly"`).
4. **Luôn thấy được**: vẽ đường, điểm, nhãn trên **renderer lớp 1** dùng chung camera với renderer chính (`overlay.SetActiveCamera(main.GetActiveCamera())`), nên đo xuyên vách vẫn thấy. Nhãn dùng `vtkBillboardTextActor3D` (luôn quay về phía người xem, có nền màu accent), thêm sau đường để đường không đè lên chữ.
5. Xóa số đo khi hình học đổi (mở part khác, chỉnh sửa); giữ khi chỉ tô màu lại hoặc khi kết quả phân tích tới cho đúng part đang xem trước.

---

## 8. Điều khiển chuột/phím kiểu SolidWorks

### 8.1 Bảng thao tác

| Thao tác | Kết quả | Con trỏ |
|---|---|---|
| Kéo nút giữa | Xoay quanh **điểm trên bề mặt dưới con trỏ** (không có thì quanh tâm cảnh) | ClosedHand |
| `Ctrl` + kéo nút giữa | Pan | SizeAll |
| `Shift` + kéo nút giữa | Zoom (kéo lên = phóng to) | SizeVer |
| `Alt` + kéo nút giữa | Roll (theo góc con trỏ quanh tâm viewport) | Cross |
| Lăn wheel | Zoom **về phía con trỏ**, lăn về phía mình = phóng to (mặc định SolidWorks), ×1.2/nấc | — |
| Nhấp đúp nút giữa, `F` | Fit | — |
| `Z` / `Shift+Z` | Thu nhỏ / phóng to | — |
| Mũi tên | Xoay 15° quanh tâm cảnh; `Ctrl` = pan 40 px; `Alt` = roll 15° | — |
| `Ctrl+1…7` | Front, Back, Left, Right, Top, Bottom, Isometric (theo trục "lên" đang chọn, mục 8.5) | — |
| Nút trái | **Chỉ chọn** (pick, kéo widget, điểm đo), không bao giờ xoay camera | — |
| Nút trái trên view cube | Nhìn từ mặt/cạnh/góc đó, chuyển động mượt (mục 8.6) | PointingHand |

### 8.2 Toán camera (thuần NumPy, trục y màn hình hướng xuống)

Camera = `(pos, focal, up)`. Mọi thao tác là một hàm trả về bộ camera mới.

```python
def _unit(v): v = np.asarray(v, float); return v / (np.linalg.norm(v) or 1.0)

def _rotation(axis, deg):                                   # Rodrigues
    x, y, z = _unit(axis); a = np.radians(deg)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * k @ k

def basis(pos, focal, up):                                  # right, up thật, forward
    fwd = _unit(np.subtract(focal, pos)); right = _unit(np.cross(fwd, up))
    return right, np.cross(right, fwd), fwd

def orbit(pos, focal, up, pivot, yaw_deg, pitch_deg):       # mô hình đi theo chuột
    right, true_up, _ = basis(pos, focal, up)
    r = _rotation(true_up, -yaw_deg) @ _rotation(right, -pitch_deg)
    pivot = np.asarray(pivot, float)
    return pivot + r @ (pos - pivot), pivot + r @ (focal - pivot), r @ true_up

def pan(pos, focal, up, dx, dy, world_per_px):
    right, true_up, _ = basis(pos, focal, up)
    shift = (-dx * right + dy * true_up) * world_per_px
    return pos + shift, focal + shift, true_up

def zoom(pos, focal, up, factor, offset_px, world_per_px):  # giữ điểm dưới con trỏ đứng yên
    right, true_up, _ = basis(pos, focal, up)
    anchor = focal + (offset_px[0] * right - offset_px[1] * true_up) * world_per_px
    return anchor + (pos - anchor) / factor, anchor + (focal - anchor) / factor, true_up

def roll(pos, focal, up, deg):                              # xoay hình theo chiều kim đồng hồ
    _, true_up, fwd = basis(pos, focal, up)
    return pos, focal, _rotation(fwd, -deg) @ true_up
```

Đổi pixel → mm tại mặt phẳng focal:

```python
def _world_per_px(self):
    cam, h = self.pl.camera, max(self.widget.height(), 1)
    if cam.parallel_projection: return 2 * cam.parallel_scale / h
    pos, focal, _ = self._camera()
    return 2 * np.linalg.norm(focal - pos) * np.tan(np.radians(cam.view_angle) / 2) / h
```

Chiếu song song: zoom phải chia thêm `cam.parallel_scale /= factor` (dời camera không làm hình to ra).

### 8.3 Gắn vào VTK/Qt: event filter

Ý tưởng: **tắt hết điều khiển camera có sẵn của VTK**, rồi bắt sự kiện chuột/phím ở tầng Qt.

```python
class SolidWorksNavigation(QObject):
    def __init__(self, plotter, fit, parent=None):
        super().__init__(parent)
        self.pl, self.fit, self.widget = plotter, fit, plotter.interactor
        self._drag, self._last, self._pivot = None, QPointF(), np.zeros(3)
        plotter.enable_trackball_style()
        # Observer trên style THAY handler gốc => không còn xoay/pan/zoom khi kéo trái/phải/giữa.
        # Observer có sẵn của pyvista lại gọi handler gốc của nút trái => xóa trước.
        # Picking và widget mặt cắt nghe trên interactor (không phải style) nên vẫn chạy.
        plotter.iren.style.remove_observers()
        for b in ("Left", "Middle", "Right"):
            plotter.iren.style.add_observer(f"{b}ButtonPressEvent", lambda *_: None)
        self.widget.setFocusPolicy(Qt.StrongFocus)   # để nhận phím
        self.widget.installEventFilter(self)

    def _apply(self, pos, focal, up, render=True):
        cam = self.pl.camera
        cam.position, cam.focal_point, cam.up = tuple(pos), tuple(focal), tuple(up)
        self.pl.renderer.ResetCameraClippingRange()          # bắt buộc, nếu không mô hình bị cắt
        self.pl.renderer.UpdateLightsGeometryToFollowCamera() # đèn đi theo camera
        if render: self.pl.render()

    def _pivot_at(self, p):                                   # điểm bề mặt dưới con trỏ
        from vtkmodules.vtkRenderingCore import vtkCellPicker
        picker = vtkCellPicker(); picker.SetTolerance(0.001)
        dpr = self.widget.devicePixelRatioF()                 # HiDPI: Qt px logic -> px vật lý
        if picker.Pick(p.x() * dpr, (self.widget.height() - p.y() - 1) * dpr, 0, self.pl.renderer):
            return np.asarray(picker.GetPickPosition(), float)  # VTK: gốc y ở dưới => lật y
        b = np.asarray(self.pl.bounds, float); return (b[::2] + b[1::2]) / 2

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) and ev.button() == Qt.MiddleButton:
            self.widget.setFocus()
            if t == QEvent.MouseButtonDblClick: self._drag = None; self.fit()
            else: self._start_drag(ev)
            return True                                       # True = nuốt sự kiện, VTK không thấy
        if t == QEvent.MouseButtonRelease and ev.button() == Qt.MiddleButton:
            self._drag = None; self.widget.unsetCursor(); return True
        if t == QEvent.MouseMove and self._drag:
            self._move(ev.position()); return True
        if t == QEvent.Wheel:
            n = ev.angleDelta().y() / 120                     # 1 nấc = 120
            if n: self.zoom_by(1.2 ** -n, ev.position())      # lăn về phía mình (n<0) = phóng to
            return True
        if t == QEvent.KeyPress and self._key(ev.key(), ev.modifiers()): return True
        return False                                          # sự kiện khác (nút trái) đi tiếp

    def _start_drag(self, ev):
        m = ev.modifiers(); self._last = ev.position()
        if m & Qt.ControlModifier:   self._drag, cur = "pan", Qt.SizeAllCursor
        elif m & Qt.ShiftModifier:   self._drag, cur = "zoom", Qt.SizeVerCursor
        elif m & Qt.AltModifier:     self._drag, cur = "roll", Qt.CrossCursor
        else:                        self._drag, cur = "rotate", Qt.ClosedHandCursor; \
                                     self._pivot = self._pivot_at(self._last)   # pick 1 lần lúc bấm
        self.widget.setCursor(cur)

    def _move(self, p):
        dx, dy = p.x() - self._last.x(), p.y() - self._last.y()
        last, self._last = self._last, p
        if self._drag == "rotate": self._apply(*orbit(*self._camera(), self._pivot, dx * 0.4, dy * 0.4))
        elif self._drag == "pan":  self._apply(*pan(*self._camera(), dx, dy, self._world_per_px()))
        elif self._drag == "zoom": self.zoom_by(float(np.exp(-dy * 0.01)))
        else:                                                 # roll theo góc quanh tâm viewport
            a0, a1 = (np.degrees(np.arctan2(*self._offset(q)[::-1])) for q in (last, p))
            self._apply(*roll(*self._camera(), float((a1 - a0 + 180) % 360 - 180)))
```

Bản đầy đủ (phím mũi tên, `Ctrl+1..7`, `F`, `Z`): [navigation.py](../src/vulcan_plastic/ui/navigation.py), khoảng 240 dòng, copy nguyên sang dự án khác được, chỉ cần `plotter` của pyvistaqt và hàm `fit`.

Hằng số tinh chỉnh: `ROTATE_DEG_PER_PX = 0.4`, `DRAG_ZOOM_PER_PX = 0.01`, `WHEEL_ZOOM_STEP = 1.2`, `KEY_ROTATE_DEG = 15`, `KEY_PAN_PX = 40`.

View chuẩn: `Ctrl+1..7` tra tên view rồi tính theo quy ước trục "lên" (mục 8.5):

```python
VIEW_KEYS = {Qt.Key_1: "front", Qt.Key_2: "back", Qt.Key_3: "left", Qt.Key_4: "right",
             Qt.Key_5: "top", Qt.Key_6: "bottom", Qt.Key_7: "iso"}

def standard_view(self, key):
    vec, up = named_view(VIEW_KEYS[key], self.up_axis)
    self.pl.view_vector(vec, viewup=up); self.fit()
```

### 8.4 Bẫy đã gặp

| Bẫy | Hiện tượng | Cách xử lý |
|---|---|---|
| Không xóa observer có sẵn của pyvista | Kéo trái vẫn xoay camera | `style.remove_observers()` trước khi thêm observer rỗng |
| Thêm observer lên interactor thay vì style | Picking / widget mặt cắt chết | Chặn trên **style**, để interactor nguyên |
| Quên `devicePixelRatioF()` | Màn hình 150 % pick lệch, tâm xoay sai | Nhân tọa độ Qt với dpr |
| Quên lật trục y | Tâm xoay ở điểm đối xứng | `height - y - 1` |
| Không `ResetCameraClippingRange()` | Mô hình bị cắt mất khi zoom/xoay xa | Gọi sau mỗi lần đổi camera |
| Đèn đứng yên | Mặt sau tối khi xoay | `UpdateLightsGeometryToFollowCamera()` |
| Pick tâm xoay ở mỗi MouseMove | Giật, chậm với mesh lớn | Pick **một lần** lúc nhấn nút giữa |
| Widget không có focus | Phím tắt view không chạy | `StrongFocus` + `setFocus()` khi nhấn nút giữa; báo người dùng nhấp vào vùng 3D trước |
| Phím tắt toàn cục trùng `F`/`Z`/`Ctrl+1` | Action ăn mất phím của viewport | Không gán các phím đó cho QAction |
| Zoom bằng `camera.zoom()` / `SetDistance` | Không zoom về con trỏ; focal bị dời | Tự tính anchor như hàm `zoom` |
| Chiếu song song | Zoom không có tác dụng | Chỉnh `parallel_scale` |
| Nhiều event filter trên cùng widget VTK (navigation, view cube, viewer, workspace) | Một filter nuốt sự kiện filter khác cần | Filter cài **sau** chạy **trước**; mỗi filter chỉ trả `True` cho đúng sự kiện của nó (view cube: chỉ nút trái **trong ô cube**; workspace: luôn `False`) |

### 8.5 Quy ước trục "lên" (Z lên / Y lên)

CAD/slicer chia hai phe: Z lên (Fusion, Onshape, Rhino, slicer) và Y lên (SolidWorks). Gom vào một bảng, mọi view (nút, `Ctrl+1..7`, view cube, nhãn cube) đều suy ra từ đó:

```python
# up, hướng FRONT nhìn từ đâu (model -> camera)
UP_AXES = {"z": ((0, 0, 1), (0, -1, 0)), "y": ((0, 1, 0), (0, 0, 1))}

def convention(up_axis):                     # (up, front, right), right = up × front
    U, F = (np.asarray(v, float) for v in UP_AXES[up_axis]); return U, F, np.cross(U, F)

def view_faces(up_axis):                     # nhãn mặt cube -> (pháp tuyến, phải màn hình, lên màn hình)
    U, F, R = convention(up_axis)
    return {"FRONT": (F, R, U), "BACK": (-F, -R, U), "RIGHT": (R, -F, U), "LEFT": (-R, F, U),
            "TOP": (U, R, -F), "BOTTOM": (-U, R, F)}

def named_view(name, up_axis):
    U, F, R = convention(up_axis)
    if name == "iso": return _unit(F + R + U), U
    return view_toward({"front": F, "back": -F, "left": -R, "right": R, "top": U, "bottom": -U}[name], up_axis)

def view_toward(direction, up_axis):         # viewup khi nhìn từ `direction`
    U, F, _ = convention(up_axis); d = _unit(direction); c = d @ U
    if abs(c) > 0.99: return d, (-F if c > 0 else F)   # nhìn từ trên: cạnh front ở dưới
    return d, U
```

Lưu lựa chọn trong `QSettings("view_up")`, menu *Hiển thị › Trục hướng lên* (`QActionGroup` exclusive), áp dụng cho **mọi** cửa sổ 3D. Đừng gộp trục "lên" với dữ liệu nghiệp vụ (vd. hướng rút khuôn). Bản trước của Vulcan Plastic lấy hướng rút làm trục đứng, nên mỗi lần đổi hướng rút thì góc nhìn cũng đổi theo; bản mới tách hai thứ này ra.

### 8.6 View cube

Khối lập phương ở góc trên phải, xoay theo camera. 6 mặt + 12 cạnh + 8 góc = 26 hướng nhìn; hover tô cam; nhấp vào mặt đang nhìn thẳng thì xoay hình 90° theo chiều kim đồng hồ (như SolidWorks/Fusion).

**Vẽ bằng renderer VTK thứ hai ở lớp 1**, không dùng widget Qt chồng lên: cửa sổ OpenGL native sẽ che mọi widget Qt đặt trên nó.

```python
rw = plotter.ren_win
rw.SetNumberOfLayers(max(rw.GetNumberOfLayers(), 2))
self.ren = vtkRenderer(); self.ren.SetLayer(1); self.ren.InteractiveOff()
self.ren.GetActiveCamera().ParallelProjectionOn()
rw.AddRenderer(self.ren)
plotter.renderer.AddObserver("StartEvent", self._sync)   # trước mỗi frame: đặt viewport + đồng bộ hướng camera

def _sync(self, *_):
    w, h = self.pl.ren_win.GetSize(); dpr = self.widget.devicePixelRatioF()
    size = min(104 * dpr, 0.2 * min(w, h))                # cửa sổ lưới nhỏ thì cube nhỏ lại, không đè thanh màu
    x1, y1 = 1 - 6 * dpr / w, 1 - 6 * dpr / h
    self.ren.SetViewport(x1 - size / w, y1 - size / h, x1, y1)
    main = self.pl.renderer.GetActiveCamera(); cam = self.ren.GetActiveCamera()
    cam.SetFocalPoint(0, 0, 0); cam.SetPosition(*(-6 * np.asarray(main.GetDirectionOfProjection())))
    cam.SetViewUp(*main.GetViewUp()); cam.SetClippingRange(1, 12)
```

- **Lưới ô**: mỗi mặt của `[-1, 1]³` chia 3 × 3 quad theo dải cạnh `BAND = 0.3`; mỗi quad mang "vùng" là vector dấu (`(0,0,1)` = mặt, `(1,1,0)` = cạnh, `(1,1,1)` = góc). Màu từng ô qua cell array `rgb` (`SetColorModeToDirectScalars`); hover chỉ thay mảng màu.
- **Nhãn mặt**: `vtkVectorText` (chữ dạng mesh), co cho vừa ô giữa, đặt cách mặt 0.4 % để không z-fight. Đổi quy ước trục thì xóa và tạo lại nhãn theo `view_faces(up_axis)`.
- **Picking giải tích**, không dùng VTK picker: tia dưới con trỏ (`DisplayToWorld` ở z = 0 và 1 trong renderer cube) cắt hộp `[-1, 1]³` bằng phương pháp slab → `region_of(điểm)`. Hàm thuần NumPy, test được.
- **Event filter**: `MouseMove` không giữ nút thì hover + đổi con trỏ, trả `False`; nhấn trái **trong ô cube** thì nuốt (`True`) để không pick xuyên xuống mô hình; nhả trái trên cùng vùng thì gọi `on_view(direction, up)`.
- **Xoay 90°** khi đã nhìn thẳng mặt đó (lệch ≤ 1°): lấy trục chuẩn gần `view_up` hiện tại nhất mà vuông góc pháp tuyến mặt (`u`), up mới = `d × u`.
- Ẩn cube khi chụp hình báo cáo (mục 7.7).

### 8.7 Camera chuyển động mượt

Nút view, view cube, đổi trục "lên" đều đi qua `_go(set_target, animate)`: ghi trạng thái camera hiện tại, gọi `set_target()` (vd. `view_vector` + `reset_camera`) để VTK tính trạng thái đích, ghi lại, trả camera về đầu rồi chạy `QTimer` 15 ms trong `ANIM_MS = 350`.

```python
def interpolate(start, end, t):              # state = (pos, focal, up, parallel_scale)
    from scipy.spatial.transform import Rotation, Slerp
    (p0, f0, u0, s0), (p1, f1, u1, s1) = start, end
    R = Slerp([0, 1], Rotation.from_matrix([_frame(p0, f0, u0), _frame(p1, f1, u1)]))([t]).as_matrix()[0]
    d0, d1 = norm(p0 - f0), norm(p1 - f1)
    d = d0 * (d1 / d0) ** t                   # khoảng cách, scale: nội suy hình học → zoom đều mắt
    s = s0 * (s1 / s0) ** t
    focal = f0 + (f1 - f0) * t
    return focal + R[:, 2] * d, focal, R[:, 1], s   # _frame: cột = phải, lên, hướng về người xem

def ease(t): t = min(max(t, 0), 1); return t * t * (3 - 2 * t)   # smoothstep
```

- **Slerp quaternion** cho hướng nhìn, không nội suy tuyến tính `pos`/`up` (camera sẽ đi xuyên mô hình, `up` suy biến khi xoay 180°).
- Mỗi bước gọi `ResetCameraClippingRange` + `UpdateLightsGeometryToFollowCamera` như `_apply` ở mục 8.3.
- Người dùng bấm chuột, lăn wheel hoặc nhấn phím thì dừng animation tại chỗ (event filter của viewer, trả `False` để thao tác đó vẫn chạy).
- Đích trùng hiện tại (`allclose`) hoặc `animate=False` thì nhảy thẳng.

---

## 9. SpaceMouse 3Dconnexion

Dùng **3DxWare Navigation Library** (`TDxNavLib.dll`, cài cùng 3DxWare 10) qua `ctypes`, không đọc HID thô. Driver tự tính chuyển động, nên các thiết lập của profile trong 3Dconnexion Home (speed, reverse, dominant axis, zoom direction, tâm xoay) và nút cứng (Fit, view chuẩn, pie menu) chạy giống SolidWorks. App chỉ trả lời các câu hỏi của driver qua **property accessor**.

ABI (từ header navlib, đối chiếu wrapper .NET):
- `value_t = {int32 type; union ở offset 8, tối đa 16 double}`.
- Kiểu: `BOOL=1, LONG=2, FLOAT=3, DOUBLE=4, POINT=5, VECTOR=6, MATRIX=7, PLANE=10, BOX=11, FRUSTUM=12`.
- Ma trận row-major, vector hàng: các hàng là camera x, camera y, camera z (**hướng ra sau**), vị trí mắt. Thế giới tay phải, Y lên.
- `NlCreate(&handle, b"ProfileName", accessors[], n, &options)`, `NlWriteValue`, `NlReadValue`, `NlClose`.
- Callback: `CFUNCTYPE(c_int32, c_uint64 param, c_char_p name, POINTER(Value))`, trả 0 = OK, `0x80040000|code` (có dấu) = lỗi; `NO_DATA = code 120`.

Accessor tối thiểu:

| Property | Kiểu | Get | Set |
|---|---|---|---|
| `coordinateSystem`, `views.front` | MATRIX | identity | — |
| `model.unitsToMeters` | DOUBLE | 0.001 (mm) | — |
| `view.affine` | MATRIX | camera → ma trận | ma trận → camera |
| `view.perspective` | BOOL | `not parallel_projection` | — |
| `view.fov` | FLOAT | fov ngang (rad) | bỏ qua |
| `view.frustum` | FRUSTUM | `[-hw, hw, -hh, hh, near, far]` | — |
| `view.extents` | BOX | theo `parallel_scale` | đặt `parallel_scale` |
| `model.extents` | BOX | bbox cảnh | — |
| `pivot.position` | POINT | tâm xoay | lưu tâm xoay |
| `pivot.visible` | BOOL | — | hiện/ẩn cầu xanh ở tâm xoay |
| `hit.lookfrom`, `hit.direction` | POINT/VECTOR | — | lưu tia |
| `hit.lookat` | POINT | giao tia với bề mặt (`vtkCellLocator.IntersectWithLine`) | — |
| `pointer.position` | POINT | con trỏ → world (`DisplayToWorld`) | — |
| `transaction` | LONG | — | `0` = hết 1 frame → `render()` |
| `selection.empty`, `view.rotatable`, `pivot.user` | BOOL | True/True/False | — |

Chuyển đổi camera ↔ ma trận:

```python
def camera_matrix(pos, focal, up):
    back = _unit(pos - focal); right = _unit(np.cross(up, back))
    m = np.eye(4); m[0,:3], m[1,:3], m[2,:3], m[3,:3] = right, np.cross(back, right), back, pos
    return m

def camera_from_matrix(m, reference, fallback_distance):
    m = np.asarray(m, float).reshape(4, 4)
    pos, fwd, up = m[3,:3], -_unit(m[2,:3]), _unit(m[1,:3])
    d = float(np.dot(reference - pos, fwd)) if reference is not None else 0.0
    if not d > 1e-6: d = fallback_distance
    return pos, pos + fwd * d, up        # focal đặt ngang tâm xoay => chuột vẫn đúng tỉ lệ sau đó
```

Bẫy:
- **Giữ tham chiếu** tới callback `CFUNCTYPE`, bảng accessor và chuỗi tên (`self._keep`), nếu không GC thu hồi → driver gọi vào con trỏ chết → crash.
- **Không để exception đi qua callback** vào driver: bọc `try/except` và trả `INVALID_OPERATION`.
- Báo focus: `write_value("focus", BOOL, app.applicationState() == Qt.ApplicationActive)` và cập nhật theo `applicationStateChanged`, nếu không SpaceMouse điều khiển cả khi app ở nền.
- Trong `set view.affine` gọi `_apply(..., render=False)`; chỉ render khi `transaction == 0` → mượt, không render thừa.
- Không có DLL (máy không cài 3DxWare) thì `connected=False` và app vẫn chạy bình thường.
- Lần đầu: mở 3Dconnexion Home khi app đang active thì profile tên app xuất hiện để chỉnh.

---

## 10. Panel phụ

- **Bảng chỉ số** (`QTableWidget`): `NoEditTriggers`, `SelectRows`, alternate rows; cột giá trị căn phải; cột cuối `Stretch`, còn lại `ResizeToContents`; `Ctrl+C` copy dạng TSV để dán vào Excel.
- **Danh sách phát hiện**: hàng chip lọc mức độ (`QToolButton#chip` checkable, chữ `● P1  3`, màu theo mức độ) + combobox lọc part/trạng thái; `QSplitter(Vertical)` gồm bảng ở trên và `QTextBrowser` chi tiết ở dưới (HTML, `setOpenExternalLinks(True)`, nhớ `html.escape`). Chọn dòng → `Signal(object)` → cửa sổ chính đổi mode màu phù hợp + `show_marker`. Tên tab kèm số lượng và chấm `●` khi có P1.
- **Mặt cắt 2D**: `FigureCanvasQTAgg(Figure(tight_layout=True))` nhúng trong panel; slider 0–1000 ↔ spinbox giá trị mm đồng bộ hai chiều (block signals); `canvas.draw_idle()`; theme qua `style_axes`. Phát `plane_changed(axis, value, parts)` để viewport 3D vẽ mặt phẳng xem trước.
- **Hộp thoại**: `QDialog` + `QFormLayout` + `QDialogButtonBox`; danh sách có thể sắp xếp: `setDragDropMode(InternalMove)`.
- **Panel thao tác** (tab *Chỉnh sửa*, `EditPanel(QScrollArea)`): panel **chỉ thu tham số** và phát `op = Signal(str, dict)`, ví dụ `op.emit("rotate", {"axis": "z", "deg": 90})`. Cửa sổ chính gọi hàm thuần trong `core/edit.py`, ghi bản sao file vào `output/edits/` (không ghi đè file người dùng), đẩy snapshot `(danh sách file, case)` vào `Document.edit_undo` rồi nạp lại xem trước. Undo/redo là đổi danh sách file, không phải tính ngược phép biến đổi. Nhóm thao tác = `QFrame` có tiêu đề + tooltip giải thích; spinbox `setKeyboardTracking(False)`; panel nhận `set_state(parts, n_undo, n_redo, history)` để bật/tắt nút. Disable cả panel khi worker chạy.

---

## 11. Live link với SolidWorks

`QThread` poll mỗi 1.5 s: lấy part đang active, bỏ qua nếu đang sửa sketch, so khóa `(title, update_stamp)`; đổi thì đọc tessellation hiển thị (1 lệnh COM, không ghi file, **không rebuild**), tính nhanh (6 000 mẫu, tia ≤ 12 mm) rồi `Signal(snapshot)` → viewer `set_result(keep_camera=True)`. Có nút *Baseline* chụp trạng thái hiện tại để tô sai lệch so với nó. Dừng: cờ `_stop` kiểm tra mỗi 100 ms (`msleep(100)`), đóng app thì `stop(); wait(3000)`.

Mẫu "kết quả tối thiểu" (`LiveResult` có `parts()`, `case.pull_direction`) giúp viewer dùng chung cho cả phân tích đầy đủ lẫn live: viewer chỉ phụ thuộc interface, không phụ thuộc class cụ thể.

---

## 12. Test và đóng gói

### 12.1 Test toán camera không cần GPU

Chiếu điểm lên màn hình rồi kiểm tra tính chất:

```python
CAM = (np.array([0., 0., 10.]), np.zeros(3), np.array([0., 1., 0.]))
def screen(pt, cam):
    r, u, f = nav.basis(*cam); d = np.subtract(pt, cam[0])
    return np.array([d @ r, -(d @ u)]) / (d @ f)

def test_orbit_keeps_pivot_on_screen():
    pv = np.array([2., 1., .5])
    np.testing.assert_allclose(screen(pv, nav.orbit(*CAM, pv, 35, -25)), screen(pv, CAM), atol=1e-9)
def test_zoom_keeps_point_under_cursor():
    a = np.array([2., -1., 0.])                         # 200 px phải, 100 px dưới, 0.01 mm/px
    np.testing.assert_allclose(screen(a, nav.zoom(*CAM, 2.0, (200, 100), .01)), screen(a, CAM), atol=1e-9)
def test_orbit_model_follows_drag():
    assert screen((0, 0, 1), nav.orbit(*CAM, (0, 0, 0), 20, 0))[0] > 0   # kéo phải -> mô hình sang phải
def test_roll_is_clockwise():
    top = screen((0, 1, 0), nav.roll(*CAM, 90)); assert top[0] > 0
```

Tương tự cho navlib: test `camera_matrix` ↔ `camera_from_matrix` khứ hồi và `write`/`read` của `Value` (không cần DLL).

Các phần mới cũng tách hàm thuần để test không cần GPU:

| Hàm | Kiểm tra | Test |
|---|---|---|
| `interpolate`, `ease` | t = 0/1 trùng hai đầu; giữa front→right là 45° cùng khoảng cách; zoom 1→100 ở t = 0.5 là 10; roll 90° không dời camera | `test_navigation.py` |
| `named_view` | mọi view của cả hai quy ước: hướng nhìn ⟂ view up | `test_navigation.py` |
| `ray_box`, `region_of`, `click_view`, `cube_cells` | tia trúng đúng mặt/cạnh/góc; đủ 26 vùng; nhấp lại mặt đang nhìn → xoay 90°, up bị trôi vẫn bắt về trục; nhãn mặt đọc xuôi | `test_workspace.py` |
| `Workspace.cells`, `unique_names`, `load_preview` | vị trí ô theo bố trí và số pane; tên part trùng; cache mesh dùng lại và dọn entry thừa | `test_workspace.py` |
| `EdgeSnap`, `Measurement` | bắt góc trước cạnh, chiếu lên cạnh, cung tròn không có góc giả | `test_measure.py` |

### 12.2 PyInstaller

```python
for pkg in ("pyvista", "pyvistaqt", "vtkmodules", ...):     # collect_all: data + binary + hidden import
    d, b, h = collect_all(pkg); datas += d; binaries += b; hidden += h
datas += collect_data_files("myapp")                         # icons, i18n, ico
hidden += collect_submodules("myapp") + ["matplotlib.backends.backend_qtagg"]
excludes = ["tkinter", "PyQt5", "PyQt6", "PySide2", "IPython", "pytest"]   # tránh xung đột binding Qt
gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name="App", console=False, icon=ico)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="app-cli", console=True, icon=ico)
coll = COLLECT(gui, cli, a.binaries, a.datas, name="App")   # 2 exe dùng chung thư viện, 1 thư mục
```

Đường dẫn tài nguyên dùng `Path(__file__).parent / "icons"` (chạy được cả khi dev lẫn khi đóng gói, vì `collect_data_files` giữ nguyên cấu trúc package).

---

## 13. Checklist khi dựng phần mềm mới

1. Tạo `ui/theme.py` (bảng màu + QSS) và `ui/icons.py` + thư mục SVG `currentColor`; gọi `theme.apply` trước khi tạo widget.
2. i18n YAML + hàm `T`; không viết chuỗi giao diện trong code.
3. `MainWindow`: action dùng chung toolbar/menu/phím tắt, splitter 3 cột, card, status bar, `QSettings` lưu geometry/splitter/theme/ngôn ngữ/thư mục.
4. Mọi tác vụ > 0.2 s chạy qua `Worker(QThread)` với progress + xử lý lỗi; UI chỉ cập nhật ở slot.
5. Viewport: `QStackedWidget` (trang trống ↔ `QtInteractor`), đặt `name=` cho actor, giữ camera khi vẽ lại, `pickable=False` cho actor phụ.
6. Copy [navigation.py](../src/vulcan_plastic/ui/navigation.py) (+ [navlib.py](../src/vulcan_plastic/ui/navlib.py) nếu cần SpaceMouse); nối `fit`, `model_extents`, `hit`.
7. Chỉ nút trái dùng cho chọn/pick/widget; nút giữa + wheel cho camera; không gán `F`, `Z`, mũi tên, `Ctrl+1..7` cho action toàn cục.
8. Test toán camera bằng phép chiếu (mục 12.1) trước khi thử bằng tay.
9. `closeEvent`: dừng thread, lưu layout, `plotter.close()` cho **mọi** viewer, đóng SpaceMouse.
10. Đóng gói PyInstaller `collect_all` cho pyvista/vtk; thử exe trên máy sạch (không có Python).
11. Splash hiện trước mọi import nặng (mục 2.5); `main()` chỉ gọi `splash.run`.
12. Mở file → xem trước hình học ngay trên thread nền với số thế hệ; phân tích nặng chỉ chạy khi người dùng bấm (mục 7.8).
13. Nhiều cửa sổ: một bộ panel + state theo `Document`, cờ `_loading` khi nạp state, **không reparent widget VTK** (mục 2.6).
14. Quy ước trục "lên" một chỗ (`UP_AXES`) cho nút view, phím tắt, view cube (mục 8.5); view cube là renderer lớp 1 (mục 8.6); chuyển view bằng slerp (mục 8.7).
15. Đường/nhãn phải luôn thấy (số đo) đặt trên renderer lớp 1 dùng chung camera; cạnh chồng lên mặt thì dùng polygon offset (mục 7.9, 7.10).

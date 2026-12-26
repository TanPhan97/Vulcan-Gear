# CLAUDE.md — Vulcan Gear

Trả lời tiếng Việt; code/comment/commit tiếng Anh. Việc còn lại: `docs/ROADMAP.md`. Khung app (window, backup, theme, nav)
lấy từ Vulcan-Promap; module dùng chung (`backup.py`, `backup_api.py`, `fileio.py`, `localweb.py`, `webwindow.py`,
`frontend/src/backup/`, `i18n/backup.ts`; `spacemouse.py` + `nav/spacemouse.ts` với Instruct và Studio (Studio chỉ có file `.py`), chỉ khác `PROFILE`; `updater.py`) sửa thì sửa mọi bản sao.

## Lệnh
- Chạy: `VulcanGear.bat [/build|/debug]`; dev: `uv run vulcan-gear serve` (cổng 8769), desktop dùng cổng 47691.
- Test: `uv run pytest` (~45 s; chạy song song từng file còn ~25 s); `cd frontend; npx vitest run` (từ PowerShell); `uv run ruff check .`
- Test với SOLIDWORKS thật (~5 phút, mở và đóng tài liệu của chính nó): `uv run pytest -m solidworks`. Người dùng đang mở
  SOLIDWORKS → tự chạy một `SLDWORKS.exe` riêng và đặt `VGEAR_SW_PID=<pid>`: mọi kết nối của app chỉ tới tiến trình đó. Đóng bằng
  `ExitApp`, **không kill**: SOLIDWORKS của người dùng crash một giây sau khi phiên thử bị kill (26/12/2026).
- Add-in Task Pane: `addin\build.ps1` (csc của Windows, cần SOLIDWORKS); MCP: `vulcan-gear mcp`
- Đổi `design.py`/`tooth.py`: chạy lại `uv run python tools/make_test_designs.py` (fixture của preview).
- Tìm crash: `uv run python tools/fuzz.py [giây] [seed đầu]` (thông số ngẫu nhiên qua mọi phép tính và file xuất, nhiều nhân).
- Đóng gói: `packaging\build_exe.ps1 [-NoInstaller]`; phát hành: `publish.ps1 -App gear -Notes "…"` trong kho `vulcan-releases` (clone cạnh `Vulcan-Gear/`), chỉ khi người dùng yêu cầu

## Cấu trúc (`backend/src/vulcan_gear/`)
| File | Việc |
|---|---|
| `model.py` | `Project`/`GearSpec` (pydantic), giới hạn, bảng then |
| `curves.py`, `tooth.py`, `shapes.py` | Line/Arc/Spline; rãnh răng; lỗ trục |
| `gear.py`, `bevel.py`, `throat.py` | Một bánh trụ / vành / thanh răng / trục vít; bánh côn (thẳng, xoắn); bánh vít ôm |
| `drives.py` | Pulley, đĩa xích, cần dẫn (con của `Gear`, thêm `discs`/`relief`); vòng dây `Band`; bảng `BELTS`, `CHAINS` |
| `loops.py` | Biên dạng thật của dây đai (răng, khe hở `PLAY`) và xích (các lớp `chain_layers`) cho preview và SOLIDWORKS; răng/mắt rời, đường dẫn, vị trí theo góc quay (`guide`, `leaders`, `motion`) |
| `measured.py` | Số đo của bánh đã gia công → độ dư bề mặt, tỉ lệ, khe hở còn lại (giải lặp, vì đo qua con lăn không tuyến tính) |
| `accuracy.py`, `strength.py` | Cấp chính xác; kiểm bền, vật liệu, module nhỏ nhất |
| `design.py` | `design(project, detail)`: cả bộ, vị trí, kiểm tra (`ISSUES`), `to_dict` cho UI |
| `drawing.py` | Bản vẽ 2D (`sheet`) → DXF (`write_dxf`), SVG (`to_svg`) |
| `omml.py`, `report.py` | Cây công thức: tính, công thức Word (OMML), MathML; thuyết minh DOCX |
| `handbook.py`, `figures.py` | Sổ tay (19 chương EN/VI, dùng lại các phần của `Report`), hình giải thích; `SOURCES` = tiêu chuẩn + link |
| `datasheet.py`, `preview.py`, `export.py`, `words.py` | XLSX/PDF; HTML xem trước; ghi file; từ EN/VI của file xuất |
| `sw_link.py` | Tìm/khởi động/kết nối SOLIDWORKS, lỗi COM → `SolidWorksError` |
| `sw_build.py` | Dựng part, assembly, mate; lưu file |
| `addin.py` + `addin/VulcanGearAddin.cs` | Bảng trong Task Pane: đăng ký, nạp vào SOLIDWORKS (`attach`) |
| `mcp_server.py`, `updater.py` | 12 công cụ MCP trên file `.vgear`; tự cập nhật từ `vulcan-releases` |
| `spacemouse.py`, `desktop.py` | 3DxWare navlib; cửa sổ, mở file từ double-click (`app.startup`) |
| `jobs.py`, `app.py`, `store.py` | Một job dựng tại một thời điểm; API; file `.vgear` |

- Hệ toạ độ: trục = Z, mặt trước z = 0, rãnh răng 0 nằm trên +Y; thanh răng dọc X, đường chuẩn y = 0. Bánh 1 ở gốc;
  bánh 2 ở (+a, 0), vành ở (−a, 0), thanh răng ở (0, −a). `twist` rad/mm, > 0 = xoắn phải.
- Pulley 2 và đĩa xích 2 ở (+a, 0); then hoa cả hai trên trục Z; cần dẫn nằm dưới các bánh. `Gear.reach`/`length` là kích thước cả vành chặn, chốt.
- `band.ts` vẽ dây đai/xích và phải khớp `drives.Band` (`band.test.ts`); index 0 trong `hidden` = dây.
- Lỗi và cảnh báo là template tiếng Anh + `vars`; bản dịch ở `frontend/src/i18n/server.ts` (vitest so với file `.py`).
- Preview 3D: `meshes.ts` (cache + pool `meshWorker.ts`) → `gearMesh.ts`; giới hạn 600 000 tam giác/bánh, 2,4 triệu/bộ;
  `picking.ts` thay raycast của three.js. `motion.ts`: vị trí khi quay. Nội dung file xem trước là HTML từ server: mọi chữ
  phải qua `escape`.
- Video: `viewer.film()` mượn renderer của khung 3D (khi đó `render`/`resize` không làm gì) và **phải gọi `end()`**; `video.ts` mã hoá từng hình (mediabunny
  → MP4, gifenc → GIF), `VideoDialog.tsx` xem trước. Thử H.264 bằng playwright với `channel="msedge"`; Chromium đi kèm không có.
- Thuyết minh tính lại từng công thức từ chính cây công thức; test so kết quả với `design.py`. Đổi công thức → sửa cả hai.
- Sổ tay: số trong ví dụ lấy từ `SAMPLES` qua `design()`, `mismatches` phải rỗng; ấn bản ISO kiểm lại thì sửa `CHECKED`. `Report.pieces()` tự đặt chỉ số
  dưới cho ký hiệu trong văn bản (da1, σHlim). Giao diện: `Handbook.tsx`, nút sách ở mỗi thẻ mở đúng chương.
- Thuật ngữ VI: puli, dây đai, dây xích, đĩa xích, trục vít, bánh vít, vành răng, bánh hành tinh, dịch chỉnh, khe hở cạnh răng, moay-ơ. EN: chính tả Anh (centre, colour).
- `Gear.teeth_loop` có cache, không sửa list trả về.
- Biên dạng phải kín: hở 14 µm (z = 12) làm SOLIDWORKS không cắt được. `test_the_cut_has_no_gap…` quét z 5–40.
- `Belt.width` là bề rộng góc nhọn ở vòng đỉnh (GT2: gồm cả hai cung bo). Đổi `BELTS`/`PLAY` → `test_loops.py` kiểm răng đai
  không cắn vào pulley.
- Part/assembly mang property `Vulcan Gear project` (JSON cả dự án); `read_project` đọc lại và nối `links`.

## Dây đai/xích chạy theo bánh: tuỳ chọn `Order.moving`, mặc định tắt (`build_moving_loop`, `move_loop`, lớp `Follower` trong `.cs`)
- Assembly con "… - Belt/Chain" gồm chain component pattern (`CreateDefinition(112)`); chỉ phần tử đầu được đặt chỗ rồi rebuild
  assembly con. Python và C# tính vị trí giống nhau: đổi `leaders`/`motion`/`ASIDE` → sửa cả hai, dựng lại DLL.
- Pattern đo bước theo dây cung → đường dẫn vẽ với bán kính dây cung (`guide`). Mỗi phần tử bám đường dẫn bằng hai điểm;
  một điểm + `AlignMethod=1` thì pattern sụp sau vài lần rebuild. Pattern đặt phần tử nằm ngửa → `Group1FlipPlane`.
- Khi một điểm bám vừa qua cuối cung, SOLIDWORKS xoay răng 180° (vị trí vẫn đúng): phải kiểm **cả hướng**, tránh bằng `ASIDE`.
- `GetComponents` không theo thứ tự tạo → lấy số instance nhỏ nhất. Trong assembly `FeatureByPositionReverse(0)` không phải feature mới nhất.
- Vẽ lại bằng `IModelView.GraphicsRedraw(null)`; `GraphicsRedraw2` hoặc rebuild assembly cha làm đứt thao tác kéo chuột.
- `CommandInProgress = True`: gọi COM từ ngoài nhanh hơn ~40 lần; phải trả về `False`.
- Kiểm giao thoa đôi khi báo thể tích cả đĩa xích khi con lăn chỉ chạm → test bỏ qua phần lớn hơn mắt xích.

## Add-in và MCP
- **Timer của add-in chỉ đặt cờ; mọi lời gọi SOLIDWORKS nằm trong `OnIdleNotify`** (timer chạy cả giữa lúc đang mở/đóng tài liệu).
  Không dùng component của tài liệu không còn ở phía trước. SOLIDWORKS chỉ báo rảnh sau một message → `PostMessage` khi quay thử.
- SOLIDWORKS bỏ qua add-in chỉ đăng ký ở HKCU (đã thử) → bộ cài ghi HKLM khi cài cho mọi người dùng, còn lại app gọi `LoadAddIn`
  (0 = đã nạp, 2 = có sẵn; `GetAddInObject` luôn trả None).
- Bảng đọc lại mỗi 1 s, không dùng event tài liệu của SOLIDWORKS: event đến trước khi property được ghi và cả lúc tài liệu đang đóng.
- Sửa `.cs` → tăng `AssemblyFileVersion` (bộ cài giữ file cùng version vì SOLIDWORKS có thể đang mở nó), không đổi `AssemblyVersion`.
  Bộ cài loại DLL này khỏi `CloseApplications`, nếu không bản cập nhật tự động sẽ đóng SOLIDWORKS của người dùng.
- mcp ≥ 2 giấu nội dung exception thường → ném `ToolError` (decorator `tool`).
- `tests/conftest.py` trỏ `addin.DLL` vào file không có: test không được nạp add-in vào SOLIDWORKS thật.

## Bài học API SOLIDWORKS 2026 (major 34; năm = major + 1992)
- pywin32 late-bound tự gọi method không tham số khi đọc thuộc tính → dùng `val(obj, "Name")`.
- `InsertCutSwept5`: Alignment phải `False`, nếu không góc xoắn được lưu nhưng răng vẫn thẳng. Dấu của góc bị bỏ qua →
  truyền `abs` rồi đặt `D1ReverseTwistDir` qua `ModifyDefinition`.
- Extrude/cut theo hướng xiên: chọn **segment** `Line1@<sketch>` (`EXTSKETCHSEGMENT`, mark 16), chọn cả sketch bị bỏ qua;
  chiều sâu đo dọc theo đường đó.
- Thể tích không phát hiện sai chiều xoắn → `lead_ok` kiểm tra đỉnh ở mặt xa trước khi pattern.
- Mate nằm trong MateGroup (subfeature). Rack-pinion mate chỉ tạo được bằng `CreateMateData(13)` + `CreateMate`.
  Gear mate của vành răng cần flip.
- DragOperator không kéo theo gear mate; test quay bằng angle mate tạm + `EditRebuild3`.
- Giữ tham chiếu `InterferenceDetectionManager` khi đọc kết quả; bỏ nó sớm nhiều khả năng đã làm crash `sldapiu.dll`.
- Chỉ tạo tài liệu mới, không ghi đè, chỉ đóng tài liệu do mình tạo.
- `Quiet` trong `sw_build.py`: `CommandInProgress`, `EnableFeatureTree=False`, `EnableGraphicsUpdate=False` khi dựng; **phải bật lại
  trong mọi trường hợp**, nếu không cửa sổ SOLIDWORKS của người dùng đứng hình.
- Vát mép: duyệt cạnh tròn của body (`CircleParams`) + `InsertFeatureChamfer(4, 1, …)`. Chữ V: cắt xoắn nửa bề rộng +
  `InsertMirrorFeature2`. Trục vít: `InsertCutSwept5`. Bánh côn: `InsertCutBlend` profile + sketch điểm, mark 1.
- Côn xoắn và bánh vít ôm: `InsertCutBlend` qua nhiều profile (mark 1), mọi profile cùng số đoạn. Mặt phẳng của côn xoắn vuông góc
  với một đường 3D sketch hướng về đỉnh côn (`pointer`). Màu part: `MaterialPropertyValues` (9 số).
- Mặt phẳng: `InsertRefPlane(8[+256 đảo], khoảng cách, …)`. `ModelToSketchTransform` dùng vector hàng.
- Chiều của gear mate chỉ biết chắc bằng cách quay thử (`_try_turn`).
- DXF → DWG: `GetImportFileData` + `LoadFile4(path, "", data, err)` + `SaveAs`. File nhập có thêm sheet theo template của
  người dùng; tuỳ chọn mặc định làm hình to gấp 100 lần và đổi font → `dxf_to_dwg` đổi tạm tuỳ chọn xuất rồi trả lại.
  Kích thước DXF nhập vào bị sai hệ số → bản `for_dwg` tách thành nét + chữ; layer đặt tên `GEAR_…` để không lấy màu của template.

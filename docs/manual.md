# Hướng dẫn sử dụng Vulcan Gear

Phiên bản 0.9.1, cập nhật 02/01/2027.

## Phần mềm này làm gì

Vulcan Gear thiết kế bánh răng và các chi tiết truyền động có răng: bạn nhập thông số, xem ngay hình 3D và kết quả tính, rồi dựng thành part và assembly gốc trong SOLIDWORKS.

- **Đầu vào:** số răng, module, bề rộng, lỗ trục, tải. Mỗi thiết kế nằm trong một file `.vgear`.
- **Đầu ra:** part và assembly SOLIDWORKS, STEP, bản vẽ DXF và DWG, STL để in 3D, bảng thông số Excel và PDF, thuyết minh Word, ảnh PNG, video MP4 và GIF.
- **Loại thiết kế:** cặp ngoài, ăn khớp trong, thanh răng, bánh đơn, hành tinh, hệ tới 24 bánh, trục vít, bánh răng côn, đai răng, xích con lăn, then hoa.
- **Không dùng khi:** cần vẽ vỏ hộp, ổ lăn, trục bậc; cần bánh răng hypoid hay biên dạng không phải thân khai; cần hồ sơ kiểm bền chính thức cho chi tiết liên quan tới an toàn.

> **Cảnh báo:** Phần kiểm bền là ước lượng theo ISO 6336, không thay cho kỹ sư kiểm tra. Chưa có bánh răng nào do phần mềm tạo ra được in hoặc gia công rồi đo lại để đối chiếu. Trước khi chế tạo chi tiết chịu tải, hãy nhờ người có chuyên môn kiểm lại và làm mẫu thử.

## Cài đặt và mở lần đầu

| Việc | Cách làm |
|---|---|
| Tải bộ cài | File `VulcanGear-Setup-0.9.1.exe` tại [trang phát hành](https://github.com/TanPhan97/vulcan-releases/releases) |
| Chọn kiểu cài | **Chỉ cài cho tôi**: không cần quyền quản trị, nằm trong `%LOCALAPPDATA%\Programs\Vulcan Gear`. **Cài cho mọi người dùng**: nằm trong `Program Files\Vulcan Gear` |
| Tuỳ chọn khi cài | Lối tắt trên Desktop; mở file `.vgear` bằng cách bấm đúp |
| Mở phần mềm | Start menu, lối tắt trên Desktop, hoặc bấm đúp file `.vgear` |
| Đổi ngôn ngữ, màu nền | **Tệp** (File) > **Cài đặt…** (Settings…): **Ngôn ngữ** (Language) Tiếng Việt hoặc English; **Giao diện** (Theme) **Tối** (Dark) hoặc **Sáng** (Light) |
| Cập nhật | Phần mềm tự kiểm tra bản mới khi mở, tải về, rồi hỏi có cài khi bạn đóng phần mềm hay không |

Yêu cầu: Windows 10 trở lên, WebView2 (Windows 11 có sẵn).

SOLIDWORKS 2026 trở lên chỉ cần cho ba việc: dựng part và assembly, lưu DWG, mở lại thiết kế từ file SOLIDWORKS. Mọi việc khác chạy được trên máy không có SOLIDWORKS.

## Màn hình chính

![Cửa sổ chính của Vulcan Gear với cặp bánh răng của Bài 1](manual/man_hinh_chinh.png)

| Vùng | Dùng để làm gì |
|---|---|
| Thanh menu (trên cùng) | Bốn menu **Tệp**, **Sửa** (Edit), **Hiển thị** (View), **Trợ giúp** (Help). Tên file nằm ở giữa, dấu chấm sau tên nghĩa là chưa lưu |
| Thanh công cụ | Tạo mới, mở, lưu, hoàn tác, làm lại, **Dựng trong SOLIDWORKS**, **Bản vẽ**, **Thuyết minh Word**, **Bảng thông số**, **Sổ tay** |
| Cột trái | Chọn loại bánh răng và nhập số. Nút quyển sách **Đọc trong sổ tay** (Read about it in the handbook) ở góc mỗi khung mở đúng chương trong sổ tay |
| Khung 3D | Xem, quay, đo, cắt, tách rời. Khối lập phương ở góc trên bên phải đổi hướng nhìn |
| Hai hàng nút dưới khung 3D | Hướng nhìn, kiểu hiển thị, ảnh, video, quay bánh răng, đo, mặt cắt, tách rời, ẩn và hiện |
| Cột phải | Cảnh báo ở trên cùng, rồi tới độ bền, cặp ăn khớp, kích thước, số đo kiểm |
| Thanh trạng thái (dưới cùng) | Việc vừa làm, đường dẫn file, tình trạng SOLIDWORKS |

Ô có chữ nghiêng và ghi "tự tính" là ô phần mềm tự điền. Gõ số vào để tự quyết định; bấm mũi tên vòng để **Về giá trị tự tính** (Back to the calculated value).

## Bài thực hành

Ba bài dưới đây đã được chạy thật trên bản 0.9.0. Riêng bước dựng trong SOLIDWORKS ở Bài 3 được mô tả theo phần mềm, không chạy lại khi viết tài liệu này.

### Bài 1: Cặp bánh răng thẳng, tỉ số 3, xuất bản vẽ và STL

**Mục tiêu:** cặp bánh răng module 1.5, 18 và 54 răng, trục động cơ chữ D Ø8, trục ra Ø12 có then. **Cần có:** chỉ Vulcan Gear.

1. Bấm **Tạo mới** (New). Loại **Cặp ngoài** (External pair) được chọn sẵn.
2. Ở **Tên** (Name) gõ `Cap banh rang m1.5`. Tên này dùng để đặt tên file xuất ra.
3. Khung **Thông số răng** (Tooth system): **Module pháp** (Normal module) `1.5`, **Khe hở cạnh răng** (Backlash) `0.1`. Giữ **Góc áp lực** (Pressure angle) 20.
4. Thử một số xấu để biết cảnh báo: thẻ **Bánh 1 (chủ động)**, **Số răng** (Teeth) `12`. Cột phải báo đỉnh răng bánh kia chạm góc lượn chân răng và **Cắt chân răng**, kèm gợi ý dùng hệ số dịch chỉnh từ 0.3. Đặt **Hệ số dịch chỉnh x** (Profile shift x) `0.3` thì cảnh báo mất.
5. Trả lại **Hệ số dịch chỉnh x** `0` và đặt **Số răng** `18`, **Bề rộng răng** (Face width) `12`.
6. Mục **Lỗ trục** (Bore): **Kiểu** (Shape) chọn **Trục chữ D** (D shaft), **Đường kính lỗ trục** (Bore diameter) `8`. Phần mềm tự điền **Mặt phẳng tới thành đối diện** là 7.2 mm.
7. Chuyển sang thẻ **Bánh 2**: **Số răng** `54`, **Bề rộng răng** `12`, **Kiểu** chọn **Rãnh then** (Keyway), **Đường kính lỗ trục** `12`. Then rộng 4, rãnh sâu 1.8 mm được lấy theo DIN 6885.
8. Nhấn **Ctrl+S**, chọn chỗ lưu file `.vgear`.
9. Nhấn **Ctrl+D**. Trong hộp **Bản vẽ** (Drawing) xem trước rồi bấm **Lưu DXF…** (Save DXF…).
10. Vào **Tệp** > **Bánh 2 dạng STL (in 3D)…** để lưu bánh đang chọn cho máy in 3D.

**Kết quả phải thấy:**

| Thông số | Bánh 1 | Bánh 2 |
|---|---|---|
| Đường kính vòng đỉnh | 30.000 mm | 84.000 mm |
| Đường kính vòng chân | 23.250 mm | 77.250 mm |
| Khoảng pháp tuyến chung Wk | 6.9735 mm (đo qua 2 răng) | 25.4425 mm (đo qua 6 răng) |

Khoảng cách trục 54.000 mm, tỉ số truyền 3.000, hệ số trùng khớp 1.649, **Kiểm tra** (Check) báo **Không có vấn đề** (No problems found).

![Hộp bản vẽ với hình chiếu, kích thước và bảng thông số](manual/ban_ve.png)

### Bài 2: Kiểm bền và chọn vật liệu

**Mục tiêu:** xem cặp của Bài 1 có chịu được 8 N·m ở 1500 vòng/phút không. **Cần có:** file `.vgear` của Bài 1.

1. Mở file, kéo cột trái xuống và mở khung **Tải và độ bền** (Load and strength).
2. Tích **Kiểm tra độ bền (ISO 6336)**. Nhập **Mô men trên bánh 1** (Torque on gear 1) `8`, **Tốc độ bánh 1** (Speed of gear 1) `1500`. Giữ các ô còn lại.
3. Cột phải hiện **Không đạt** (Not sufficient). Với thép C45 nhiệt luyện, hệ số an toàn tiếp xúc SH chỉ 0.46 và 0.54 trong khi cần từ 1.
4. Bấm **Tìm module nhỏ nhất đạt** (Find the smallest module). Phần mềm đổi module thành 4 mm; khoảng cách trục lên 144 mm, quá to so với nhu cầu. Nhấn **Ctrl+Z** để trả lại.
5. Đổi vật liệu thay vì đổi cỡ: ở cả hai thẻ bánh, chọn **Vật liệu** (Material) là **Thép 16MnCr5 thấm cacbon tôi cứng**. Kết quả thành **Đạt** (Sufficient), SH 1.26 và 1.46.
6. Tăng **Bề rộng răng** của cả hai bánh lên `15` để có thêm dự trữ.
7. Nhấn **Ctrl+R**, xem thuyết minh rồi bấm **Lưu Word…** (Save Word…). Nhấn **Ctrl+E**, bấm **Lưu Excel…** (Save Excel…).

**Kết quả phải thấy:** σH 1048.7 MPa, SH 1.40 và 1.63; σF 216.6 và 200.4 MPa, SF 3.71 và 4.10; **Đạt**.

![Kết quả kiểm bền sau khi đổi vật liệu và bề rộng](manual/kiem_ben.png)

### Bài 3: Bộ hành tinh tỉ số 5 và dựng trong SOLIDWORKS

**Mục tiêu:** hộp giảm tốc hành tinh 1:5, vành đứng yên, lấy lực ra ở cần dẫn. **Cần có:** SOLIDWORKS 2026 trở lên nếu muốn làm bước 7 và 8.

1. Bấm **Tạo mới**, chọn loại **Hành tinh** (Planetary set).
2. Thẻ **Mặt trời** (Sun): **Số răng** `18`. Thẻ **Hành tinh** (Planet): **Số răng** `27`. Vành tự thành 72 răng.
3. Thử **Số bánh hành tinh** (Number of planets) `4`: phần mềm báo 4 bánh không chia đều được. Đặt lại `3`.
4. Tích **Kèm cần dẫn** (Include the carrier). Có thêm thẻ **Cần dẫn** (Carrier).
5. Kéo thanh **Tách rời các bánh** (Explode) dưới khung 3D để nhìn từng chi tiết, rồi kéo về 0. Nhấn **Space** để xem bộ truyền quay.
6. Nhấn **Ctrl+S** để lưu. Nên lưu trước khi dựng, vì dự án nhớ các file đã dựng để lần sau cập nhật được.
7. Nhấn **Ctrl+B**. Chọn thư mục ở **Lưu vào thư mục** (Save in folder), để tích **Cụm lắp đúng vị trí ăn khớp, có mate để quay được**.
8. Bấm **Dựng** (Create). SOLIDWORKS tự mở nếu chưa chạy, mất khoảng một phút. Trong lúc dựng đừng thao tác trong SOLIDWORKS.
9. Muốn có video: **Tệp** > **Lưu video bộ truyền đang quay (MP4, GIF)…**, giữ mặc định 10 giây, bấm **Lưu MP4…**.

**Kết quả phải thấy:** tỉ số truyền tổng 5.0000, khoảng cách trục 22.7868 mm, **Không có vấn đề**. Sau khi dựng, hộp thông báo ghi thể tích từng part và độ lệch so với tính toán.

![Bộ hành tinh có cần dẫn, đang tách rời](manual/hanh_tinh.png)

![Hộp thoại dựng trong SOLIDWORKS](manual/dung_solidworks.png)

## Toàn bộ chức năng

### Menu Tệp

| Chức năng | Phím | Cách dùng |
|---|---|---|
| **Tạo mới** (New) | Ctrl+N | Thiết kế mới với số mặc định; hỏi lưu nếu còn thay đổi |
| **Mở…** (Open…) | Ctrl+O | Mở file `.vgear` |
| **Mở từ SOLIDWORKS** (Open from SOLIDWORKS) | | Lấy lại thiết kế từ part hoặc assembly do Vulcan Gear dựng, đang mở trong SOLIDWORKS |
| **Lưu** (Save) | Ctrl+S | Lưu file |
| **Lưu thành…** (Save As…) | Ctrl+Shift+S | Lưu thành file khác |
| **Khôi phục từ backup…** (Restore from backup…) | | Xem và mở phiên bản cũ của file |
| Danh sách file gần đây | | Tối đa 8 file, bấm để mở |
| **Dựng trong SOLIDWORKS…** (Create in SOLIDWORKS…) | Ctrl+B | Bị mờ khi còn lỗi: **Hãy sửa các lỗi trước** |
| **Bản vẽ (DXF, DWG)…** (Drawing) | Ctrl+D | Xem trước và lưu bản vẽ |
| **Thuyết minh tính toán (Word)…** (Calculation report) | Ctrl+R | 10 mục, có công thức và số thay vào |
| **Bảng thông số (Excel, PDF)…** (Data sheet) | Ctrl+E | Toàn bộ kết quả thành bảng; bấm **Lưu Excel…** hoặc **Lưu PDF…** |
| **Lưu khung 3D thành ảnh (PNG)…** | | Chụp đúng hình đang thấy |
| **Lưu video bộ truyền đang quay (MP4, GIF)…** | | Xem mục Video bên dưới |
| **… dạng STL (in 3D)…** (tên bánh đang chọn đứng đầu) | | Lưu bánh đang chọn. Chọn bánh bằng thẻ bên trái hoặc bấm vào nó trong khung 3D |
| **Cài đặt…** (Settings…) | Ctrl+, | Ngôn ngữ, giao diện, bảng trong SOLIDWORKS, tự lưu |
| **Thoát** (Exit) | Alt+F4 | Đóng phần mềm |

### Menu Sửa, Hiển thị, Trợ giúp

| Chức năng | Phím | Cách dùng |
|---|---|---|
| **Hoàn tác** (Undo), **Làm lại** (Redo) | Ctrl+Z, Ctrl+Y | Nhớ 200 bước |
| **Vừa khung** (Fit) | F | Đưa cả bộ vào giữa khung |
| **Trước**, **Sau**, **Trái**, **Phải**, **Trên**, **Dưới**, **Isometric** | Ctrl+1 tới Ctrl+7 | Hướng nhìn chuẩn |
| **Phối cảnh** (Perspective) | P | Đổi giữa phối cảnh và trực giao |
| **Bề mặt + cạnh**, **Chỉ bề mặt**, **Ẩn nét khuất**, **Khung dây** | | Kiểu hiển thị |
| **Quay bánh răng** (Rotate the gears) | Space | Chạy hoặc dừng |
| **Đo** (Measure) | M | Bấm hai điểm, Esc để thoát |
| **Kiểm tra bánh đã gia công…** (Check a made gear…) | | So số đo thật với tính toán |
| **Đổi giao diện sáng/tối** (Toggle theme) | Ctrl+T | |
| **Sổ tay: kiến thức và cách tính bánh răng** (Handbook) | F1 | Mở chương của loại đang thiết kế |
| **Chuột & bàn phím** (Mouse & keyboard) | | Danh sách phím tắt |
| **Giới thiệu Vulcan Gear** (About) | | Phiên bản |

### Chọn loại thiết kế

| Loại | Dùng khi | Điểm cần biết |
|---|---|---|
| **Cặp ngoài** (External pair) | Hai trục song song, quay ngược chiều | Loại phổ biến nhất |
| **Ăn khớp trong** (Internal gear pair) | Bánh nhỏ chạy trong vành răng, quay cùng chiều | Vành phải nhiều răng hơn bánh nhỏ, tránh hiệu số răng quá nhỏ |
| **Thanh răng** (Rack and pinion) | Đổi quay thành tịnh tiến | Kết quả có **Hành trình thanh răng / vòng** |
| **Bánh đơn** (Single gear) | Làm lại một bánh, thay bánh hỏng | Không kiểm tra ăn khớp |
| **Hành tinh** (Planetary set) | Tỉ số lớn, gọn, đồng trục | Phải chia đều được các bánh hành tinh |
| **Hệ bánh răng** (Gear train) | Nhiều cấp, nhiều trục, bánh trung gian | Tối đa 24 bánh |
| **Trục vít** (Worm gear) | Hai trục vuông góc, tỉ số lớn | Hiệu suất thấp, sinh nhiệt |
| **Bánh răng côn** (Bevel gears) | Hai trục vuông góc cắt nhau | Răng thẳng hoặc xoắn |
| **Đai răng** (Timing belt) | Trục xa nhau, chạy êm | Chiều dài đai là số răng nguyên nên khoảng cách trục bị làm tròn theo |
| **Xích con lăn** (Roller chain) | Trục xa, tải lớn, tốc độ thấp | Nên dùng đĩa từ 17 răng |
| **Then hoa** (Splined shaft) | Nối trục với moay-ơ | DIN 5480, góc áp lực 30° |

### Thông số răng

| Ô | Ý nghĩa và cách chọn |
|---|---|
| **Bước răng theo** (Pitch) | **Module (mm)** hoặc **Diametral pitch (1/in)** |
| **Module pháp** (Normal module), **DP pháp** (Normal DP), **Module dọc trục** (Axial module), **Module mặt mút lớn** (Module at the large end) | Cỡ răng, từ 0.05 tới 100. Hai bánh ăn khớp phải cùng module. Thường bắt đầu với 1 tới 2 cho cơ cấu nhỏ |
| **Góc áp lực** (Pressure angle) | 10° tới 35°, chuẩn là 20° |
| **Góc nghiêng răng** (Helix angle) | 0 = răng thẳng. Răng nghiêng thường 10° tới 30°: êm hơn nhưng có lực dọc trục |
| **Góc xoắn răng** (Spiral angle) | Bánh côn: 0 = răng thẳng, thường dùng 35 |
| **Chiều nghiêng của bánh 1** (Hand of gear 1) | **Trái** hoặc **Phải**; bánh kia tự theo |
| **Răng chữ V** (Herringbone) | Hai nửa nghiêng ngược nhau, triệt lực dọc trục |
| **Đường kính vòng chia trục vít** (Pitch diameter of the worm) | Để trống = 10 × module |
| **Bánh vít ôm trục vít** (The wheel embraces the worm) | Tiếp xúc đường thay vì điểm; bánh vít phải lắp đúng giữa trục vít |
| **Khe hở cạnh răng** (Backlash) | 0 tới 5 mm, đo trên vòng chia, chia đều cho hai bánh. Gợi ý khởi đầu cho in 3D: 0.1 tới 0.2 |
| **Tỉ lệ răng** (Tooth proportions) | Khung đóng mở: **Chiều cao đầu răng** (1.0), **Chiều cao chân răng** (1.25), **Bán kính góc lượn chân răng** (0.38), đều nhân với module; **Cắt bớt đỉnh răng để giữ khe hở** |

**Khoảng cách trục** (Centre distance) có hai cách: **Tính từ hệ số dịch chỉnh** (From the profile shifts), hoặc **Cho trước, tự tính x2** (Given) khi vỏ hộp đã có sẵn.

### Thông số riêng của từng loại

| Loại | Ô | Cách dùng |
|---|---|---|
| Hành tinh | **Số bánh hành tinh** | 1 tới 12. Để chuột trên ô để xem số nào chia đều được |
| | **Số răng vành** (Teeth of the ring) | Để trống = mặt trời + 2 × hành tinh |
| | **Khâu cố định** (Fixed member) | **Vành răng**, **Mặt trời** hoặc **Cần dẫn**: quyết định tỉ số truyền |
| | **Kèm cần dẫn** | Thẻ **Cần dẫn**: **Bề dày đĩa** (5), **Bề dày quanh chốt** (3), lỗ trục và moay-ơ. Cần bánh hành tinh có lỗ tròn |
| Hệ bánh răng | **Các bánh trong hệ** (Gears of the train) | Bấm một bánh để chọn; **Thêm bánh** (Add a gear), **Xoá Bánh …** (Remove) xoá bánh đang chọn |
| | **Kiểu răng** (Tooth type) | **răng ngoài** hoặc **răng trong (vành răng)** |
| | **Vị trí** (Position) | **Ăn khớp** (In mesh), **Cùng trục** (On the same shaft), **Tự do (x, y, z)**; ô **Với** (With) chọn bánh để nối |
| | **Hướng đặt** (Direction), **Góc xoay** (Rotation angle) | 0 = bên phải, 90 = phía trên. Có thể kéo bánh trong khung 3D |
| | **Dời dọc trục** (Shift along the axis), **X**, **Y**, **Z** | Vị trí khi cùng trục hoặc tự do |
| | **Module của bánh này**, **Góc nghiêng của bánh này** | Cho phép mỗi cấp một module |
| Đai răng | **Biên dạng** (Profile) | GT2 2M, 3M, 5M; HTD 3M, 5M, 8M; T2.5, T5, T10; MXL; XL. Phải đúng loại đai bạn mua |
| | **Số răng dây đai** (Teeth of the belt) | Để trống = gần nhất với khoảng cách mong muốn |
| Đai răng, xích | **Khoảng cách trục mong muốn** (Desired centre distance) | Khoảng cách chính xác nằm ở cột phải. Ô này khoá khi bạn đã nhập số răng dây đai hoặc số mắt xích |
| Đai răng | **Bề rộng đai** (Belt width) | Để trống = hẹp hơn puli một chút |
| | **Vành chặn** (Flanges) | **Không**, **Hai bên**, **Phía trước**, **Phía sau**; **Bề dày vành chặn**, **Đường kính vành chặn** |
| Xích | **Xích ISO 606** (Chain ISO 606) | 05B, 06B, 08A/B, 10A/B, 12A/B, 16A/B, 20A/B, 24A/B |
| | **Số mắt xích** (Links of the chain) | Nên chọn số chẵn; số lẻ cần mắt chuyển |
| Then hoa | **Đường kính danh nghĩa dB** (Reference diameter) | Theo DIN 5480 |
| | **Module**, **Số răng** | Số răng để trống thì tự tính |
| | **Đoạn trục sau phần răng** (Shaft behind the teeth) | **Đường kính** và **Chiều dài**; 0 = không có |

### Thẻ của từng bánh

Mỗi bánh có một thẻ: **Bánh 1 (chủ động)**, **Bánh 2**, **Vành răng**, **Thanh răng**, **Mặt trời**, **Trục vít**, **Bánh vít**, **Puli 1**, **Đĩa xích 1**, **Trục**, **Moay-ơ** tuỳ loại.

| Ô | Ý nghĩa và cách chọn |
|---|---|
| **Số răng** (Teeth), **Số rãnh răng**, **Số đầu mối ren** (Starts) | Bánh thẳng dưới 17 răng dễ bị cắt chân răng. Trục vít: 1 đầu mối cho tỉ số lớn nhất |
| **Hệ số dịch chỉnh x** (Profile shift x) | Dương: chân răng dày hơn, hết cắt chân răng. Thường từ 0 tới 0.5 |
| **Bề rộng răng** (Face width), **Chiều dài** (Length) | Thường 8 tới 12 × module |
| **Vát đỉnh răng** (Tip chamfer) | 45° ở hai mặt; 0 = không vát |
| **Bề dày vành** (Rim thickness), **Chiều cao dưới chân răng**, **Bề dày dưới chân răng** | Phần vật liệu đỡ răng của vành, thanh răng, bánh vít và bánh côn. Nên từ 2 × module |
| **Lỗ trục** > **Kiểu** (Shape) | **Không** (None), **Tròn** (Round), **Rãnh then** (Keyway), **Trục chữ D** (D shaft) |
| **Bề rộng then**, **Chiều sâu rãnh trên moay-ơ** | Để trống = DIN 6885 |
| **Kèm then** (Include the key), **Chiều dài then** | Dựng thêm then thành một part riêng |
| **Mặt phẳng tới thành đối diện** (Flat to opposite wall) | Trục chữ D; để trống = 0.9 × đường kính lỗ |
| **Đường kính moay-ơ**, **Chiều dài moay-ơ** (Hub) | 0 = không có moay-ơ |
| **Lỗ giảm khối lượng** (Lightening holes) | **Số lỗ**, **Đường kính lỗ giảm khối lượng**, **Vòng tâm các lỗ** |
| **Vật liệu** (Material) | Hiện khi kiểm bền đang bật, xem bảng dưới |
| **Màu** (Colour) | 8 màu sẵn, **Chọn màu khác…**, **Về màu mặc định** |

| Vật liệu | Ghi chú |
|---|---|
| Thép C45 nhiệt luyện, 42CrMo4 nhiệt luyện, 42CrMo4 thấm nitơ, 16MnCr5 và 18CrNiMo7-6 thấm cacbon | Giới hạn mỏi theo nhóm vật liệu của tiêu chuẩn |
| Thép không gỉ 304, đồng thanh CuSn12, nhôm 7075-T6 | Giá trị ước lượng |
| POM, PA66, PA12 (SLS, MJF), PA-CF, PLA, PETG, ABS (FDM) | Giá trị ước lượng, phải thử trên chi tiết thật |
| **Tự nhập** (Custom values) | Bạn nhập σH lim, σF lim, E |

### Tải và độ bền

Tích ô đầu tiên của khung để bật. Tên ô tuỳ loại: **Kiểm tra độ bền (ISO 6336)**, **Tính lực trên dây đai** (Calculate the belt force), **Kiểm tra xích** (Check the chain), **Tính áp suất trên mặt răng** (Calculate the flank pressure).

| Ô | Ý nghĩa và giá trị khởi đầu |
|---|---|
| **Mô men trên bánh 1**, **Tốc độ bánh 1** | N·m và vòng/phút ở bánh chủ động |
| **Số giờ làm việc** (Operating hours) | 1000. Máy chạy liên tục một năm khoảng 8000 |
| **Hệ số tải ngoài KA** (Application factor) | 1 = êm, 1.25 = nhẹ, 1.75 = va đập nặng |
| **Hệ số phân bố tải KHβ** (Face load factor) | 1.1 = trục cứng, 1.3 = thông thường, 1.5 = bánh lắp công xôn |
| **Răng bù lồi (crowning)** | Tích khi răng được mài bù lồi |
| **Phổ tải** (Load spectrum) | Khi tải thay đổi. Mỗi dòng là một mức: **Mô men %**, **Tốc độ %**, **Thời gian %**. **Thêm mức** (tối đa 12), **Xoá mức**. Nếu các mức đã gồm va đập thì đặt KA = 1 |
| **Hệ số an toàn SH tối thiểu**, **Hệ số an toàn SF tối thiểu** | Mặc định 1 và 1.4. SH chống tróc rỗ mặt răng, SF chống gãy chân răng |
| **Hệ số ma sát** (Friction coefficient) | Trục vít, mặc định 0.08 |
| **Tìm module nhỏ nhất đạt** | Giữ số răng và bề rộng, thử module tiêu chuẩn tới 25 mm |

Đai răng, xích và then hoa chỉ có mô men, tốc độ (then hoa không có) và KA; các ô còn lại dành cho bánh răng. Dây đai và then hoa chỉ được tính lực và áp suất, không kết luận đạt hay không: hãy so với giá trị cho phép của hãng đai hoặc vật liệu. Xích cần hệ số an toàn tĩnh từ 7.

### Độ chính xác và đo kiểm

Không có ở trục vít, bánh côn, đai và xích. Then hoa không có ô cấp chính xác.

| Ô | Ý nghĩa |
|---|---|
| **Cấp chính xác ISO 1328** (Tolerance class) | 1 tới 11, số nhỏ là chính xác hơn. Mặc định 8; phay lăn thường 8 tới 9 |
| **Sai lệch trên bề dày răng**, **Sai lệch dưới bề dày răng** | Micromet, số âm làm răng mỏng đi để có khe hở |
| **Đường kính con lăn đo** (Measuring pin diameter) | Để trống = phần mềm chọn; nhập cỡ con lăn bạn có |

### Cột kết quả

| Khung | Có gì |
|---|---|
| **Kiểm tra** (Check) | Đỏ = lỗi, không dựng được. Vàng = cảnh báo, vẫn dựng được. Xanh = không có vấn đề |
| **Độ bền** (Strength) | Lực vòng, vận tốc vòng, σH, σF, SH, SF, mô men đầu ra, tổn thất công suất |
| **Cả bộ** (Whole set) | Hệ bánh răng và hành tinh: tỉ số truyền tổng; hành tinh có thêm khoảng cách trục, số răng vành, số vòng cần dẫn |
| **Cặp ăn khớp** (Pair) | Khoảng cách trục, tỉ số truyền, góc ăn khớp, hệ số trùng khớp εα, εβ, εγ (nên từ 1.2), khe hở đỉnh răng, khe hở cạnh răng; trục vít có góc nâng và hiệu suất; bánh côn có chiều dài côn; đai và xích có chiều dài dây, góc ôm, số răng ăn khớp |
| **Kích thước** (Dimensions) | Vòng chia, vòng đỉnh, vòng chân, vòng cơ sở, bề dày đỉnh răng, bước xoắn, góc côn, thể tích |
| **Đo kiểm và dung sai** (Measuring and tolerances) | Khoảng pháp tuyến chung Wk, kích thước qua con lăn (lớn nhất, nhỏ nhất), sai lệch cho phép fpt, Fp, Fα, ffα, fHα, Fβ, ffβ, fHβ, độ đảo Fr; nút **Kiểm tra bánh đã gia công…** |

Những dòng nên nhìn trước khi chế tạo:

| Dòng | Ý nghĩa |
|---|---|
| **Khoảng cách trục** | Khoảng cách khoan hai lỗ trục trên vỏ. **Khoảng cách trục chuẩn** là giá trị khi không dịch chỉnh |
| **Hệ số trùng khớp ngang εα**, **dọc εβ**, **tổng εγ** | Trung bình có bao nhiêu cặp răng cùng ăn khớp. Dưới 1 là mất tiếp xúc |
| **Khe hở cạnh răng theo chu vi**, **theo pháp tuyến** | Độ rơ đo trên vòng chia; độ rơ đo bằng căn lá giữa hai mặt răng |
| **Khe hở đỉnh răng bánh thứ nhất**, **bánh thứ hai** | Khoảng trống giữa đỉnh răng và chân răng đối diện. Nên từ 0.1 × module |
| **Đường kính bắt đầu thân khai** | Từ đây trở ra mặt răng làm việc được |
| **Số răng đo k**, **Khoảng pháp tuyến chung Wk** | Kẹp thước cặp hoặc panme đĩa qua k răng, số đọc phải bằng Wk |
| **Đường kính con lăn đo**, **Kích thước qua con lăn** | Đặt hai con lăn vào hai rãnh đối diện rồi đo ngoài |
| **Góc nâng ren vít**, **Hệ số đường kính q**, **Hiệu suất ăn khớp**, **Bán kính phần ôm** | Trục vít. Hiệu suất thấp nghĩa là phần lớn công suất thành nhiệt |
| **Góc côn chia**, **Góc côn đỉnh**, **Góc côn chân**, **Chiều dài côn**, **Số răng tương đương** | Bánh côn: góc để tiện phôi |
| **Hệ số dịch chỉnh vành răng**, **Số vòng cần dẫn / vòng đầu vào** | Hành tinh |
| **Góc ôm trên bánh nhỏ**, **Số răng ăn khớp trên bánh nhỏ**, **Lực trên mỗi mm bề rộng đai**, **Hệ số an toàn tĩnh của xích** | Đai và xích |
| **Chiều cao tiếp xúc của răng**, **Chiều dài tiếp xúc**, **Áp suất trên mặt răng** | Then hoa |

### Hai hàng nút dưới khung 3D

| Nút | Cách dùng |
|---|---|
| **Isometric**, **Trước** … **Dưới** | Hướng nhìn |
| **Vừa khung** | Như phím F |
| **Trực giao** hoặc **Phối cảnh** | Như phím P |
| **Kiểu hiển thị** (Display style) | Bốn kiểu như trong menu |
| **Vòng chia, vòng cơ sở và trục** | Vẽ vòng chia xanh dương, vòng cơ sở xanh lá, trục đỏ |
| **Lưới sàn** (Grid) | Bật hoặc tắt |
| Máy ảnh, máy quay | Lưu PNG, mở hộp video |
| Nút chạy, ô góc, thanh **Tốc độ** (Speed) | Quay bộ truyền; gõ góc của bánh dẫn; 0.1 tới 10 răng mỗi giây |
| **Kéo một bánh: cả bộ quay theo** | Chế độ mặc định của chuột trái |
| **Kéo bánh răng sang vị trí khác** | Chỉ có ở hệ bánh răng |
| **Đo giữa hai điểm** | Như phím M |
| **Mặt cắt** (Section) | Chọn trục **X**, **Y**, **Z**; **Đổi phía** (Flip side); kéo **Vị trí mặt cắt** |
| **Tách rời các bánh** (Explode) | Kéo thanh trượt |
| **Làm mờ các bánh còn lại** | Chỉ để rõ bánh đang chọn |
| **Ẩn …**, **Hiện …** | Ẩn hoặc hiện bánh đang chọn |
| **Hiện dây đai**, **Hiện xích**, **Hiện tất cả** | Chỉ hiện khi dùng được |

### Hộp Dựng trong SOLIDWORKS

| Mục | Cách dùng |
|---|---|
| Danh sách bánh | Tích những bánh cần dựng |
| **Cập nhật các file đã dựng trước đó** (Update) | Sửa chính các file cũ theo số mới, giữ mate bạn tự thêm. File cũ được chép vào thư mục `Vulcan Gear old versions` trước |
| **Tạo file mới** (New files) | Không ghi đè; file trùng tên được đánh số |
| **Then (part riêng)** | Dựng kèm then |
| **Dây đai**, **Dây xích** | Dựng dây thành một part |
| **Dây đai chạy theo puli**, **Dây xích chạy theo đĩa xích** | Mỗi răng hoặc mắt xích là một component nên dây chạy khi bạn kéo bánh. Cần dựng cả cụm, tối đa 300 răng hoặc mắt, và cần bảng Vulcan Gear trong Task Pane. Cụm nặng hơn |
| **Cụm lắp đúng vị trí ăn khớp, có mate để quay được** | Dựng assembly với mate bánh răng |
| **Lưu thêm file STEP** (Also save STEP files) | Kèm STEP cho mỗi part |
| **Lưu vào thư mục** | Gõ đường dẫn hoặc bấm **Chọn…** (Browse…). Cụm lắp bắt buộc có thư mục. Chỉ dựng part mà bỏ trống thì part để mở, chưa lưu |
| **Dựng**, **Cập nhật**, **Huỷ** | Đang dựng mà bấm huỷ thì dừng sau bước hiện tại |

> **Lưu ý:** Khi cập nhật, file có feature do bạn tự thêm sẽ bị từ chối để khỏi mất phần đó. Khi ấy hãy tạo file mới.

### Bảng Vulcan Gear trong SOLIDWORKS

Bật ở **Cài đặt** > **Bảng Vulcan Gear trong Task Pane của SOLIDWORKS**. Bảng nằm ở cột Task Pane bên phải của SOLIDWORKS:

- hiện thông số của bánh răng đang mở, nếu do Vulcan Gear dựng;
- có nút mở Vulcan Gear và nút sửa chính bánh răng đó;
- cho dây đai, dây xích chạy theo khi bạn kéo một bánh; nút **Quay thử** tự quay bộ truyền, **Dừng** để dừng.

Nếu cài cho một tài khoản, bảng xuất hiện sau khi Vulcan Gear kết nối với SOLIDWORKS trong phiên đó.

### Hộp Bản vẽ

| Mục | Lựa chọn |
|---|---|
| **Đối tượng vẽ** (Part) | **Cả bộ** hoặc từng bánh |
| **Hướng chiếu** (Views) | Sáu hướng và **Mặt cắt** |
| **Phép chiếu** (Projection) | **Góc thứ nhất (ISO)** hoặc **Góc thứ ba (ASME)** |
| **Cách vẽ răng** (Tooth drawing) | **Đúng biên dạng, để gia công** hoặc **Vẽ quy ước theo ISO 2203** |
| **Nội dung** (Contents) | **Kích thước**, **Bảng thông số**, **Nét khuất**, **Đường tâm** |
| Cỡ chữ và mũi tên | Dòng **Cỡ chữ và mũi tên cho bản in …** ghi tỉ lệ in phù hợp, ví dụ 1:1 hoặc 2:1 |
| **Lưu DXF…**, **Lưu DWG…** | DXF không cần SOLIDWORKS, DWG thì cần |

> **Mẹo:** Để cắt laser hoặc cắt dây, chọn một bánh, hướng **Trước**, **Đúng biên dạng, để gia công**, bỏ tích **Kích thước** và **Bảng thông số**. DXF luôn tỉ lệ 1:1, đơn vị mm.

### Video

| Mục | Lựa chọn |
|---|---|
| **Định dạng** (Format) | MP4 cho PowerPoint, điện thoại, web; GIF cho email, tài liệu |
| **Kích thước hình** (Picture size) | MP4 từ 1280 × 720 tới 3840 × 2160, có khổ vuông và khổ dọc; GIF từ 480 × 270 |
| **Số hình mỗi giây** (Pictures per second) | MP4: 30 hoặc 60; GIF: 10, 20 hoặc 25 |
| **Thời lượng** (Duration) | 1 tới 60 giây, mặc định 10 |
| **Số vòng của bánh 1** (Turns of the first gear) | 1 tới 200. Gợi ý bên dưới cho biết bao nhiêu vòng thì video lặp liền mạch |
| **Góc nhìn** (Camera) | **Đứng yên** hoặc **Đi một vòng quanh bộ truyền** |
| **Hiển thị** (Shows) | **Cả bộ truyền** hoặc **Như đang nhìn** |
| **Nền** (Background) | **Như trên màn hình** hoặc **Trắng** |
| **Lưu MP4…**, **Lưu GIF…**, **Dừng** (Stop) | Có **Xem trước** (Preview) trong hộp |

### Kiểm tra bánh đã gia công

Dùng sau khi in hoặc phay xong một bánh. Chọn bánh, nhập các số đo có được vào cột **Đo được, mm**: khoảng pháp tuyến chung Wk, kích thước qua con lăn, đường kính đỉnh, đường kính lỗ. Một số đo là đủ; hai số đo cho biết thêm chi tiết có to đều hay không.

Phần mềm trả về: **Mọi bề mặt dư ra** bao nhiêu, **Cả chi tiết to hơn** bao nhiêu phần trăm, ba khe hở cạnh răng (**theo tính toán**, **khi bánh kia đúng kích thước**, **khi bánh kia cũng lệch như vậy**), và phần **Hiệu chỉnh cho lần in sau** (**Horizontal expansion** và **Tỉ lệ theo X và Y** để nhập vào slicer). **Xoá số đo** (Clear) để nhập lại.

### Sổ tay thiết kế bánh răng (F1)

Sổ tay có 19 chương tiếng Việt và tiếng Anh: chọn bộ truyền, kiến thức cơ bản, từng loại bộ truyền, lỗ trục và then, cấp chính xác, độ bền, vật liệu và bôi trơn, thuật ngữ, tài liệu.

- **Mở ví dụ** (Open the example): mở ví dụ của chương thành một thiết kế mới.
- **Chương trước**, **Chương sau**: chuyển chương.
- **Lưu cả sổ tay thành Word…**: xuất để in hoặc ghi chú.

![Sổ tay thiết kế, chương then hoa](manual/so_tay.png)

### Cài đặt

| Mục | Ý nghĩa |
|---|---|
| **Ngôn ngữ**, **Giao diện** | Đổi ngay, không cần mở lại |
| **Bảng Vulcan Gear trong Task Pane của SOLIDWORKS** | Bật hoặc tắt bảng |
| **Tự lưu & backup** (Autosave & backup) | Xem mục File và sao lưu |

## Phím tắt và chuột

| Thao tác | Phím hoặc chuột |
|---|---|
| Chọn bánh để sửa | Bấm chuột trái vào bánh |
| Quay cả bộ bằng tay | Kéo chuột trái trên một bánh |
| Xoay quanh điểm dưới con trỏ | Kéo nút giữa |
| Dời, zoom, lăn | Ctrl, Shift, Alt + kéo nút giữa |
| Zoom | Lăn chuột |
| Vừa khung | F hoặc bấm đúp nút giữa |
| Hướng nhìn | Ctrl+1 tới Ctrl+7, hoặc 1 tới 7 khi đang ở khung 3D |
| Zoom nhỏ, to | Z, Shift+Z khi đang ở khung 3D |
| Xoay từng 15° | Phím mũi tên khi đang ở khung 3D |
| Dời, lăn bằng phím | Ctrl+mũi tên; Alt+mũi tên trái, phải |
| Phối cảnh hoặc trực giao | P |
| Đo | M, bấm hai điểm, Esc |
| Chạy hoặc dừng quay | Space |
| Tăng giảm số trong ô | Mũi tên lên, xuống; thêm Shift là mười bước. Riêng ô module, mũi tên mở danh sách cỡ chuẩn |
| Dựng, bản vẽ, thuyết minh, bảng | Ctrl+B, Ctrl+D, Ctrl+R, Ctrl+E |
| Tạo mới, mở, lưu, lưu thành | Ctrl+N, Ctrl+O, Ctrl+S, Ctrl+Shift+S |
| Hoàn tác, làm lại | Ctrl+Z, Ctrl+Y hoặc Ctrl+Shift+Z |
| Đổi sáng, tối; cài đặt; sổ tay | Ctrl+T; Ctrl+, ; F1 |
| SpaceMouse | Xoay, dời, zoom qua driver 3DxWare. Chưa thử với thiết bị thật |

## File và sao lưu

- **File dự án:** `.vgear`, chỉ chứa thông số nên rất nhỏ. Part SOLIDWORKS do phần mềm dựng cũng mang theo thiết kế, mở lại bằng **Mở từ SOLIDWORKS**.
- **Dữ liệu của phần mềm:** `%LOCALAPPDATA%\VulcanGear`. Vị trí chính xác của backup ghi ở **Cài đặt**, dòng **Phiên bản cũ nằm ở …**.

| Cơ chế | Cách hoạt động |
|---|---|
| Phiên bản cũ | Mỗi lần mở hoặc lưu, phần mềm giữ một bản. Mặc định 20 bản, chọn được 1 tới 200. Bản cuối của mỗi ngày giữ 30 ngày. Tối đa 2 GB cho mỗi file |
| Bản khôi phục | Phần chưa lưu được ghi mỗi 5 phút (1 tới 120) |
| Thư mục backup | **Chọn…** (Browse…) để đổi, **Mặc định** (Default), **Mở thư mục** (Open folder) |
| Lấy lại bản cũ | **Tệp** > **Khôi phục từ backup…** > chọn dòng theo **Thời điểm lưu** và **Dung lượng** > **Mở phiên bản này** (Open this version). Bản này mở thành bản chưa lưu, file gốc chưa đổi |
| Sau khi bị tắt đột ngột | Lần mở sau hiện **Khôi phục phần chưa lưu** (Recover unsaved work): **Khôi phục**, **Bỏ** hoặc **Để sau** |
| Đóng khi chưa lưu | Hỏi **Lưu**, **Không lưu**, **Huỷ** |
| Đóng khi còn việc đang chạy | Hỏi **Đang chạy** (Still running): **Vẫn đóng** (Close anyway) bỏ việc đó, **Huỷ** để chờ xong |
| **File đã thay đổi** (File changed): file bị sửa ở nơi khác | Hỏi **Ghi đè** (Overwrite) hoặc **Mở file đã đổi** (Open the changed file) |

## Dùng với AI (Claude)

Vulcan Gear có MCP server tên `vulcan-gear`. Claude đọc và sửa file `.vgear` đã lưu, tính toán và xuất file giúp bạn. Cửa sổ đang mở không tự nạp thay đổi của Claude: hãy mở lại file sau khi Claude làm xong.

Câu lệnh mẫu:

- "Thiết kế cặp bánh răng module 1.5, tỉ số 3, trục vào chữ D 8 mm, lưu vào `D:\BanhRang\cap1.vgear`."
- "Kiểm bền cặp này với 8 N·m ở 1500 vòng/phút, thử thép C45 và 16MnCr5, lập bảng so sánh."
- "Tìm module nhỏ nhất chịu được tải này."
- "Xuất DXF của bánh 1 để cắt dây và thuyết minh Word tiếng Việt."
- "Dựng bộ hành tinh này trong SOLIDWORKS vào thư mục `D:\BanhRang\hanh_tinh`."

| Tool | Việc |
|---|---|
| `list_options` | Liệt kê loại thiết kế, ô nhập, vật liệu |
| `calculate` | Tính thử, không ghi file |
| `create_project` | Tạo file `.vgear` |
| `get_project` | Đọc thông số và kết quả |
| `change_project` | Sửa thông số |
| `suggest_module` | Tìm module nhỏ nhất đạt |
| `export_file` | Xuất DXF, DWG, Excel, PDF, Word |
| `solidworks_status` | Xem SOLIDWORKS có sẵn sàng không |
| `build_in_solidworks` | Bắt đầu dựng |
| `get_build` | Xem tiến độ, kết quả dựng |
| `cancel_build` | Huỷ dựng |
| `read_from_solidworks` | Lấy thiết kế từ tài liệu đang mở trong SOLIDWORKS |

## Lỗi thường gặp

| Hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| "Cắt chân răng: chân răng bị dao cắt lẹm…" | Quá ít răng | Tăng hệ số dịch chỉnh tới giá trị được gợi ý, hoặc tăng số răng |
| "Đỉnh răng bánh kia chạm góc lượn chân răng, có thể bị kẹt" | Bánh quá ít răng hoặc góc lượn lớn | Tăng dịch chỉnh, giảm bán kính góc lượn chân răng |
| "Răng bị nhọn đỉnh…", "Đỉnh răng mỏng…" | Dịch chỉnh quá lớn | Giảm hệ số dịch chỉnh hoặc chiều cao đầu răng |
| "Hệ số trùng khớp …: dưới 1.2 sẽ chạy không êm" | Ít răng, dịch chỉnh lớn | Tăng số răng hoặc dùng răng nghiêng |
| "Khoảng cách trục … quá nhỏ, tối thiểu …" | Khoảng cách cho trước không hợp với số răng | Nhập từ giá trị tối thiểu trở lên, hoặc giảm số răng, module |
| "Chỉ còn … mm vật liệu giữa lỗ trục và chân răng", "lỗ trục cắt vào răng" | Lỗ quá to | Giảm lỗ, tăng số răng hoặc module |
| "… bánh hành tinh không chia đều được với số răng này" | Số răng mặt trời cộng vành không chia hết cho số bánh | Để chuột trên ô **Số bánh hành tinh** để xem các số chia đều được, rồi chọn một số |
| "Cần dẫn cần bánh hành tinh có lỗ tròn…" | Lỗ hành tinh là rãnh then, chữ D hoặc không có | Đổi **Kiểu** lỗ thành **Tròn** |
| "Bánh … và bánh … ăn khớp thành vòng kín với tốc độ khác nhau: hệ bị khoá" | Hệ bánh răng tạo vòng kín sai tỉ số | Đổi vị trí hoặc số răng một bánh |
| "Bánh … phải nối với một bánh đứng trước nó trong danh sách" | Nối ngược thứ tự | Chọn lại ô **Với** |
| "Chỉ … răng của puli nhỏ ăn khớp với đai: nên có từ 6 răng" | Puli nhỏ hoặc trục quá gần | Tăng số răng puli hoặc khoảng cách trục |
| "Xích có số mắt lẻ cần mắt chuyển nên không được dựng" | Số mắt xích lẻ | Chọn số chẵn |
| Nút dựng bị mờ | Còn lỗi màu đỏ | Sửa các lỗi trong **Kiểm tra** |
| "SOLIDWORKS đang bận…" | Có lệnh hoặc hộp thoại đang mở trong SOLIDWORKS | Đóng nó rồi thử lại |
| "SOLIDWORKS khởi động quá lâu…" | Máy chậm hoặc cần đăng nhập | Tự mở SOLIDWORKS rồi dựng lại |
| "SOLIDWORKS … quá cũ: Vulcan Gear cần 2026 trở lên" | Phiên bản cũ | Dùng bản 2026 trở lên, hoặc xuất DXF, STL |
| "… có thay đổi chưa lưu: hãy lưu hoặc đóng trước" | File sắp cập nhật đang mở, chưa lưu | Lưu hoặc đóng file đó trong SOLIDWORKS |
| "… có feature do bạn thêm …" | File đã được sửa tay | Chọn **Tạo file mới** |
| "… không chứa dự án Vulcan Gear…" | Part dựng trước bản 0.6 hoặc từ phần mềm khác | Mở file `.vgear` và cập nhật part một lần |
| "SOLIDWORKS chưa có template mặc định…" | Chưa đặt template | SOLIDWORKS: Options > System Options > Default Templates |
| "Không có module tiêu chuẩn nào đến 25 mm chịu được tải này" | Tải quá lớn so với số răng, bề rộng, vật liệu | Tăng bề rộng hoặc số răng, chọn vật liệu tốt hơn, kiểm tra lại đơn vị N·m |
| "Các số đo mâu thuẫn nhau … mm…" | Đo sai hoặc chi tiết bị méo | Đo lại ở nhiều vị trí |
| "Máy này không mã hoá được video ở kích thước này" | Card đồ hoạ không hỗ trợ khổ lớn | Chọn kích thước nhỏ hơn |
| "Không ghi được file", "Không ghi được …: file đang mở trong phần mềm khác hoặc bị khoá ghi" | File đang mở ở chương trình khác, hoặc thư mục bị khoá ghi | Đóng file đó, hoặc lưu vào thư mục khác |
| Dây đai hoặc xích đứng yên trong SOLIDWORKS | Bảng Task Pane tắt, hoặc không dựng kiểu chạy theo bánh | Bật bảng trong **Cài đặt**, dựng lại có tích ô chạy theo bánh |
| "Không có khung 3D: phiên này không có driver đồ hoạ hỗ trợ WebGL 2." | Driver cũ hoặc đang dùng remote desktop | Cập nhật driver đồ hoạ, mở trực tiếp trên máy |
| "Khung 3D không trở lại sau khi driver đồ hoạ khởi động lại." | Driver bị lỗi | Bấm **Tải lại cửa sổ** |
| "Vulcan Gear không phản hồi…" | Phần tính bên trong đã dừng | Đóng cửa sổ, mở lại; phần chưa lưu được đề nghị khôi phục |

## Giới hạn

- **Kiểm bền:** đã so với một số ví dụ công bố (KISSsoft, IS 4460), chưa đối chiếu với bản tiêu chuẩn đầy đủ. Hệ số động cho cấp chính xác 9 tới 11 chưa có nguồn kiểm chứng. Số liệu nhựa, đồng thanh, inox 304 và nhôm 7075 là ước lượng.
- **Mô hình chưa kiểm bằng chi tiết thật:** chưa in hay gia công rồi đo lại bánh nào. Hãy làm mẫu thử.
- **Rãnh puli:** chỉ MXL và XL theo tiêu chuẩn; T và HTD lấy từ catalogue, GT2 lấy theo răng dây đai và thư viện mở. Hãy in thử một puli với dây đai của bạn trước. Số liệu xích lấy từ ISO 606 bản 1982.
- **SOLIDWORKS:** chỉ chạy thử với bản 2026 SP3.2, chưa thử bản 2027. Nên dựng khi chỉ mở một phiên SOLIDWORKS.
- **Dây chạy theo bánh:** tối đa 300 răng hoặc mắt. Đai trên 600 răng được dựng trơn, không có răng. Mở trên máy không có Vulcan Gear thì dây đứng yên đúng chỗ.
- **Bảng Task Pane** của bản cài cho mọi người dùng chưa được thử.
- **DWG:** kích thước là nét và chữ rời; trong DXF là kích thước thật.
- **Vành răng** không có góc lượn chân răng thì không tính được ứng suất uốn.
- Chưa có: bánh côn hypoid, bánh răng không tròn, kiểm bền trục và ổ lăn.

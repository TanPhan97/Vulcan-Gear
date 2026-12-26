# Vulcan-Gear — Roadmap

Cập nhật: 27/12/2026 · Phiên bản: 0.9.0 · 566 pytest + 141 vitest pass; 21 test live với SOLIDWORKS 2026 SP3.2 chạy lần cuối ở 0.8.0 (phần dựng không đổi) · chưa có git repo.

**Mục tiêu**: nhập thông số bánh răng → xem 3D ngay khi gõ → dựng part/assembly gốc (feature thật, sửa được) trong
SOLIDWORKS 2026 trở lên. Tham khảo: GearTrax. Giao diện theo `vulcan_ui_standard.md`.

## Đã xong — v0.9.0
| Nhóm | Nội dung |
|---|---|
| **Video** | Lưu bộ truyền đang quay thành **MP4** (H.264, tới 3840×2160, 30/60 hình/giây) hoặc **GIF**: chọn thời lượng, số vòng, camera đứng yên hoặc đi một vòng quanh, nền màn hình hoặc trắng; xem trước ngay trong hộp thoại, dừng được giữa chừng. Phần mềm báo số vòng cần quay để video lặp liền mạch và báo khi quay nhanh tới mức răng trông như chạy ngược |
| **Kiểm tra bánh đã gia công** | Nhập số đo của bánh đã in/phay (Wk, qua con lăn, đường kính đỉnh, lỗ) → bề mặt dư ra bao nhiêu, cả chi tiết to hơn bao nhiêu %, khe hở cạnh răng còn lại (báo kẹt), giá trị hiệu chỉnh cho slicer |
| Tính bền | Đối chiếu nguồn: bảng KHα/KFα khớp toàn bộ với bảng trong ISO 6336-1:1996/Cor.1:1998 (điều kiện là tải trên 100 N/mm, đã sửa ở đúng mốc 100); YB khớp quy phạm IACS, IRS dẫn ISO 6336-3; K1 cấp 3–8 khớp IACS UR M56 |
| **Phát hành** | Bản đầu tiên trên `TanPhan97/vulcan-releases` (`gear-v0.9.0`); app đã cài tự báo khi có bản mới. Đã thử cài và gỡ cho một tài khoản. Lần sau: `publish.ps1 -App gear -Notes "…"` trong kho đó (bản clone phải nằm cạnh `Vulcan-Gear/`) |
| Sổ tay | Mục "Kiểm tra bánh đã in hoặc đã phay" trong chương Cấp chính xác; thêm hai nguồn |

## Đã xong — v0.8.0
| Nhóm | Nội dung |
|---|---|
| **Sổ tay** (F1) | 19 chương EN/VI: chọn bộ truyền, từng loại bánh răng và linh kiện trong phần mềm, lỗ trục và then, cấp chính xác, độ bền, vật liệu, thuật ngữ. Mỗi loại có hình giải thích, công thức, ví dụ tính, bản vẽ mẫu và nguồn ISO/DIN kèm link; số trong ví dụ do chính phần mềm tính. Mở ví dụ thành dự án, lưu cả sổ tay thành Word |
| SOLIDWORKS | "Dây đai / dây xích chạy theo bánh" thành **tuỳ chọn, mặc định tắt**: không tích thì dây là một part liền khối, assembly nhẹ hơn. Cả bộ dựng mất: đai 69 răng 13 s (chạy được: 17 s), xích 76 mắt 16 s (17 s; trước khi tối ưu 21 s). Riêng xích dài thì ngược lại: 170 mắt 25 s (18 s) |
| Tính bền | Vành răng, bánh hành tinh và bánh mặt trời đã so với ví dụ ISO 6336:2019 do KISSsoft công bố: YF·YS của vành răng lệch dưới 1 %, hai bánh còn lại khớp các số được in |
| Ngôn ngữ | Rà soát toàn bộ tiếng Anh và tiếng Việt: giao diện, thông báo lỗi, bản vẽ, thuyết minh, bảng thông số, bảng Task Pane; mỗi khái niệm một thuật ngữ (puli, dây đai, đĩa xích, bánh vít, dịch chỉnh…) |
| Trình bày | Ký hiệu trong văn bản có chỉ số dưới (dₐ₁, σ_Hlim), cột số căn phải, số công thức không bị xuống dòng, hàng tiêu đề bảng không nằm một mình cuối trang |
| Sửa lỗi | SOLIDWORKS đang bận (ví dụ đang quay thử) không còn bị báo nhầm là đã đóng hoặc crash |

## Đã xong — v0.7.0
| Nhóm | Nội dung |
|---|---|
| SOLIDWORKS | **Dây đai và xích chạy theo bánh**: từng răng đai / mắt xích là một component trong chain pattern. Bật bảng Vulcan Gear trong Task Pane → kéo một bánh bằng chuột, dây chạy theo; nút **Quay thử** quay cả bộ. Có thể chọn dựng dây thành một khối đứng yên như bản cũ |
| Ổn định | Add-in chỉ làm việc khi SOLIDWORKS báo rảnh và không chạm tài liệu đã đóng (có một lần crash `clr.dll` khi thử bản trước đó, không tái hiện được sau khi sửa) |
| Tính bền | **Uốn chân răng cho vành răng** (tiết diện 60° lấy từ chính biên dạng), hệ số vành mỏng YB, **KFβ riêng** (KHβ mũ NF; răng bù lồi thì KFβ = KHβ), **phổ tải** tới 12 mức cộng dồn hư hại theo Miner. Thuyết minh Word và bảng thông số có đủ các phần này |
| Sửa lỗi | Đoạn văn trong bản xem trước thuyết minh bị bó hẹp nửa trang |

**Kết quả đổi so với 0.6.0**: SF tăng nhẹ vì KFβ ≤ KHβ; riêng bánh có vành mỏng dưới chân răng (dưới 1,2 lần chiều cao răng) thì SF giảm.

## Đã xong — v0.6.0
| Nhóm | Nội dung |
|---|---|
| Xem 3D | Dây đai có răng thật, xích đủ con lăn – má trong – má ngoài – chốt; đường tròn mịn hơn (số đoạn tự chọn theo số răng), không còn gãy khúc |
| SOLIDWORKS | **Dây đai và dây xích dựng thành part**, nằm đúng chỗ trong assembly (không chạy theo bánh). Mỗi part/assembly mang theo cả dự án: menu Tệp → **Mở từ SOLIDWORKS** lấy lại thông số và cập nhật được chính các file đó |
| Task Pane | Bảng Vulcan Gear trong SOLIDWORKS: thông số bánh đang mở, nút mở app, nút sửa bánh này (bật trong Cài đặt) |
| AI | MCP server `vulcan-gear mcp`, 12 công cụ: tính, tạo/sửa dự án, xuất file, dựng và đọc từ SOLIDWORKS |
| Cập nhật | `updater.py` dùng chung, kênh `TanPhan97/vulcan-releases` |
| **Sửa tính bền** | Bản ≤ 0.5.0 nhân Yε hai lần nên báo **hệ số an toàn uốn SF cao hơn thực**, khoảng 1,4 lần khi tải ≥ 100 N/mm bề rộng răng. **Hãy tính lại thuyết minh cũ.** Thêm KHα/KFα theo bảng, ZB/ZD, Kγ nhiều bánh hành tinh, uốn hai chiều (×0,7), đường tuổi thọ theo nhóm vật liệu |
| Rãnh đai | MXL, XL theo ISO 5294; T2.5/T5/T10 đúng dạng SE (≤ 20 răng) và N (> 20 răng); HTD theo catalogue pulley. Pulley đã dựng bằng bản cũ có rãnh khác |

## Đã xong — v0.5.0
| Nhóm | Nội dung |
|---|---|
| Loại mới | **Đai răng** (GT2 2M/3M/5M, HTD 3M/5M/8M, T2.5/T5/T10, MXL, XL; vành chặn; tự tính số răng dây và khoảng cách trục), **xích con lăn** (ISO 606, 05B–24B, 08A–24A), **then hoa thân khai** DIN 5480 |
| Bổ sung bộ cũ | Cần dẫn có chốt cho bộ hành tinh, bánh vít ôm trục vít, bánh côn răng xoắn |
| Xem 3D | Dây đai và xích chạy theo bánh; **đổi màu từng bánh** (lưu trong dự án, đi theo part SOLIDWORKS); **SpaceMouse** qua 3DxWare như Vulcan Instruct |
| File | Xuất **STL** bánh đang chọn để in 3D, danh sách mở gần đây, mở `.vgear` bằng double-click (bộ cài đăng ký) |
| Giao diện | Logo nền cam cùng bộ với các app Vulcan |

## Đã xong — v0.4.0 (gộp 0.2, 0.3, 0.4)
| Nhóm | Nội dung |
|---|---|
| Loại | Bộ hành tinh (điều kiện lắp, bánh cố định), **bộ tự do** tới 24 bánh (ăn khớp / chung trục / đặt theo toạ độ), răng chữ V, trục vít – bánh vít, bánh côn thẳng |
| Thân bánh | Then thật (tuỳ chọn), vát mép, lỗ giảm khối lượng, giá trị tự động hiện mờ trong ô |
| Kiểm tra | Đo qua con lăn, Wk, cấp chính xác ISO 1328, dung sai bề dày răng, kiểm bền kiểu ISO 6336, thư viện vật liệu, gợi ý module nhỏ nhất |
| Xem 3D | Kéo bánh để quay, thanh điều khiển dưới khung, trực giao/phối cảnh, kiểu hiển thị, mặt cắt, tách rời, đo, ẩn/hiện, lưu ảnh |
| Xuất | DXF, DWG (qua SOLIDWORKS), STEP; chọn hướng chiếu, góc chiếu 1/3, mặt cắt, kích thước; bảng thông số XLSX/PDF; thuyết minh Word với công thức Word thật |
| Xem trước | Bản vẽ, thuyết minh, bảng thông số đều xem trước khi lưu |
| SOLIDWORKS | Cập nhật part/assembly đã dựng, giữ bản cũ; tắt vẽ lại khi dựng (cặp thử 28,5 s → 14,6 s) |
| Ổn định, tốc độ | Lưới 3D dựng song song trên mọi nhân trừ một, có cache; `tools/fuzz.py` thử thông số ngẫu nhiên |

## Đã xong — v0.1.0
| Nhóm | Nội dung |
|---|---|
| Loại | Cặp ngoài, ăn khớp trong (vành răng), thanh răng, bánh đơn; răng thẳng và răng nghiêng |
| Hệ răng | Module hoặc DP, góc áp lực, hệ số đầu/chân răng, bo chân răng, khe hở cạnh, dịch chỉnh x, cắt đỉnh giữ khe hở |
| Khoảng cách trục | Tính từ x1 + x2, hoặc cho trước rồi tự tính x2 |
| Biên dạng | Đường bao chính xác của dao thanh răng: thân khai + trochoid, có undercut; vành răng bo tròn; một nguồn hình học cho cả preview lẫn sketch |
| Thân bánh | Lỗ tròn, rãnh then (DIN 6885), trục D, moay-ơ, bề dày vành |
| Kiểm tra | Undercut, nhọn/mỏng đỉnh, hệ số trùng khớp, khe hở đỉnh, chạm bo chân, va đỉnh của vành, vật liệu quanh lỗ |
| Kết quả | Các đường kính, εα/εβ/εγ, khoảng pháp tuyến chung Wk, khe hở, bước xoắn, thể tích |
| Preview 3D | Cập nhật khi gõ, quay ăn khớp (Space), điều khiển kiểu SolidWorks, ViewCube |
| SOLIDWORKS | Tự kết nối phiên đang chạy hoặc tự khởi động; part feature gốc + custom properties; assembly đúng vị trí, có gear mate / rack-pinion mate; không ghi đè file; huỷ được giữa các bước; so thể tích và chiều xoắn sau khi dựng |
| App | File `.vgear`, undo/redo, backup + khôi phục, EN/VI, sáng/tối, CLI (`calc`, `sw-info`, `sw-build`), exe + bộ cài Inno Setup |

Đã đối chiếu: biên dạng với mô phỏng dao thanh răng (12 ca), cặp quay không chồng lấn (7 ca), số liệu KHK; trong SOLIDWORKS
thể tích lệch < 0.01 %, giao thoa của cặp ≈ 0, quay một bánh thì bánh kia quay đúng tỉ số và đúng chiều.

## Giới hạn đang có
- Kiểm bền: đã so với KISSsoft tutorial 8, ví dụ bộ hành tinh của KISSsoft (có vành răng), IS 4460 và trang xem trước của ISO 6336-3; **chưa có bản tiêu chuẩn đầy đủ**. Yβ theo
  bản 2006, KV không chặn trên, KFβ và YB theo quy phạm đăng kiểm dựa trên ISO 6336, bảng KHα theo bản 1996 (sửa 1998); **K1 cho cấp 9–11 chưa có nguồn nào để đối chiếu**. Nhựa và
  đồng là số ước lượng; vành răng không có góc lượn chân răng (hệ số 0) thì không tính uốn. Trước khi chế tạo chi tiết chịu lực cần người kiểm lại.
- Rãnh puli: chỉ MXL, XL theo tiêu chuẩn (số liệu từ ISO 5294, đã thu hồi; nay là ISO 19347). T và HTD theo catalogue (DIN 7721, ISO 13050 phải mua), GT2 không được hãng công
  bố nên lấy theo răng dây đai và thư viện mở. Số liệu xích lấy từ bản ISO 606:1982. Hãy in thử trước khi gia công.
- Lực dây đai và áp suất then hoa chỉ được tính, không kết luận đạt/không đạt (giới hạn do hãng đai hoặc vật liệu quyết định).
- Sổ tay tóm tắt và dẫn nguồn, không chép bảng của tiêu chuẩn; giới hạn chế tạo phải lấy từ bản tiêu chuẩn đang hiệu lực.
- Khi dựng dây chạy được: cần ≤ 300 răng/mắt, assembly đang ở phía trước và bảng Vulcan Gear đang bật; không có add-in (máy khác) thì dây
  đứng yên đúng chỗ. Ở vài vị trí hẹp (~4–10 % góc quay) SOLIDWORKS lật một răng đai, add-in dịch dây 0,013–0,026 bước để tránh.
  Xích số mắt lẻ không dựng được; đai trên 600 răng được dựng
  trơn. Trên puli nhỏ, răng đai trong mô hình thấp hơn thật một chút vì dây không uốn được như cao su.
- Task Pane: SOLIDWORKS chỉ tự nạp add-in đăng ký ở HKLM. Cài cho một tài khoản → bảng chỉ xuất hiện sau khi app kết nối; phần
  tự nạp của bản cài cho mọi người dùng **chưa thử** (cần quyền quản trị).
- SpaceMouse: đã thử phần nối với giao diện bằng driver giả lập, **chưa thử với thiết bị thật**.
- Chạy nhiều phiên SOLIDWORKS cùng lúc: một lần một phiên treo khi lưu part (không tái hiện được). Hãy dựng khi chỉ mở một phiên.
- DWG cần SOLIDWORKS; kích thước trong DWG là nét + chữ, trong DXF là kích thước thật.
- Mới chạy với SOLIDWORKS 2026 SP3.2; chưa thử bản 2027. Chưa in thử hay gia công thử.

## Tiếp theo
| Việc | Vì sao |
|---|---|
| In thử / gia công thử một cặp bánh răng và một puli mỗi họ đai, đo lại (công cụ: Hiển thị → Kiểm tra bánh đã gia công) | Chưa có số đo thật nào để xác nhận mô hình |
| Đối chiếu K1 cấp 9–11 với bản ISO 6336-1 đầy đủ (phải mua) | Phần duy nhất của bảng KV chưa có nguồn miễn phí |
| Thử bộ cài cho mọi người dùng (cần quyền quản trị), thử SpaceMouse thật | Các phần chưa kiểm được trên máy phát triển |
| Tạo git repo cho mã nguồn | Dự án duy nhất chưa có lịch sử và bản sao từ xa |

**Đã bỏ**: dây đai/xích chạy trong Motion Study không cần add-in. SOLIDWORKS không có mate nào nối vị trí trên đường dẫn với góc
quay của bánh; động cơ theo path mate chỉ có trong Motion Analysis (bản Premium).

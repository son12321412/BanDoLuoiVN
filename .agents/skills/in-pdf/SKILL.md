---
name: in-pdf
description: >-
  Plot một hoặc nhiều khung bản vẽ trong cùng một file AutoCAD (.dxf / .dwg) ra file PDF
  duy nhất với chuẩn khổ giấy (A3 ngang/dọc), căn chính giữa trang (CenterPlot), chọn đúng
  Plot Style (.ctb), ẩn khung viền ngoài dùng để bắt điểm plot và gộp toàn bộ các trang thành
  1 file PDF cùng thư mục với bản vẽ gốc. Kích hoạt khi người dùng yêu cầu "In PDF", plot nhiều
  bản vẽ DXF vào 1 file PDF, ẩn khung ngoài khi in, hoặc gõ /in-pdf.
---

# In PDF (`AutoCAD Plot` + Gộp nhiều bản vẽ thành 1 file PDF)

Quy trình chuẩn khi xuất **nhiều khung bản vẽ trong Model Space** của cùng một file AutoCAD (`.dxf` / `.dwg`) ra **một file `.pdf` nhiều trang** với độ nét vector cao, đúng màu `.ctb` và giữ nguyên bản vẽ gốc.

Tham khảo script gộp PDF chuẩn (chỉ dùng thư viện chuẩn Python, không cần cài gói ngoài) tại [merge_pdfs.py](./scripts/merge_pdfs.py).

## 1. Xác định bản vẽ đang mở & Ẩn khung chọn điểm plot (nếu yêu cầu)
1. **Kiểm tra file đang mở trong AutoCAD**:
   - Đọc `(getvar "DWGPREFIX")` + `(getvar "DWGNAME")` qua AutoCAD MCP (`system.execute_lisp`) để lấy đúng đường dẫn file đang mở trên đĩa.
   - **Thao tác trực tiếp trên đúng bản vẽ người dùng đang mở**, sau khi sửa nhớ lưu lại bằng `drawing.save` (`QSAVE`), **tuyệt đối không tạo file `.dxf`/`.dwg` phụ**.
2. **Ẩn khung viền ngoài chọn điểm plot (`Khung in`) khi in**:
   - Trường hợp mỗi bản vẽ có 2 khung lồng nhau (ví dụ khung bản vẽ trong `1610 × 1095` và khung viền ngoài `+10 mm` để bắt điểm chọn vùng in `1630 × 1115`):
     - Tạo (hoặc sử dụng) layer **`Khung in`** với thuộc tính **`Plottable = :vlax-false`** (`plot = 0`).
     - Chuyển toàn bộ các thực thể khung viền ngoài sang layer `Khung in` (`vla-put-Layer obj "Khung in"`), vẫn giữ layer bật (`LayerOn = :vlax-true`, `Freeze = :vlax-false`) để người dùng **vẫn nhìn thấy & bắt điểm bình thường trên màn hình AutoCAD nhưng không in ra PDF**.

## 2. Xác định tọa độ từng khung in (`Window`) & Thiết lập cấu hình in
1. **Xác định danh sách & thứ tự các bản vẽ**:
   - Quét các khung chọn điểm plot (trên `Khung in` hoặc khung ngoài cùng của từng bản vẽ) để lấy bounding box `((x_min y_min) (x_max y_max))`.
   - Sắp xếp theo thứ tự đọc chuẩn: **từ trên xuống dưới** (`y_max` giảm dần theo hàng), trong cùng một hàng sắp xếp **từ trái sang phải** (`x_min` tăng dần), tránh lộn xộn thứ tự trang.
2. **Kiểm tra Plotter, Khổ giấy & File màu `.ctb`**:
   - Dùng thiết bị in mặc định vector PDF của AutoCAD: `"DWG To PDF.pc3"`.
   - Khổ giấy **A3 in ngang**: ưu tiên `"ISO_full_bleed_A3_(420.00_x_297.00_MM)"` (hoặc `"ISO_A3_(420.00_x_297.00_MM)"` nếu không cần full bleed), `PlotRotation = ac0degrees`.
   - Chọn đúng **Plot Style Table** người dùng chỉ định (ví dụ `"gcad.ctb"` — nằm trong `PrinterStyleSheetPath` của AutoCAD, kiểm tra tồn tại trên đĩa thay vì chỉ phụ thuộc `(findfile ...)`).
   - Bật bắt buộc:
     - `(setvar "BACKGROUNDPLOT" 0)` (in đồng bộ để không trả về sớm khi chưa ghi xong file)
     - `(vla-put-PlotWithPlotStyles lay :vlax-true)`
     - `(vla-put-PlotWithLineweights lay :vlax-true)`
     - `(vla-put-CenterPlot lay :vlax-true)` (**đặt chính giữa khổ giấy**)
     - `(vla-put-UseStandardScale lay :vlax-true)` và `(vla-put-StandardScale lay acScaleToFit)`
     - `(vla-SetWindowToPlot lay pt1 pt2)` + `(vla-put-PlotType lay acWindow)`

## 3. Xuất từng trang PDF & Gộp thành 1 file PDF duy nhất
1. **Xóa trước các file PDF tạm cũ** (rất quan trọng: `vla-PlotToFile` trên `DWG To PDF.pc3` có thể âm thầm bỏ qua nếu file đích cùng tên đang tồn tại hoặc đang bị khóa).
2. Xuất từng khung bản vẽ ra các file tạm sạch trong thư mục `scratch/` (tuyệt đối không xả file tạm vào thư mục chứa file CAD của người dùng):
   - Ví dụ `scratch/p1.pdf`, `scratch/p2.pdf`, ..., `scratch/pn.pdf`.
3. **Gộp toàn bộ trang vào đúng 1 file PDF** bằng [merge_pdfs.py](./scripts/merge_pdfs.py):
   ```powershell
   python .agents/skills/in-pdf/scripts/merge_pdfs.py scratch/p1.pdf scratch/p2.pdf ... -o "<thư_mục_file_DXF>/<TênFile>.pdf"
   ```
   - File `.pdf` đầu ra đặt **cùng thư mục với file `.dxf`/`.dwg` gốc**.
   - Nếu gặp `PermissionError` khi ghi đè `.pdf`, kiểm tra và thông báo cho người dùng đóng file PDF đang mở trong trình đọc PDF trước khi ghi lại.

## 4. Kiểm tra Bắt buộc trước khi bàn giao
1. Dùng `read_file` mở trực tiếp file `.pdf` kết quả và **kiểm tra trực quan toàn bộ từng trang**:
   - Đúng số lượng trang và đúng thứ tự hàng/cột của các bản vẽ.
   - Đúng khổ giấy ngang A3, khung bản vẽ nằm chính giữa trang, không bị cắt lề.
   - Khung viền ngoài chọn điểm plot (`Khung in`) **hoàn toàn không xuất hiện** trên trang in.
   - Đúng màu sắc và độ đậm nét theo `.ctb` (ví dụ `gcad.ctb`), chữ và mũi tên sắc nét, không mờ/chói trên nền giấy trắng.
2. Xác nhận file `.dxf`/`.dwg` đang mở đã được lưu sạch (`drawing.save` / `QSAVE`) và thư mục chứa file của người dùng không có file rác ngoài file `.pdf` xuất ra.

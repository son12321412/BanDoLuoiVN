---
name: ket-hop-luoi
description: >-
  Đọc, đối chiếu hai sơ đồ lưới điện trong cùng một bản vẽ DXF (lưới tỉnh/khu vực chi tiết bên trái và lưới vùng/miền tham chiếu bên phải), đồng bộ bus number, thông số nhánh, gắn tiền tố "m" loại trùng cho bus/đường dây/nguồn/phụ tải và kiểm tra toàn hệ thống theo chuẩn PE.EXE / PSS/E-30.2. Kích hoạt khi người dùng yêu cầu "Kết hợp lưới", ghép 2 bản vẽ SDNL, kiểm tra trùng bus/đường dây/nguồn/tải giữa 2 sơ đồ, hoặc gõ /ket-hop-luoi.
---

# Kết hợp lưới (`SDNL Chi tiết` + `HTĐ Vùng/Miền` theo chuẩn `PE.EXE` / `PSS/E-30.2`)

Quy trình chuẩn khi người dùng ghép chung **2 sơ đồ lưới điện** vào cùng một file `.dxf` (thường gồm: **sơ đồ chi tiết tỉnh 500/220/110kV ở bên trái** và **sơ đồ lưới vùng/miền 500/220kV ở bên phải**), cần đồng bộ mã nút và loại bỏ trùng lặp để `PE.EXE` chạy đúng trên file gộp.

## 1. Nguyên tắc chung & Phân vùng đọc 2 bản vẽ
1. **Xác định ranh giới 2 bản vẽ theo tọa độ `X`**:
   - Quét toàn bộ thực thể `TEXT` / `MTEXT` chứa thẻ `PE.EXE` (`@`, `#`, `&`, `~`, `*`, `m...`, `M...`) và tách thành hai tập: **Bên Trái** (sơ đồ chi tiết, `x <= X_split`) và **Bên Phải** (sơ đồ vùng/miền tham chiếu, `x > X_split`).
2. **Bảo toàn bản vẽ tham chiếu bên Phải**:
   - Mọi chỉnh sửa chuẩn hóa mã nút, thông số dây dẫn hay đổi `busname` **chỉ áp dụng ở sơ đồ bên Trái** theo chuẩn của bên Phải.
   - Ở **bên Phải**, **KHÔNG sửa mã số gốc, thông số hay `busname`**, chỉ **thêm tiền tố chữ `m` thường** vào ngay đầu chuỗi bị trùng để vô hiệu hóa với `PE.EXE`.
3. **Dòng điều khiển (`*`, `**`)**:
   - Toàn file DXF gộp chỉ giữ **1 cặp dòng điều khiển `*` và `**` duy nhất** của bản vẽ vùng tổng thể (loại bỏ `*`, `**` dư ở lưới chi tiết để tránh xung đột tiêu đề/bus cân bằng khi `PE.EXE` đọc toàn file).
4. **Cập nhật trực tiếp trên file chỉ định**:
   - Sửa trực tiếp trên đúng file `.dxf` đang mở qua AutoCAD MCP (`system.execute_lisp` + `drawing.save` / `QSAVE`), **tuyệt đối không tạo file `.dxf` mới**.
   - Nếu file `.dxf` không đang mở và không khóa, cập nhật trực tiếp trên chính file đó.

---

## 2. Bước 1 — Đối chiếu & Đồng bộ Bus Number / Thông số bên Trái theo bên Phải

1. **Khớp Bus trùng trạm giữa 2 bên**:
   - Mọi trạm 500kV, 220kV xuất hiện ở cả Trái và Phải phải dùng **chính xác `bus_id` của bên Phải** (cập nhật đồng bộ `bus_id` tại tất cả thẻ `@`, `#` đường dây, `#` MBA `500/220`–`220/110`, `&`, `~` liên quan ở bên Trái).
   - Các bus chỉ có ở bên Trái (như toàn bộ lưới `110kV`, hoặc nhà máy/trạm riêng chưa có ở bên Phải) phải kiểm tra va chạm `bus_id` với toàn bộ bên Phải; nếu trùng mã với một trạm khác ở bên Phải thì **đổi sang mã trống trong đúng `Zone` của tỉnh đó** (giữ nguyên tên trạm).
   - Giữ tách biệt rõ giữa nút đầu nguồn và nút kế cận nếu trùng mã cũ (ví dụ tách `DoLuong220 -> 37202`, `QLuu52 -> 37205`, `ND.CongThanh -> 36503`, `DMT/MT.VucMau -> 37214`).
2. **Đồng bộ & làm sạch thông số nhánh (`#`) và nhãn dây (`DAY_DAN`)**:
   - Phát hiện và xóa các nhãn `#` hoặc `DAY_DAN` bị nhân đôi trên cùng một tuyến dây.
   - Đồng bộ mã tiết diện phân pha theo chuẩn lưới vùng: `2x330` → **`660`**, `2x400` → **`800`**, `4x400` (500kV) → **`1200`**.
   - Kiểm tra độ khớp giữa nhãn `#.../<L>/<S>/<N>` và nhãn vật lý `DAY_DAN` tương ứng (chiều dài `km`, số mạch `/1`, `/2`).
   - Với các khác biệt kịch bản giữa hai năm (ví dụ chiều dài `km` quy hoạch mới, công suất `~` / `&` năm `2030` vs `2035`), không tự ý ghi đè nếu trái với nhãn `DAY_DAN` cục bộ, mà tách riêng thành bảng đối chiếu để người dùng quyết định.
3. **Lập bảng so sánh Bus Number & Thông số thay đổi**:
   - Luôn trình bày bảng: `Tên trạm / Nhánh | Giá trị cũ (Trái) | Giá trị mới (đã sửa) | Giá trị đối chiếu (Phải) | Ghi chú` ngay sau khi cập nhật.

---

## 3. Bước 2 — Thêm tiền tố `"m"` vào phần tử trùng ở bản vẽ bên Phải

Vì `PE.EXE` bỏ qua mọi dòng text không bắt đầu bằng `@`, `#`, `&`, `~`, `*`, thêm chữ **`m`** viết thường ngay đầu các phần tử đang hoạt động (`@`, `#`, `&`, `~`) bị trùng ở bên Phải (**không thêm `m` chồng lên các dòng đã có sẵn tiền tố `m` hoặc `M` ở đầu**):

1. **Bus (`@` → `m@`)**:
   - Gắn `m` cho mọi bus `@<bus>/...` đang hoạt động ở bên Phải có cùng `<bus>` với một bus `@<bus>/...` bên Trái.
   - *Ngoại lệ*: Nếu bên Trái đã bỏ thanh cái `@` tại nút biên (`"ĐI ..."` / `"... ĐẾN"`) và chỉ nối đầu dây tới `<bus>`, thì **giữ nguyên `@<bus>` ở bên Phải** để đường dây bên Trái có điểm đấu nối.
2. **Đường dây & MBA (`#` → `m#`)**:
   - Gắn `m` cho mọi nhánh `#<u>-<v>/...` đang hoạt động ở bên Phải trùng cặp nút `{u, v}` với nhánh `#` đã vẽ ở bên Trái.
   - *Giữ nguyên* các nhánh `#` nối sang trạm ngoài phạm vi sơ đồ Trái hoặc các mạch liên kết mới chưa có bên Trái để đảm bảo lưới liên thông giữa 2 vùng.
3. **Nguồn phát (`&` → `m&`)**:
   - Gắn `m` cho mọi nguồn `&<bus>/...` đang hoạt động ở bên Phải thuộc một trong hai trường hợp:
     - Có cùng `<bus>` với nguồn `&` bên Trái; hoặc
     - Là nguồn tổng hợp đại diện tại trạm 220kV bên Phải mà toàn bộ các nhà máy con phía `110kV` của trạm đó đã được vẽ chi tiết ở bên Trái.
   - *Giữ nguyên* nguồn `&` tại trạm biên bên Phải nếu bên Trái không vẽ lưới 110kV hoặc không khai báo nguồn của trạm đó (tránh làm hụt nguồn khu vực lân cận).
4. **Phụ tải (`~` → `m~`)**:
   - Gắn `m` cho mọi phụ tải `~<bus>/...` đang hoạt động ở bên Phải thuộc một trong hai trường hợp:
     - Trùng trực tiếp trên cùng `<bus>` với phụ tải `~` bên Trái; hoặc
     - Là phụ tải tổng hợp tại trạm 220kV nội bộ tỉnh mà lưới phân phối `110kV` phía dưới đã được vẽ đầy đủ bên Trái.
   - *Giữ nguyên* phụ tải `~` tại nút biên tỉnh bạn nếu bên Trái không khai báo `~` và không vẽ lưới 110kV của trạm đó.

---

## 4. Bước 3 — Kiểm tra toàn hệ thống & Thống kê bàn giao

Sau khi lưu file `.dxf`, chạy kiểm tra tự động bằng Python trên toàn bản vẽ và liệt kê thống kê cho người dùng:
1. **Kiểm tra trùng lặp toàn file** (các phần tử đang hoạt động không có tiền tố `m`/`M`):
   - Đếm số bus `@` trùng mã (yêu cầu `= 0`). Liệt kê riêng (nếu có) các cặp bus khác mã/khác cấp áp nhưng trùng tên trạm để người dùng biết đây là hợp lệ.
   - Đếm số nhánh `#` trùng chuỗi hoặc trùng cặp nút `{u, v}` giữa Trái và Phải (yêu cầu `= 0`). Phân biệt và liệt kê riêng các cặp nút có từ 2 mạch song song trở lên nằm **trong cùng 1 vùng** với thông số tuyến `L`/`S` khác nhau.
   - Đếm số nguồn `&` và phụ tải `~` trùng trên cùng `<bus>` (yêu cầu `= 0`).
2. **Kiểm tra toàn vẹn tham chiếu & DXF**:
   - Mọi `<bus>` xuất hiện trong `#`, `&`, `~` đang hoạt động phải có đúng 1 bus `@<bus>` đang hoạt động tương ứng trong file (báo ngay các bus thiếu khai báo `@` do gõ nhầm mã hoặc thiếu nút).
   - Chạy `doc.audit()` đảm bảo `0` lỗi DXF.
3. **Thống kê bàn giao**:
   - Trình bày bảng liệt kê rõ các phần tử vừa gắn `m` (`m@`, `m#`, `m&`, `m~`), danh sách phần tử đã có sẵn `m`/`M` từ trước, và các ngoại lệ giữ nguyên tại nút biên.

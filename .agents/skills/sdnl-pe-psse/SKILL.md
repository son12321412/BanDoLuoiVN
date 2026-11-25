---
name: sdnl-pe-psse
description: >-
  Vẽ và chuẩn hóa bản vẽ Sơ đồ nguyên lý lưới điện (SDNL 500/220/110kV) sang định dạng
  AutoCAD DXF và AutoLISP theo chuẩn chương trình PE.EXE / PSS/E-30.2. Kích hoạt kỹ năng này
  khi người dùng yêu cầu "vẽ Sơ đồ nguyên lý theo dạng chuẩn hóa", "chuẩn hóa SDNL PE.EXE",
  hoặc gõ lệnh /sdnl-pe-psse.
---

# Chuẩn hóa Sơ đồ Nguyên lý Lưới điện (`PE.EXE` / `PSS/E-30.2`)

Quy trình chuẩn khi vẽ mới hoặc chuẩn hóa bản vẽ Sơ đồ nguyên lý lưới điện tỉnh/khu vực (cấp 500/220/110kV) sang bộ đôi **AutoCAD DXF** + **AutoLISP (`.lsp`)**.

Tham khảo code mẫu đầy đủ tại [build_pe_angiang_2030_v4.py](./examples/build_pe_angiang_2030_v4.py) và [define_pe_network.py](./examples/define_pe_network.py).

## 1. Lược bỏ phần tử thừa & Xóa khung cũ
- **Xóa khung viền & chú giải cũ**: Xóa toàn bộ khung viền bản vẽ (`KHUNG`), bảng chú giải cũ góc dưới trái và khung tên cũ góc dưới phải.
- **Đơn giản hóa trạm, phần tử biên `"Đi ...."` & mũi tên (`PHU_TAI` / `NGUON_PHAT` / `EXT`)**:
  - Bỏ toàn bộ máy biến áp `110/35-22kV` và các thanh cái trung áp.
  - Tại mỗi trạm nội bộ có phụ tải hoặc nguồn phát, vẽ **1 mũi tên trực giao (`0°`/`90°`) đặt tại chính giữa thanh cái (`(xc, yc)`)** và **cùng màu với layer thanh góp đấu nối vào** (`3` Xanh lá cho 500kV, `1` Đỏ cho 220kV, `5` Xanh dương cho 110kV).
  - **Riêng các phần tử biên `"Đi ...."` / `"... Đến"` (`EXT_LOAD` / `EXT_GEN`)**: **không vẽ thanh cái ở đó**; nối thẳng đầu dây vào mũi tên định hướng (`PHU_TAI` / `NGUON_PHAT` cùng màu cấp áp), khai báo đầy đủ nút bằng `@<bus>/<U>/<Name>`, nguồn/tải bằng `~`/`&`, và đặt **tên trạm (`ĐI ...` / `... ĐẾN`) ngay bên cạnh mũi tên** cho dễ nhìn.
  - **Phụ tải / Xuất tuyến biên** (layer `PHU_TAI`): đủ thân đuôi + đầu `SOLID` hướng vuông góc ra ngoài.
  - **Nguồn phát / Nhập tuyến biên** (layer `NGUON_PHAT`): đầu `SOLID` đặt **sát mép tại chính giữa thanh cái đấu nối** (hoặc đầu dây nối biên), đuôi `LINE` kéo thẳng vuông góc ra ngoài, mũi tên hướng vào.
- **Bỏ phần nối trung áp `22kV` ở trạm `220/110kV`**: Xóa toàn bộ cuộn dây/nhánh rẽ thứ 3 và thanh cái mini `22kV` của các MBA `220/110kV`, chỉ giữ nguyên ký hiệu **MBA 2 cuộn dây (`220kV` – `110kV`)**.
- **Bố trí xuất tuyến đối xứng qua trung điểm thanh cái**: Các lộ xuất tuyến đấu vào thanh cái phải được bố trí đối xứng hai bên qua trung điểm thanh cái (`(xc, yc)` — nơi đặt mũi tên phụ tải/nguồn phát), tránh dồn lệch hẳn về một đầu thanh cái hoặc dư phần thanh cái trống kéo dài.
- **Đường dây trực giao, nét liền & Cầu nhảy giao chéo (`ARC` bán nguyệt)**: Chuyển toàn bộ sang nét liền (`CONTINUOUS`); **toàn bộ các tuyến dây chỉ chạy song song hoặc vuông góc (`0°`/`90°`), tuyệt đối không để đoạn dây hay mũi tên bị xiên, chéo hoặc nghiêng**. Tại mọi điểm 2 đoạn dây cắt ngang nhau (`+`) mà không đấu nối điện, **cắt hở đoạn dây ngang `[xc - 2.0, xc + 2.0]` và thêm cung `ARC` bán nguyệt hướng lên** (`center = (xc, yc)`, `r = 2.0`, `0° → 180°`, cùng layer/màu với dây ngang) để bản vẽ rõ ràng, không nhầm thành nút giao.
- **Cắt bỏ đoạn dây ở giữa tại các trạm đấu chuyển tiếp & đoạn có dấu `"X"`/`"XX"`**:
  - Xóa ký hiệu `"X"`/`"XX"` và **chỉ cắt bỏ đúng đoạn dây giới hạn giữa 2 điểm chứa dấu X/XX** (tuyệt đối không xóa cả tuyến dây).
  - Tại các trạm đấu chuyển tiếp kiểu cầu/rẽ chữ U (có 2 nhánh nối từ đường dây vào 2 đầu thanh cái trạm), **bắt buộc cắt bỏ đoạn dây nối thẳng ở giữa hai nhánh rẽ đó** để dòng điện truyền qua thanh cái trạm theo đúng sơ đồ nguyên lý, không giữ đoạn dây đi tắt ngang qua phía trên thanh cái.
- **Xóa nhãn điện áp & công suất cũ**:
  - Xóa toàn bộ chữ điện áp tại thanh cái/MBA (`220kV`, `110kV`, `35kV`, `22kV`, `24kV`, `220/110/24kV`, `110/22kV`, `MVA`, `kV`).
  - Xóa toàn bộ nhãn công suất đặt `MVA` / `MWp` / `MW` tại trạm phụ tải, trạm 220/110kV và các nhà máy điện.

## 2. Kiểu chữ (`Text Style`), Màu Layer & Tô đặc (`SOLID`)
- Khai báo 3 text style chuẩn trong cả DXF và AutoLISP:
  - `VN_STYLE` -> `arial.ttf` (chữ thường Unicode)
  - `VN_BOLD` -> `arialbd.ttf` (Arial Bold — dùng cho toàn bộ tên trạm và thông số chuẩn hóa `PE.EXE`)
  - `VN_TIMES_BOLD` -> `timesbd.ttf` (Times New Roman Bold — dùng cho tiêu đề chính bản vẽ)
- Bảng layer & màu chuẩn:
  - `LINE_220`: màu `1` (Đỏ), `CONTINUOUS`
  - `LINE_110`: màu `5` (Xanh dương), `CONTINUOUS`
  - `TRAM_500`: màu `3` (**Xanh lá**), `CONTINUOUS`
  - `PHU_TAI`: màu `5` (Xanh dương), `CONTINUOUS` (mũi tên hướng ra đặt tại chính giữa thanh cái và cùng màu layer thanh góp đấu nối: `3` cho 500kV, `1` cho 220kV, `5` cho 110kV)
  - `NGUON_PHAT`: màu `3` (Xanh lá), `CONTINUOUS` (thân & đầu mũi tên đặt tại chính giữa thanh cái, đầu chạm sát mép thanh cái và cùng màu layer thanh góp đấu nối: `3` cho 500kV, `1` cho 220kV, `5` cho 110kV)
  - `TEXT_SUBSTATION`: màu `7` (**Trắng**), `CONTINUOUS`
  - `TEXT_INFO`: màu `7` (**Trắng**), `CONTINUOUS` (toàn bộ nhãn `@`, `#`, `~`, `&` hiển thị **màu trắng `7`**, dùng kiểu chữ **`VN_BOLD`, `h = 4.0`**)
  - `DAY_DAN`: màu **`32` (Cam đất / Nâu cam, `RGB 165, 82, 0`)**, `CONTINUOUS` (**bắt buộc dùng màu dễ đọc trên cả nền tối AutoCAD lẫn nền giấy trắng khi in `.ctb` như `gcad.ctb`**, không dùng màu vàng nhạt `2` và **không trùng với màu trắng `7`, tím `6` hay các màu dây `110/220/500kV` (`5/1/3`)**; riêng 2 dòng điều khiển `*`, `**` giữ màu trắng `7`)
  - `MUI_TEN`: màu `7`, từng mũi tên đặt màu theo cấp điện áp (`3` Xanh lá cho 500kV, `1` Đỏ cho 220kV, `5` Xanh dương cho 110kV; **mũi tên dòng truyền MBA đặt màu tím `6`** gồm **cả thân đuôi `LINE` + đầu tam giác `SOLID`** với kích thước `L_ahead = 1.5, L_back = 1.1, W_half = 1.05` so với `2.5 / 1.8 / 1.65`).
  - `TIEU_DE`: màu `7` (Trắng), `CONTINUOUS`
  - `Khung in` (`plot = 0`): dùng cho khung viền ngoài chọn điểm plot (`1630 × 1115`, offset `+10 mm` quanh khung bản vẽ) để vẫn hiển thị bắt điểm trên màn hình nhưng **không in ra giấy/PDF**.
- **Tô đặc mũi tên**: Bắt buộc bật `(setvar "FILLMODE" 1)` trong AutoLISP và vẽ đầu mũi tên bằng thực thể **`SOLID`** (tuyệt đối không dùng `LWPOLYLINE` rỗng) cho toàn bộ mũi tên phụ tải (`PHU_TAI`), nguồn phát (`NGUON_PHAT`) và mũi tên hướng dòng công suất đường dây & MBA (`MUI_TEN`).

## 3. Quy ước Chuẩn hóa Phần tử `PE.EXE` (`PSS/E-30.2`)
Toàn bộ các thẻ thông số công suất/điện áp (`@`, `~`, `&`, `#`) đều **in đậm (`VN_BOLD`, `h = 4.0`, màu `7`)**, còn **thông số dây dẫn (`AC...`, `ACSR...`, v.v.) dùng `VN_STYLE`, `h = 2.6`, màu `32` (Cam đất)**:

1. **Dòng điều khiển** (đặt góc trên trái, `h = 3.2`, màu trắng `7`):
   - `*<TênKhuVực-Năm>/<chỉ_số_miền>/<k_tải_1>/<k_tải_2>` (Bắc=`1`, Trung=`2`, Nam=`3`; mặc định `0/0`, ví dụ `*AnGiang-2030/3/0/0`).
   - `**<cosφ>/<bus_cân_bằng>/<U_cân_bằng>` (ví dụ `**0.95/63202/220` đặt nút cân bằng tại thanh cái 220kV chính).
2. **Tên thanh cái / Nút (`@<bus>/<U>/<Name>`)**:
   - Đổi sang **màu trắng (`color = 7`)**, **in đậm (`VN_BOLD`, `h = 4.0`)**, giữ phương **nằm ngang (`0°`)** và căn lề trái-giữa (**`align = "ML"`**).
   - **Với thanh cái ngang**: ưu tiên đặt **sát bên phải ngoài cùng của thanh cái** (ngang tâm dọc `yc`, cách đầu mút phải `~1.0–2.0 mm`). Khi đầu phải có xuất tuyến đấu gần hoặc chữ kế cận, **giữ nguyên ở đầu phải (`ML`) và dịch dọc nhẹ lên trên (`dy ≈ +3.0..+5.2 mm`) hoặc xuống dưới (`dy ≈ -3.0..-3.5 mm`)** để tách hẳn khỏi thanh cái và dây; chỉ chuyển sang **đầu bên trái** thanh cái khi phía phải bị thanh cái trạm khác áp sát.
   - **Với thanh cái đứng**: giữ chữ **nằm ngang (`0°`, `ML`)** (không xoay `90°`), chọn vị trí thoáng nhất quanh thanh cái: ưu tiên **(a)** đặt phía trên đầu mút trên thanh cái (`dy ≈ +4.2..+4.7 mm` trên đỉnh, hơi lùi trái `dx ≈ -10..-11 mm` vắt qua đầu thanh cái), **(b)** sát bên phải ở vùng đầu dưới/khoảng trống dọc thanh cái (`dx ≈ +2.0..+2.4 mm`), hoặc **(c)** vùng trống bên trái thanh cái khi bên phải kẹt MBA/xuất tuyến.
   - `<bus>`: 5 chữ số (`Zone` 2 số theo bảng 68 vùng chuẩn `PE.EXE`: `11–73` tỉnh/TP VN, `74–78` liên kết ngoài nước — ví dụ `11`=Hà Nội, `18`=Ninh Bình, `36`=Thanh Hóa, `37`=Nghệ An, `38`=Hà Tĩnh, `63`=An Giang, `75`=Bắc Lào... + mã cấp áp `5xx`=500kV, `2xx/4xx`=220kV, `1xx/3xx`=110kV). Không dùng mã giả như `99xxx`.
   - `<U>`: điện áp cơ bản (`500`, `220`, `110`).
   - `<Name>`: ASCII không dấu, **$\le 12$ ký tự**, duy nhất trong toàn sơ đồ.
   - **Phân loại tiền tố nguồn điện trong `<Name>` (áp dụng mọi cấp `500 / 220 / 110kV` tại các bus nguồn `&`)**:
     - Điện mặt trời: **`MT.`** (ví dụ `MT.KheGo`, `MT.VucMau` — không dùng `DMT.`).
     - Thủy điện: **`TD.`** (ví dụ `TD.HuaNa220`, `TD.BanVe220`, `TD.BanMong`).
     - Nhiệt điện: **`ND.`** (ví dụ `ND.NghiSon5`, `ND.NghiSon52`, `ND.CongThanh`).
     - Điện gió: **`DG.`** (ví dụ `DG.KyAnh`, `DG.BT1`).
     - Điện khí LNG: **`LNG.`** (ví dụ `LNG.QLap`).
     - *(Các nút biên liên kết không phải một nhà máy cụ thể như `HaTinhDen` giữ nguyên tên địa danh/biên.)*
3. **Cụm Phụ tải (`~`), Nguồn phát (`&`) & Tên trạm (`TEXT_SUBSTATION`)**:
   - Bố trí xếp nối tiếp thẳng trục cùng phía hướng mũi tên `(aox, aoy)` theo thứ tự: **Thanh cái → Mũi tên tô đặc (`SOLID`) → Nhãn `~<bus>/<P>` (hoặc `&<bus>/<P+Q>`) → `TÊN TRẠM / NHÀ MÁY`** (giữ phương nằm ngang `0°`, căn giữa `MiddleCenter`). Trường hợp đầu trục mũi tên bị đường dây/biên giới hạn, đặt `TÊN TRẠM` ngay sát mép ngoài `~`/`&` về phía khoảng trống gần nhất của cụm trạm.
   - **Căn thẳng hàng tên & công suất trạm**:
     - Xóa bỏ khoảng trắng thừa đầu/cuối chuỗi tên trạm.
     - Với cụm trạm mũi tên đứng, căn tâm công suất (`~`/`&`) và tên trạm **thẳng trục đứng theo tâm mũi tên (`x = x_mũi_tên`)**, giữ khoảng cách tâm-tới-tâm đều đặn **`7.2 mm`** giữa công suất và tên trạm (tự tách nhẹ ngang `~3.5 mm` nếu hai tên trạm kế cận quá gần để không chạm chữ).
     - Đồng bộ cao độ `(y_công_suất, y_tên_trạm)` để **các trạm nằm trên cùng một hàng ngang thẳng hàng nhau** khi không bị dây/nhãn khác chắn.
   - Phụ tải `~<bus>/<P>`: mặc định lấy `~80%` tổng MBA năm tính toán (**màu trắng `7`**, **in đậm `VN_BOLD`**, **`h = 4.0`**).
   - Nguồn phát `&<bus>/<P+Q>`: lấy `~80% MWp`, $Q \approx P \cdot \tan(\arccos(0.95))$ (**màu trắng `7`**, **in đậm `VN_BOLD`**, **`h = 4.0`**).
   - `TÊN TRẠM` trên layer `TEXT_SUBSTATION`: **MÀU TRẮNG (`7`), VIẾT HOA TẤT CẢ, IN ĐẬM (`VN_BOLD`)**.
     - Trạm `110/35kV` / Nhà máy 110kV / Nút biên: **`h = 5.5`**, đặt ngay ngoài cụm nhãn công suất (`~`/`&`), thẳng hàng theo từng dãy trạm.
     - **Trạm `220/110kV` & `500/220kV`**: **`h = 8.5`** (`VN_BOLD`, màu trắng `7`), đặt ngay trong khoảng trống sát cạnh cụm MBA 2 cuộn dây / thanh cái chính.
4. **Máy biến áp 2 cuộn dây (`#<HV>-<LV>/<MVA>/<tap>/<số_MBA>`) & Mũi tên dòng truyền MBA**:
   - Dựng lại **ký hiệu MBA 2 cuộn dây chuẩn** gồm 2 vòng tròn (`CIRCLE`, `r = 2.95`) giao nhau nối khít cực trên/dưới (cuộn cao: `TRAM_500` màu xanh lá `3` hoặc `LINE_220` màu đỏ `1`; cuộn hạ: `LINE_220` màu đỏ `1` hoặc `LINE_110` màu xanh dương `5`) và dọn sạch các nét cuộn cũ bị vỡ/nhánh `22kV` thừa.
   - Thông số MBA `#<HV>-<LV>/...`: **màu trắng (`color = 7`)**, **in đậm (`VN_BOLD`)**, **`h = 4.0`**, đặt sát bên cạnh ký hiệu MBA / mũi tên màu tím. **Với TBA `220/110kV` và `500/220kV` có mũi tên màu tím hướng đứng (`↓`/`↑`), ưu tiên xoay dòng `#<HV>-<LV>/...` nghiêng `90°` dọc sát bên cạnh mũi tên màu tím** khi hai bên hông MBA thoáng; nếu hông vướng dây/tên trạm mà đầu dưới hoặc khoảng trống ngang ngay cạnh mũi tên tím thoáng (như cụm `500kV Nghi Sơn`, `Đô Lương`), có thể **giữ `#` nằm ngang `0°`** tại khe trống sát cụm MBA đó. Các TBA có mũi tên màu tím hướng ngang giữ `#` nằm ngang `0°`.
   - Thêm **mũi tên dòng truyền MBA màu tím (`color = 6`, layer `MUI_TEN`)** gồm **đầy đủ thân đuôi (`LINE`, dài `~4.1 mm`) nối liền đầu tam giác tô đặc (`SOLID`: `L_ahead = 1.5, L_back = 1.1, W_half = 1.05`)**, đặt song song bên cạnh cụm 2 vòng tròn từng MBA theo chiều từ cao áp → hạ áp (`500kV -> 220kV` và `220kV -> 110kV`).
   - Công suất `220/110kV` hợp lệ theo `PE.EXE`: `63, 125, 250, 400` (hoặc tổ hợp `188, 375, 625`); `tap` từ `0.45 ÷ 0.55` (mặc định `0.5`).
5. **Nhánh đường dây (`#<bus_đầu>-<bus_cuối>/<L_km>/<S_code>/<số_mạch>`) & Mũi tên dòng công suất (`MUI_TEN`)**:
   - **Đường dây mạch kép (`2` mạch) hoặc nhiều mạch (`6` mạch) cùng thông số `(u, v, L, S)`**: Trên bản vẽ vẫn giữ nguyên hình học **các nhánh dây song song** (ví dụ `34102 - 34112` vẽ 2 nhánh song song, `32102 - 99103` vẽ 6 nhánh song song) để thể hiện đúng sơ đồ thực tế và cân đối thanh cái, **nhưng CHỈ GHI DUY NHẤT `1` dòng thông số `#<u_bus>-<v_bus>/<L>/<S>/<số_mạch>`** (ví dụ `#34102-34112/10/300/2`, đặt trên một nhánh song song; **tuyệt đối xóa/không lặp dòng `#` thứ 2** trên nhánh song song còn lại vì `PE.EXE` sẽ hiểu nhầm thành $2 + 2 = 4$ mạch khi nhập vào `PSS/E`). Trường hợp hai tuyến độc lập khác thông số (`L`, `S`, hoặc đi đường riêng) mới ghi riêng từng dòng `#` (`/1` hoặc `/2`). Trường cuối `/<số_mạch>` luôn biểu thị số mạch vật lý (`1`, `2`, `4`, `6`).
   - Trên mỗi nhánh đường dây đặt 1 mũi tên đặc (`SOLID`, layer `MUI_TEN`, `L_ahead = 2.5, L_back = 1.8, W_half = 1.65`) hướng **thuận theo chiều từ `bus đầu` → `bus cuối`** (chiều truyền tải từ nguồn/500kV/220kV → 110kV → phụ tải).
   - Bảng mã tiết diện `S_code` chuẩn `PE.EXE` (ĐZ 110-220kV trên không): `150, 185, 240, 300, 400` (hoặc `2x185`), `500` (`2x240`), `660` (`2x330`), `800` (`2x400`); cáp ngầm 110kV: `801, 1001, 1201`; cáp ngầm 220kV: `1601`; ĐZ 500kV: `1200`. **Lưu ý kiểm tra đồng bộ**: chiều dài `L_km`, số mạch `/N` và mã `S_code` (`660`, `800`, `1200`) trong `#` phải khớp nhất quán với nhãn vật lý trên layer `DAY_DAN` (`2xACSR330 -> 660`, `2xACSR400 -> 800`, `4xACSR400 -> 1200`).
   - **Định vị & hiển thị nhãn TLCS đường dây `#<bus_đầu>-<bus_cuối>/...`**: **màu trắng (`color = 7`)**, **in đậm (`VN_BOLD`)**, **`h = 4.0`**. Định vị ghép đôi `1-1` đúng nhánh dây nối giữa 2 bus và mũi tên `MUI_TEN` tương ứng:
     - **Đoạn dây thoáng**: đặt sát gần mũi tên (`dw ≈ 3.5–5.2 mm` vuông góc dây) — với đường dây ngang (`0°`) **ưu tiên chính giữa phía trên (`+`) mũi tên**, chuyển sang **phía dưới (`-`)** nếu ngay phía trên bị đường dây song song khác đi sát; với đường dây đứng đặt xoay `90°` ngay cạnh mũi tên.
     - **Bó nhiều đường dây song song sát nhau (hành lang hẹp)**: tuyệt đối không dồn nhiều `#` thẳng cột gần mũi tên gây đè dây; **dịch so le bậc thang dọc theo tuyến dây (`dx ≈ ±12..38 mm` trên dây ngang, hoặc lệch `dy` trên dây đứng)** và **áp sát mặt thoáng của đúng mạch dây đó (`dw ≈ 2.2–4.8 mm`)** để phân biệt rõ từng nhánh.
   - **Nhãn mô tả dây vật lý (`DAY_DAN`: `ACSR-...`, `AC...`, `ACKP-...`, `ALMELEC-...`, `XLPE-...`)**: **màu Cam đất (`ACI 32`, khác màu trắng `7`, tím `6` và màu dây `110/220/500kV`)**, **`h = 2.6`** (`VN_STYLE`):
     - Đặt **ôm sát đoạn dây thẳng** (`dw ≈ 2.0–3.3 mm` tính tới tim dây — gần dây hơn nhãn `#`), xoay song song đúng theo chiều đoạn dây (`0°` ngang / `90°` đứng).
     - **Tách xa khỏi cụm `#` + mũi tên `MUI_TEN` dọc theo tuyến dây (`~20–90 mm` trượt dọc đoạn thẳng hoặc sang cạnh đứng/ngang còn trống của chính lộ dây đó)** thay vì chồng hai chữ `#` và `DAY_DAN` sát nhau cùng một vị trí khi hành lang hẹp; chỉ đặt phía đối diện ngay dưới/cạnh `#` và mũi tên khi tuyến dây ngắn và phía đối diện hoàn toàn trống.

## 4. Khung Tiêu đề & Bảng kết quả PSS/E (layer `TIEU_DE`, màu trắng `7`)
Gộp gọn thành **1 khối khung chữ nhật thống nhất cân đối** đặt ở góc trên-trái bên trong khung bản vẽ (`(fx0 + 30, fy0 + 935) -> (fx0 + 740, fy0 + 1071)`, kích thước `710 × 136`, viền ngoài `LWPOLYLINE` nét đậm `ConstantWidth = 1.2`), chia cấu trúc rõ ràng:
- **Hàng tiêu đề trên** (`dy = 1025..1071`, có đường phân cách ngang ở `dy = 1025`):
  - Tiêu đề chính (`VN_TIMES_BOLD`, **`h = 14.0`**, `MiddleCenter` tại `(fx0 + 385, fy0 + 1048)`): `HỆ THỐNG ĐIỆN KHU VỰC <TÊN TỈNH/KHU VỰC> NĂM <NĂM>`.
- **Nửa dưới chia 2 vùng** (`dy = 935..1025`, đường ngăn dọc chính ở `dx = 390`):
  - **Vùng trái** (`dx = 30..390`): 3 dòng thông tin chế độ (`VN_BOLD`, **`h = 8.5`**, `MiddleLeft` tại `dx = 48`, các cao độ `dy = 1002 / 980 / 958`): `- Nguồn điện:`, `- Phụ tải:`, `- Chế độ vận hành:`.
  - **Vùng phải — Bảng `2 × 2` (`Pmax` & `Tổn thất`)** (`dx = 390..740`, ngăn ngang `dy = 980`, ngăn dọc nhãn/giá trị `dx = 575`):
    - Hàng 1 (`dy = 1002.5`): **`Pmax Hệ thống`** (`VN_BOLD`, **`h = 8.5`**, `MiddleLeft` tại `dx = 408`) | `$` (`VN_BOLD`, **`h = 9.5`**, `MiddleRight` tại `dx = 722`).
    - Hàng 2 (`dy = 957.5`): **`Tổn thất hệ thống`** (`VN_BOLD`, **`h = 8.5`**, `MiddleLeft` tại `dx = 408`) | `!` (`VN_BOLD`, **`h = 9.5`**, `MiddleRight` tại `dx = 722`).
    *(Giữ nguyên ký tự đặt chỗ `$`, `!` và tiền tố `- ...: ` để script `PSSEtoCAD` thay thế tự động, tự động căn lề phải thẳng hàng qua `TextAlignmentPoint`).*

## 5. Kiểm tra & Bàn giao Bắt buộc
1. Kiểm tra tự động bằng Python: `doc.audit()` = `0` lỗi, mạng lưới liên thông hoàn toàn (0 nút cô lập), **100% đoạn dây truyền tải & mũi tên thanh cái trực giao tuyệt đối (`dx == 0` hoặc `dy == 0`, không xiên/chéo)**, 100% tên bus ASCII $\le 12$ ký tự và duy nhất, cân bằng ngoặc `.lsp` = `0`, mã hóa chuỗi tiếng Việt trong `.lsp` bằng `\U+XXXX`, kiểm tra không còn chữ màu vàng (`ACI 2`) khó nhìn trên bản vẽ.
2. **Cập nhật trực tiếp trên đúng file `.dxf` người dùng chỉ định — TUYỆT ĐỐI không tạo file `.dxf` mới** (không tự ý sinh `_v2.dxf`, `_R2.dxf` hay bản sao mới):
   - Khi file `.dxf` đang mở/bị khóa trong AutoCAD (`PermissionError` trên đĩa), ưu tiên sửa **trực tiếp trên phiên AutoCAD đang mở qua AutoCAD MCP** (`entity`, `system.execute_lisp`) và lưu (`drawing.save` / `QSAVE`) đè lên đúng file đó.
   - Nếu không kết nối được AutoCAD MCP trong lúc file bị khóa, báo rõ tên file đang bị khóa để người dùng đóng file rồi ghi đè trực tiếp, tuyệt đối không đẻ thêm file mới.
3. Xuất ảnh PNG toàn bản vẽ + các vùng zoom chi tiết (hoặc xuất PDF), dùng `read_file` kiểm tra trực quan không chồng lấn chữ và mũi tên trước khi kết thúc.
4. **Khi kết hợp lưới tỉnh với sơ đồ lưới vùng/miền trong cùng một file DXF**: chuyển sang kích hoạt skill [ket-hop-luoi](../ket-hop-luoi/SKILL.md) (**Kết hợp lưới**).
5. **Khi plot nhiều bản vẽ / nhiều khung trong cùng file `.dxf`/`.dwg` ra 1 file PDF duy nhất** (ẩn khung chọn điểm plot, dùng `.ctb`, khổ A3 ngang/dọc căn giữa): chuyển sang kích hoạt skill [in-pdf](../in-pdf/SKILL.md) (**In PDF**).

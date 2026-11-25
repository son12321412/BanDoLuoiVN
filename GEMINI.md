# Quy tắc vẽ Sơ đồ nguyên lý lưới điện chuẩn hóa (PE.EXE / PSS/E-30.2)

Khi người dùng yêu cầu vẽ **Sơ đồ nguyên lý lưới điện** (SDNL) theo dạng chuẩn hóa, chuẩn hóa bản vẽ lưới điện sang `PE.EXE` / `PSS/E-30.2`, hoặc gọi lệnh `/sdnl-pe-psse`:

- **Bắt buộc** đọc và tuân thủ đầy đủ quy chuẩn trong skill [sdnl-pe-psse](.agents/skills/sdnl-pe-psse/SKILL.md).
- **Cập nhật trực tiếp trên đúng file `.dxf` người dùng chỉ định, tuyệt đối không tạo thêm file mới** (nếu file đang mở trong AutoCAD, chỉnh sửa trực tiếp qua AutoCAD MCP và `QSAVE` ngay trên file đó).
- Chỉ dùng file tham khảo trong `.agents/skills/sdnl-pe-psse/examples/` làm mẫu bố cục, lớp layer, kiểu chữ (`VN_STYLE`, `VN_BOLD`, `VN_TIMES_BOLD`), tô đặc mũi tên `SOLID` (`FILLMODE = 1`), và quy trình kiểm tra tự động (`doc.audit()`, liên thông đồ thị, cân bằng ngoặc `.lsp`, kiểm tra PNG bằng `read_file`).

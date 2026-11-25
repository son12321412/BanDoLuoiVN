"""Define and validate the complete An Giang 2030 PE.EXE / PSS/E-30.2 network model on R2 geometry."""
import math
import re
from collections import defaultdict, deque
import ezdxf

R2_DXF = r"c:\Users\haunt\Desktop\IE\Gemini CLI\SDNL_An_Giang_2030_R2.dxf"

# WORD PE.EXE constraints
VALID_U_BASE = {110, 220, 500}
VALID_XFMR_MVA_220_110 = {63, 125, 250, 400, 188, 375, 625}
VALID_S_110_220 = {150, 185, 240, 300, 400, 500, 660, 800, 801, 1001, 1201}

# Complete 76-bus list:
# (bus_id, u_base, pe_name<=12, vn_label, role, bar_box, mva_or_mwp)
# bar_box = (x1, y1, x2, y2) of the busbar in SDNL_An_Giang_2030_R2.dxf
BUSES = [
    # --- 220kV Substation Buses (8) ---
    (67209, 220, "PhuQuoc220",  "PHÚ QUỐC 220",   "220", (149.72, 725.53, 182.70, 726.83), 500),
    (67202, 220, "KienBinh220", "KIÊN BÌNH 220",  "220", (312.89, 728.24, 357.66, 729.54), 500),
    (63201, 220, "ChauDoc220",  "CHÂU ĐỐC 220",   "220", (554.18, 728.24, 599.07, 729.54), 500),
    (63203, 220, "CThanh220",   "CHÂU THÀNH 220", "220", (658.33, 724.47, 704.86, 725.77), 250),
    (63204, 220, "ChoMoi220",   "CHỢ MỚI 220",    "220", (743.04, 724.47, 763.43, 725.77), 250),
    (63202, 220, "LXuyen220",   "LONG XUYÊN 220", "SLACK", (916.47, 728.24, 961.35, 729.54), 500),
    (67203, 220, "RachGia220",  "RẠCH GIÁ 220",   "220", (471.95, 401.44, 525.55, 402.73), 500),
    (67201, 220, "AnBien220",   "AN BIÊN 220",    "220", (772.49, 398.73, 805.48, 400.02), 500),

    # --- 110kV Buses inside 220/110kV Substations (8) ---
    (67102, 110, "PhuQuoc110B", "TC PHÚ QUỐC 110",    "110_220", (146.89, 693.03, 227.47, 694.44), 0),
    (67101, 110, "KienBinh110", "KIÊN BÌNH 110",      "110_220", (275.90, 693.03, 409.50, 694.44), 0),
    (63101, 110, "ChauDoc110B", "CHÂU ĐỐC 110",       "110_220", (517.30, 693.03, 615.92, 694.44), 0),
    (63102, 110, "CThanh110B",  "CHÂU THÀNH 110",     "110_220", (668.81, 692.08, 713.58, 693.39), 0),
    (63103, 110, "ChoMoi110B",  "CHỢ MỚI 110 (220)",  "110_220", (737.27, 692.08, 794.29, 693.39), 0),
    (63104, 110, "LXuyen110B",  "LONG XUYÊN 110 (220)", "110_220", (882.30, 693.03, 967.12, 694.44), 189),  # NC LX2 = 189 MVA
    (67105, 110, "RachGia110",  "RẠCH GIÁ 110",       "110_220", (434.95, 366.23, 568.55, 367.52), 0),
    (67106, 110, "AnBien110B",  "AN BIÊN 110 (220)",  "110_220", (742.22, 366.23, 850.25, 367.52), 0),

    # --- 110kV Substations / PV Plants (49) ---
    (67109, 110, "DuongTo",     "DƯƠNG TƠ",           "LOAD", (43.45, 606.11, 61.11, 607.42), 63),
    (67108, 110, "BaiTruong",   "BÃI TRƯỜNG",         "LOAD", (85.27, 606.11, 102.94, 607.42), 63),
    (67107, 110, "NamPhuQuoc",  "NAM PHÚ QUỐC",       "LOAD", (126.15, 605.18, 143.82, 606.47), 126),
    (67112, 110, "PhuQuoc110",  "PHÚ QUỐC 110",       "LOAD", (204.74, 604.94, 222.41, 606.24), 126),
    (67113, 110, "HaTien",      "HÀ TIÊN",            "LOAD", (264.47, 604.94, 290.62, 606.24), 80),
    (67110, 110, "BacPhuQuoc",  "BẮC PHÚ QUỐC",       "LOAD", (165.30, 527.30, 183.10, 528.60), 126),
    (67111, 110, "GanhDau",     "GÀNH DẦU",           "LOAD", (206.40, 527.30, 224.10, 528.60), 126),
    (67118, 110, "KCN.KL2",     "KCN KIÊN LƯƠNG 2",   "LOAD", (372.03, 636.97, 394.77, 638.27), 63),
    (67116, 110, "XM.Holcim",   "XM HOLCIM",          "LOAD", (349.30, 580.20, 369.20, 581.50), 80),
    (67117, 110, "HonChong",    "HÒN CHÔNG",          "LOAD", (324.90, 568.50, 343.50, 569.80), 25),
    (67115, 110, "KienLuong",   "KIÊN LƯƠNG",         "LOAD", (249.20, 522.70, 276.80, 524.00), 30),
    (67114, 110, "KienLuong2",  "KIÊN LƯƠNG 2",       "LOAD", (305.50, 522.70, 323.10, 524.00), 65),
    (67119, 110, "HonDat",      "HÒN ĐẤT",            "LOAD", (362.10, 522.70, 380.80, 524.00), 80),
    (67128, 110, "GiangThanh",  "GIANG THÀNH",        "LOAD", (252.33, 439.13, 270.83, 440.42), 40),
    (67121, 110, "KCN.TLoc",    "KCN THẠNH LỘC",      "LOAD", (440.36, 410.85, 453.09, 411.69), 40),
    (63122, 110, "ChauDoc110",  "CHÂU ĐỐC",           "LOAD", (466.29, 694.32, 484.91, 695.63), 126),
    (63127, 110, "MyPhu",       "MỸ PHÚ",             "LOAD", (635.95, 677.01, 654.56, 678.31), 40),
    (63140, 110, "ChoVam",      "CHỢ VÀM",            "LOAD", (813.38, 692.44, 831.99, 693.74), 40),
    (63141, 110, "AnChau",      "AN CHÂU",            "LOAD", (844.25, 662.53, 872.64, 663.82), 126),
    (63136, 110, "VinhBinh",    "VĨNH BÌNH",          "LOAD", (688.14, 616.72, 689.44, 635.32), 40),
    (63137, 110, "MyAn",        "MỸ AN",              "LOAD", (792.52, 620.96, 793.82, 636.39), 40),
    (63124, 110, "PhuChau",     "PHÚ CHÂU",           "LOAD", (435.06, 608.24, 461.70, 609.53), 80),
    (63125, 110, "LeChanh",     "LÊ CHÁNH",           "LOAD", (473.13, 604.47, 491.74, 605.76), 40),
    (63126, 110, "AnPhu",       "AN PHÚ",             "LOAD", (512.11, 608.24, 531.44, 609.53), 80),
    (63123, 110, "CaiDau",      "CÁI DẦU",            "LOAD", (598.59, 584.80, 632.89, 586.09), 103),
    (63134, 110, "PhuTan",      "PHÚ TÂN",            "LOAD", (671.29, 584.45, 689.90, 585.74), 126),
    (63135, 110, "ChoMoi110",   "CHỢ MỚI",            "LOAD", (750.80, 584.50, 769.40, 585.70), 126),
    (63138, 110, "KCN.HBinh",   "KCN HÒA BÌNH",       "LOAD", (783.80, 584.50, 802.50, 585.70), 126),
    (63139, 110, "ThanhHung",   "THẠNH HƯNG",         "LOAD", (845.10, 584.50, 870.80, 585.70), 126),
    (63129, 110, "TinhBien",    "TỊNH BIÊN + ĐMT VG", "LOAD_GEN", (442.60, 503.10, 484.80, 504.40), 80),  # +100MWp PV
    (63130, 110, "MT.SaoMai",   "ĐMT SAO MAI",        "GEN",  (504.10, 503.10, 532.40, 504.40), 210),
    (63131, 110, "TriTon",      "TRI TÔN",            "LOAD", (566.70, 503.10, 601.70, 504.40), 80),
    (63132, 110, "VongThe",     "VỌNG THÊ",           "LOAD", (657.62, 501.43, 676.24, 502.83), 40),
    (63133, 110, "ThoaiSon",    "THOẠI SƠN",          "LOAD", (742.10, 502.00, 770.70, 503.30), 80),
    (63142, 110, "LXuyen110",   "LONG XUYÊN 110",     "LOAD", (906.90, 503.30, 935.50, 504.60), 126),
    (67152, 110, "ThachDong",   "THẠCH ĐÔNG",         "LOAD", (608.73, 356.45, 638.42, 357.75), 80),
    (67120, 110, "VinhQuang",   "VĨNH QUANG",         "LOAD", (353.90, 317.23, 385.94, 318.53), 80),
    (67143, 110, "ChungSu",     "CHUNG SƯ",           "LOAD", (471.11, 315.11, 487.02, 316.41), 80),
    (67147, 110, "GiongRieng",  "GIỒNG RIỀNG",        "LOAD", (514.12, 287.79, 537.80, 289.08), 80),
    (67151, 110, "RachSoi",     "RẠCH SỎI",           "LOAD", (657.62, 278.38, 676.24, 279.67), 40),
    (67153, 110, "AnMinh",      "AN MINH",            "LOAD", (827.04, 295.21, 845.54, 296.51), 40),
    (67148, 110, "GoQuao",      "GÒ QUAO",            "LOAD", (491.97, 216.43, 510.58, 217.72), 80),
    (67149, 110, "VinhThuan",   "VĨNH THUẬN",         "LOAD", (630.05, 216.43, 664.57, 217.72), 40),
    (67150, 110, "UMThuong",    "U MINH THƯỢNG",      "LOAD", (707.46, 200.53, 725.96, 201.82), 40),
    (67144, 110, "MinhPhong",   "MINH PHONG",         "LOAD", (458.04, 135.99, 476.66, 137.28), 80),
    (67145, 110, "LaiSon",      "LẠI SƠN",            "LOAD", (661.60, 132.00, 679.30, 133.30), 50),
    (67146, 110, "AnBien110",   "AN BIÊN 110",        "LOAD", (749.99, 135.99, 775.91, 137.28), 80),

    # --- External Boundary Ties (13: 3x 220kV, 10x 110kV) ---
    (75201, 220, "TaKeo",       "ĐI 220kV TÀ KEO",     "EXT_LOAD", (489, 773, 498, 785), 150),
    (68203, 220, "ThotNot500",  "ĐI 500kV THỐT NỐT",   "EXT_GEN",  (1035, 759, 1046, 772), 500),
    (73204, 220, "ND.CaMau",    "ĐI NĐ CÀ MAU",        "EXT_GEN",  (1035, 413, 1050, 434), 350),
    (99103, 110, "HongNgu",     "ĐI HỒNG NGỰ",         "EXT_GEN",  (438, 675, 450, 686), 30),
    (99102, 110, "VinhThanh",   "ĐI VĨNH THẠNH",       "EXT_LOAD", (1034, 624, 1046, 634), 40),
    (99104, 110, "AnHoa",       "ĐI AN HÒA",           "EXT_GEN",  (905, 608, 916, 618), 50),
    (99105, 110, "CaoLanh",     "ĐI CAO LÃNH",         "EXT_GEN",  (905, 597, 916, 607), 60),
    (68103, 110, "ThotNot110",  "ĐI 220kV THỐT NỐT",   "EXT_GEN",  (1032, 526, 1044, 536), 40),
    (99106, 110, "ThoiThuan",   "ĐI THỚI THUẬN",       "EXT_GEN",  (1032, 519, 1044, 527), 30),
    (99107, 110, "VinhThanh2",  "ĐI VĨNH THẠNH 2",     "EXT_GEN",  (698, 372, 710, 382), 30),
    (99111, 110, "ViThanh",     "ĐI VỊ THANH",         "EXT_LOAD", (617, 251, 629, 261), 40),
    (99110, 110, "ThoiBinh",    "ĐI THỚI BÌNH",        "EXT_GEN",  (560, 224, 572, 234), 40),
    (99101, 110, "UMinh",       "ĐI 110kV U MINH",     "EXT_LOAD", (949, 311, 962, 321), 35),
]

#Wait! Look carefully: 8 + 8 + 47 + 13 = 76? Wait let's count len(BUSES) and verify against R2 substations!
print("Bus count:", len(BUSES))

# Validate bus IDs & names immediately
seen_ids = {}
seen_names = {}
for bid, u, pname, vn, role, box, val in BUSES:
    assert 10000 <= bid <= 99999, f"Bus {bid} not 5 digits"
    assert u in VALID_U_BASE, f"Invalid U {u} for {bid}"
    assert pname.isascii() and len(pname) <= 12, f"Invalid name '{pname}' len={len(pname)}"
    assert "/" not in pname, f"Slash in {pname}"
    assert bid not in seen_ids, f"Duplicate ID {bid}"
    assert pname not in seen_names, f"Duplicate name {pname}: {bid} vs {seen_names[pname]}"
    seen_ids[bid] = (u, pname, box)
    seen_names[pname] = bid

print("All 76 bus IDs & names validated (5-digit, <=12 ASCII chars, unique)!")

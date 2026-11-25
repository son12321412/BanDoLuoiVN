"""Standardize SDNL_An_Giang_2030_R2.dxf to PE.EXE / PSS/E-30.2 convention with directional flow arrows.

Outputs:
  - c:/Users/haunt/Desktop/IE/Gemini CLI/SDNL_An_Giang_2030_PE.dxf
  - c:/Users/haunt/Desktop/IE/Gemini CLI/draw_angiang_2030_PE.lsp
  - scratch/pe_full.png + 4 zoomed inspection PNGs
"""
import math
import os
import re
from collections import defaultdict, deque
import ezdxf
from ezdxf.enums import TextEntityAlignment
from PIL import Image, ImageDraw, ImageFont

import sys
sys.path.insert(0, r"C:\Users\haunt\.gemini\antigravity\brain\ba2e08e1-bf90-4325-9fdf-2d4125929cf3\scratch")
from define_pe_network import BUSES, VALID_XFMR_MVA_220_110, VALID_S_110_220

R2_DXF = r"c:\Users\haunt\Desktop\IE\Gemini CLI\SDNL_An_Giang_2030_R2.dxf"
R2_LSP = r"c:\Users\haunt\Desktop\IE\Gemini CLI\draw_angiang_2030_R2.lsp"
OUT_DXF = r"c:\Users\haunt\Desktop\IE\Gemini CLI\SDNL_An_Giang_2030_PE.dxf"
OUT_LSP = r"c:\Users\haunt\Desktop\IE\Gemini CLI\draw_angiang_2030_PE.lsp"
SCRATCH = r"C:\Users\haunt\.gemini\antigravity\brain\ba2e08e1-bf90-4325-9fdf-2d4125929cf3\scratch"


def to_lisp_unicode(s: str) -> str:
    out = []
    for ch in s:
        if ord(ch) > 127:
            out.append(f"\\U+{ord(ch):04X}")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        else:
            out.append(ch)
    return "".join(out)


def approx_text_box(x: float, y: float, text: str, h: float, rot: float = 0.0) -> tuple[float, float, float, float]:
    w = max(4.0, len(text) * h * 0.62)
    if abs(rot - 90.0) < 5.0:
        return (x - h - 0.6, y - 0.6, x + 0.6, y + w + 0.6)
    return (x - 0.6, y - 0.6, x + w + 0.6, y + h + 0.6)


def boxes_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def box_clip_in_frame(b: tuple[float, float, float, float]) -> bool:
    return b[0] >= 20.0 and b[2] <= 1148.0 and b[1] >= 20.0 and b[3] <= 812.0


def seg_intersects_box(p0: tuple[float, float], p1: tuple[float, float], box: tuple[float, float, float, float]) -> bool:
    x1, y1, x2, y2 = box
    # Quick bounding check + sample points along segment
    if max(p0[0], p1[0]) < x1 or min(p0[0], p1[0]) > x2 or max(p0[1], p1[1]) < y1 or min(p0[1], p1[1]) > y2:
        return False
    for k in range(11):
        t = k / 10.0
        px = p0[0] + t * (p1[0] - p0[0])
        py = p0[1] + t * (p1[1] - p0[1])
        if x1 <= px <= x2 and y1 <= py <= y2:
            return True
    return False


# --- Transformers (8x 220/110kV) ---
# (hv_bus, lv_bus, mva, tap, units, pref_dx, pref_dy)
XFMRS = [
    (67209, 67102, 250, 0.5, 2, -40.0, -2.0),  # Phu Quoc 500MVA
    (67202, 67101, 250, 0.5, 2, -40.0, -2.0),  # Kien Binh 500MVA
    (63201, 63101, 250, 0.5, 2, -40.0, -2.0),  # Chau Doc 500MVA
    (63203, 63102, 250, 0.5, 1, -40.0, -2.0),  # Chau Thanh 250MVA
    (63204, 63103, 250, 0.5, 1, -40.0, -2.0),  # Cho Moi 250MVA
    (63202, 63104, 250, 0.5, 2, -40.0, -2.0),  # Long Xuyen 500MVA
    (67203, 67105, 250, 0.5, 2, -40.0, -2.0),  # Rach Gia 500MVA
    (67201, 67106, 250, 0.5, 2, -40.0, -2.0),  # An Bien 500MVA
]

# --- Line Branches ---
# (from_bus, to_bus, L_km, S_code, ckt, volt, poly_idx, seg_idx, seg_t, reverse_seg)
LINES = [
    # 220kV Corridors (12 branches)
    (67202, 67209, 73,   400, 2, 220, 473,  0, 0.50, True),
    (63201, 67202, 72,   800, 2, 220, 361,  1, 0.50, True),
    (67202, 67203, 69,   800, 2, 220, 349,  2, 0.50, False),
    (63201, 75201, 32,   800, 2, 220, 540,  1, 0.55, False),
    (68203, 63202, 26,   800, 1, 220, 596,  1, 0.50, True),
    (68203, 63203, 46,   800, 1, 220, 530,  0, 0.35, True),
    (63202, 63203, 20,   400, 1, 220, 528,  0, 0.50, True),
    (63203, 63204, 0.5,  400, 2, 220, 1186, 1, 0.50, False),
    (63203, 63201, 2,    400, 2, 220, 527,  1, 0.50, True),
    (73204, 67201, 22,   800, 1, 220, 835,  0, 0.40, True),
    (67201, 67203, 25,   800, 1, 220, 834,  1, 0.50, True),
    (73204, 67203, 91,   800, 2, 220, 837,  1, 0.45, True),

    # 110kV Phu Quoc (7 branches)
    (67102, 67109, 1,    500, 2, 110, 1415, 1, 0.55, True),
    (67102, 67108, 2,    500, 2, 110, 1388, 1, 0.45, True),
    (67102, 67107, 21,   500, 2, 110, 362,  0, 0.50, True),
    (67102, 67110, 20.7, 500, 2, 110, 379,  0, 0.65, True),
    (67110, 67111, 8.5,  500, 2, 110, 407,  1, 0.50, True),
    (67102, 67112, 5.4,  500, 1, 110, 414,  0, 0.50, True),
    (67113, 67112, 56.1, 801, 1, 110, 427,  0, 0.50, True),

    # 110kV Kien Binh - Ha Tien - Hon Dat (12 branches)
    (67101, 67113, 18.2, 240, 2, 110, 450,  0, 0.55, True),
    (67113, 67128, 11,   500, 2, 110, 455,  2, 0.55, False),
    (63129, 67128, 67,   500, 1, 110, 456,  0, 0.50, True),
    (67101, 67115, 7.2,  400, 1, 110, 462,  2, 0.50, True),
    (67101, 67114, 7.5,  400, 1, 110, 472,  0, 0.50, True),
    (67114, 67115, 0.7,  400, 1, 110, 461,  1, 0.50, False),
    (67101, 67116, 12.4, 240, 2, 110, 706,  0, 0.50, True),
    (67101, 67117, 6.5,  240, 2, 110, 1421, 0, 0.50, True),
    (67101, 67118, 10,   240, 2, 110, 729,  0, 0.50, True),
    (67118, 67116, 6,    240, 1, 110, 734,  0, 0.50, True),
    (67101, 67119, 27.5, 185, 1, 110, 736,  2, 0.50, True),
    (67119, 67120, 25,   500, 1, 110, 735,  2, 0.50, True),

    # 110kV Rach Gia - An Bien - U Minh (19 branches)
    (67105, 67120, 34.5, 500, 2, 110, 670,  1, 0.50, False),
    (67105, 67121, 0.4,  240, 2, 110, 777,  1, 0.55, False),
    (67105, 67143, 2,    185, 2, 110, 958,  0, 0.50, True),
    (67105, 67144, 13.2, 400, 1, 110, 841,  0, 0.55, False),
    (67144, 67146, 20,   400, 1, 110, 842,  1, 0.50, False),
    (67146, 67145, 24,   300, 1, 110, 875,  2, 0.55, False),
    (67106, 67146, 0.5,  240, 2, 110, 845,  0, 0.50, True),
    (67106, 67150, 1,    240, 2, 110, 844,  0, 0.50, False),
    (67150, 67149, 38.6, 240, 1, 110, 925,  1, 0.50, True),
    (67106, 67149, 39,   240, 1, 110, 846,  1, 0.25, False),
    (67149, 67148, 29,   240, 1, 110, 846,  1, 0.75, False),
    (99110, 67149, 30,   300, 1, 110, 929,  1, 0.50, True),
    (67105, 67147, 22.1, 400, 1, 110, 848,  2, 0.50, True),
    (67147, 67148, 20.2, 240, 1, 110, 847,  1, 0.50, True),
    (67147, 99111, 31.2, 400, 1, 110, 939,  3, 0.50, False),
    (67105, 67151, 16,   400, 1, 110, 964,  1, 0.50, False),
    (67106, 67151, 18,   400, 1, 110, 965,  0, 0.50, True),
    (67106, 67153, 20,   240, 1, 110, 905,  0, 0.50, True),
    (67153, 99101, 30,   240, 1, 110, 1401, 1, 0.45, False),
    (67105, 67152, 15,   500, 2, 110, 990,  1, 0.50, True),
    (99107, 67152, 18,   500, 1, 110, 1000, 1, 0.50, True),
    (63133, 67152, 28.8, 500, 1, 110, 458,  2, 0.50, True),

    # 110kV Chau Doc - Tinh Bien - Sao Mai - Tri Ton - Thoai Son - Cai Dau - CThanh - Cho Moi - Long Xuyen (27 branches)
    (63101, 63122, 0.4,  240, 1, 110, 1112, 1, 0.50, True),
    (63101, 63129, 12.5, 500, 2, 110, 678,  1, 0.50, False),
    (63130, 63129, 20.4, 240, 2, 110, 1037, 1, 0.50, True),
    (63130, 63101, 36.9, 500, 1, 110, 680,  0, 0.65, True),
    (63130, 63131, 2,    500, 1, 110, 681,  1, 0.50, False),
    (63131, 63132, 8.3,  500, 1, 110, 1056, 1, 0.50, False),
    (63132, 63133, 36.5, 500, 1, 110, 1057, 0, 0.50, False),
    (63101, 63126, 26.9, 400, 1, 110, 1079, 0, 0.50, True),
    (63126, 63124, 21,   500, 1, 110, 1393, 1, 0.50, False),
    (99103, 63124, 22.4, 500, 1, 110, 1093, 0, 0.50, True),
    (63101, 63125, 30.8, 500, 1, 110, 1081, 1, 0.50, True),
    (63125, 63124, 0.4,  500, 1, 110, 1080, 1, 0.50, True),
    (63101, 63123, 20,   500, 2, 110, 1136, 0, 0.55, True),
    (63101, 63127, 0.8,  500, 2, 110, 1339, 0, 0.55, False),
    (63102, 63136, 16.8, 240, 2, 110, 1350, 1, 0.55, True),
    (63102, 63123, 1,    500, 2, 110, 1120, 0, 0.50, False),
    (63102, 63141, 15.5, 500, 2, 110, 1116, 1, 0.50, True),
    (63104, 63141, 13.5, 500, 2, 110, 1115, 0, 0.50, False),
    (63103, 63134, 17.5, 500, 1, 110, 1231, 0, 0.25, True),
    (63123, 63134, 13.8, 500, 1, 110, 1231, 0, 0.22, False),
    (63103, 63135, 0.2,  500, 2, 110, 1222, 0, 0.85, False),
    (63103, 63140, 22.5, 500, 2, 110, 1228, 1, 0.50, False),
    (63103, 63139, 20,   500, 2, 110, 1430, 1, 0.50, False),
    (63135, 63138, 24.5, 500, 1, 110, 1233, 0, 0.50, False),
    (63135, 63137, 0.5,  500, 2, 110, 1361, 1, 0.50, False),
    (63138, 63139, 9.8,  500, 1, 110, 1234, 0, 0.50, False),
    (99104, 63139, 24.1, 185, 1, 110, 1282, 1, 0.45, True),
    (99105, 63139, 23.6, 185, 1, 110, 1284, 1, 0.45, True),
    (63104, 63142, 2.4,  500, 1, 110, 1324, 0, 0.50, True),
    (63104, 99102, 32.7, 240, 1, 110, 1323, 1, 0.50, False),
    (68103, 63104, 14,   240, 1, 110, 1327, 1, 0.55, True),
    (99106, 63142, 12.7, 500, 1, 110, 1321, 1, 0.55, True),
]


def main():
    doc = ezdxf.readfile(R2_DXF)
    msp = doc.modelspace()
    bus_map = {b[0]: b for b in BUSES}

    # --- Mathematical / Spec Assertions ---
    for hv, lv, mva, tap, units, *_ in XFMRS:
        assert hv in bus_map and lv in bus_map
        assert bus_map[hv][1] == 220 and bus_map[lv][1] == 110
        assert mva in VALID_XFMR_MVA_220_110
        assert 0.45 <= tap <= 0.55

    adj = defaultdict(set)
    for hv, lv, *_ in XFMRS:
        adj[hv].add(lv); adj[lv].add(hv)
    for u, v, L, S, ckt, volt, pi, si, st, rev in LINES:
        assert u in bus_map and v in bus_map, f"Missing bus {u} or {v}"
        assert bus_map[u][1] == volt and bus_map[v][1] == volt, f"Voltage mismatch {u}->{v} volt={volt}"
        assert S in VALID_S_110_220, f"Invalid S={S} on {u}->{v}"
        assert L > 0 and ckt >= 1
        adj[u].add(v); adj[v].add(u)

    # Check graph connectivity (all 76 buses reachable from slack bus 63202!)
    visited = set([63202])
    q = deque([63202])
    while q:
        cur = q.popleft()
        for nb in adj[cur]:
            if nb not in visited:
                visited.add(nb)
                q.append(nb)
    missing = set(bus_map.keys()) - visited
    assert not missing, f"Disconnected buses: {missing}"
    print(f"Network check PASSED: {len(BUSES)} buses, {len(XFMRS)} xfmr groups, {len(LINES)} lines -> 1 single connected component!")

    # --- Add PE Layers ---
    if "DAY_DAN" not in doc.layers:
        doc.layers.add("DAY_DAN", color=4, linetype="CONTINUOUS")
    if "MUI_TEN" not in doc.layers:
        doc.layers.add("MUI_TEN", color=7, linetype="CONTINUOUS")

    # Update title block in R2 DXF
    for e in msp:
        if e.dxftype() == "TEXT":
            if e.dxf.text == "SDNL-AG-2030-R2" or "SDNL-AG-2030-R2" in e.dxf.text:
                e.dxf.text = e.dxf.text.replace("SDNL-AG-2030-R2", "SDNL-AG-2030-PE")
            elif e.dxf.text == "Mũi tên ra: Phụ tải | Vào: Nguồn phát":
                e.dxf.text = "Chuẩn PE.EXE | Mũi tên trên dây: Bus đầu -> cuối"

    # Collect existing obstacles (TEXT boxes + line segments) for non-overlapping label placement
    occupied_boxes = []
    line_segments = []
    for e in msp:
        if e.dxftype() == "TEXT":
            ins = e.dxf.insert
            occupied_boxes.append(approx_text_box(ins.x, ins.y, e.dxf.text, e.dxf.height))
        elif e.dxftype() == "LWPOLYLINE" and e.dxf.layer in ("LINE_220", "LINE_110", "TRAM_500"):
            pts = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
            for i in range(len(pts) - 1):
                line_segments.append((pts[i], pts[i + 1]))

    for bid, u, pname, vn, role, box, val in BUSES:
        occupied_boxes.append((box[0] - 0.5, box[1] - 0.5, box[2] + 0.5, box[3] + 0.5))

    def place_tag(ax: float, ay: float, txt: str, h: float, candidates: list) -> tuple[float, float, float]:
        # candidates entries are (dx, dy) or (dx, dy, rot_deg)
        c0 = candidates[0]
        best = (round(ax + c0[0], 2), round(ay + c0[1], 2), float(c0[2]) if len(c0) > 2 else 0.0)
        best_score = 1e18
        for c in candidates:
            dx, dy = c[0], c[1]
            rot = float(c[2]) if len(c) > 2 else 0.0
            px, py = round(ax + dx, 2), round(ay + dy, 2)
            tb = approx_text_box(px, py, txt, h, rot)
            if not box_clip_in_frame(tb):
                continue
            ov_text = sum(1 for ob in occupied_boxes if boxes_overlap(tb, ob))
            ov_line = sum(1 for s0, s1 in line_segments if seg_intersects_box(s0, s1, tb))
            dist = math.hypot(dx, dy) + (3.0 if rot != 0.0 else 0.0)
            score = ov_text * 10000.0 + ov_line * 600.0 + dist
            if score < best_score:
                best_score = score
                best = (px, py, rot)
                if ov_text == 0 and ov_line == 0:
                    break
        occupied_boxes.append(approx_text_box(best[0], best[1], txt, h, best[2]))
        return best

    pe_texts = []  # (x, y, h, rot_deg, txt)
    pe_arrows = [] # (tri_pts, color_idx, mid_pt, ang_deg)

    # 1. Control lines at top-left
    ctrl1 = "*AnGiang-2030/3/0/0"
    ctrl2 = "**0.95/63202/220"
    pe_texts.append((38.0, 795.0, 3.5, 0.0, ctrl1))
    pe_texts.append((38.0, 788.5, 3.5, 0.0, ctrl2))
    occupied_boxes.append(approx_text_box(38.0, 795.0, ctrl1, 3.5))
    occupied_boxes.append(approx_text_box(38.0, 788.5, ctrl2, 3.5))

    # 2. Buses @bus/U/Name + Loads ~bus/P + Gens &bus/P+Q
    bus_candidates = [
        (-10.0, 2.2), (6.0, 2.2), (-22.0, 2.2), (6.0, -4.5), (-22.0, -4.5),
        (-10.0, 5.2), (-10.0, -7.2), (10.0, 0.5), (-32.0, 0.5), (10.0, -8.5), (-32.0, -8.5),
        (14.0, 4.0), (-36.0, 4.0), (-12.0, 9.0), (-12.0, -11.0),
    ]
    lg_candidates = [
        (4.0, -10.0), (-14.0, -10.0), (4.0, -14.5), (-14.0, -14.5),
        (6.0, 4.5), (-18.0, 4.5), (12.0, -5.0), (-26.0, -5.0),
        (12.0, -15.0), (-26.0, -15.0), (0.0, -19.0), (0.0, 8.5),
    ]

    total_load_p = 0.0
    total_gen_p = 0.0

    for bid, u, pname, vn, role, box, val in BUSES:
        cx = (box[0] + box[2]) / 2.0
        cy = (box[1] + box[3]) / 2.0
        btag = f"@{bid}/{u}/{pname}"
        tx, ty, tr = place_tag(cx, cy, btag, 2.0, bus_candidates)
        pe_texts.append((tx, ty, 2.0, tr, btag))

        if role in ("LOAD", "EXT_LOAD") or (role == "110_220" and val > 0):
            p_mw = round(val * 0.8) if role != "EXT_LOAD" else val
            total_load_p += p_mw
            ltag = f"~{bid}/{p_mw}"
            lx, ly, lr = place_tag(cx, cy, ltag, 2.0, lg_candidates)
            pe_texts.append((lx, ly, 2.0, lr, ltag))
        elif role == "GEN":
            p_mw = round(val * 0.8)
            q_mvar = round(p_mw * 0.3287)
            total_gen_p += p_mw
            gtag = f"&{bid}/{p_mw}+{q_mvar}"
            gx, gy, gr = place_tag(cx, cy, gtag, 2.0, lg_candidates)
            pe_texts.append((gx, gy, 2.0, gr, gtag))
        elif role == "LOAD_GEN":
            p_load = round(val * 0.8)
            p_gen = round(100 * 0.8)
            q_gen = round(p_gen * 0.3287)
            total_load_p += p_load
            total_gen_p += p_gen
            lx, ly, lr = place_tag(cx, cy, f"~{bid}/{p_load}", 2.0, lg_candidates)
            pe_texts.append((lx, ly, 2.0, lr, f"~{bid}/{p_load}"))
            gx, gy, gr = place_tag(cx + 12.0, cy, f"&{bid}/{p_gen}+{q_gen}", 2.0, lg_candidates)
            pe_texts.append((gx, gy, 2.0, gr, f"&{bid}/{p_gen}+{q_gen}"))
        elif role == "EXT_GEN":
            p_mw = val
            q_mvar = round(p_mw * 0.3287)
            total_gen_p += p_mw
            gtag = f"&{bid}/{p_mw}+{q_mvar}"
            gx, gy, gr = place_tag(cx, cy, gtag, 2.0, lg_candidates)
            pe_texts.append((gx, gy, 2.0, gr, gtag))

    # 3. Transformers #HV-LV/MVA/tap/units
    for hv, lv, mva, tap, units, pdx, pdy in XFMRS:
        hbox = bus_map[hv][5]
        lbox = bus_map[lv][5]
        cx = (hbox[0] + hbox[2]) / 2.0
        cy = ((hbox[1] + hbox[3]) / 2.0 + (lbox[1] + lbox[3]) / 2.0) / 2.0
        xtag = f"#{hv}-{lv}/{mva}/{tap}/{units}"
        cands = [(pdx, pdy), (pdx, pdy - 5.0), (-42.0, 3.0), (16.0, 0.0), (16.0, -4.5), (-44.0, -5.0), (18.0, 5.0)]
        xx, xy, xr = place_tag(cx, cy, xtag, 2.0, cands)
        pe_texts.append((xx, xy, 2.0, xr, xtag))

    # 4. Lines #from-to/L/S/c + Directional Solid Arrows (>) pointing strictly from -> to
    for u, v, L, S, ckt, volt, pi, si, st, rev in LINES:
        e = msp[pi]
        pts = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
        p0, p1 = pts[si], pts[si + 1]
        a, b = (p1, p0) if rev else (p0, p1)
        dx, dy = b[0] - a[0], b[1] - a[1]
        seg_len = math.hypot(dx, dy)
        assert seg_len > 5.0, f"Segment too short on {u}->{v}"
        ux, uy = dx / seg_len, dy / seg_len
        nx, ny = -uy, ux

        mx = round(a[0] + st * dx, 2)
        my = round(a[1] + st * dy, 2)

        L_ahead = 2.6
        L_back = 1.9
        W_half = 1.75
        tip = (round(mx + ux * L_ahead, 2), round(my + uy * L_ahead, 2))
        w1 = (round(mx - ux * L_back + nx * W_half, 2), round(my - uy * L_back + ny * W_half, 2))
        w2 = (round(mx - ux * L_back - nx * W_half, 2), round(my - uy * L_back - ny * W_half, 2))
        col_idx = 1 if volt == 220 else 5
        pe_arrows.append(([tip, w1, w2], col_idx, (mx, my), math.degrees(math.atan2(dy, dx))))
        occupied_boxes.append((mx - 2.6, my - 2.6, mx + 2.6, my + 2.6))

        l_str = str(int(L)) if abs(L - round(L)) < 1e-6 else f"{L:.1f}"
        ltag = f"#{u}-{v}/{l_str}/{S}/{ckt}"

        if abs(ux) >= abs(uy):  # Horizontal line
            lcands = [
                (-10.0, 2.8, 0.0), (-10.0, -4.8, 0.0), (4.0, 2.8, 0.0), (4.0, -4.8, 0.0),
                (-22.0, 2.8, 0.0), (-22.0, -4.8, 0.0), (-10.0, 6.2, 0.0), (-10.0, -8.2, 0.0),
                (-30.0, 6.2, 0.0), (12.0, 6.2, 0.0), (-12.0, 10.5, 0.0), (-12.0, -12.0, 0.0),
            ]
        else:  # Vertical line -> try nearby horizontal offsets, plus 90-deg vertical parallel offsets for tight vertical bundles!
            lcands = [
                (2.8, -1.0, 0.0), (-23.0, -1.0, 0.0),
                (-1.2, -10.0, 90.0), (3.2, -10.0, 90.0), (-1.2, 4.0, 90.0), (3.2, 4.0, 90.0),
                (2.8, 4.5, 0.0), (-23.0, 4.5, 0.0), (2.8, -6.5, 0.0), (-23.0, -6.5, 0.0),
                (-1.2, -22.0, 90.0), (3.2, -22.0, 90.0),
                (7.5, -1.0, 0.0), (-28.0, -1.0, 0.0),
            ]
        lx, ly, lr = place_tag(mx, my, ltag, 1.85, lcands)
        pe_texts.append((lx, ly, 1.85, lr, ltag))

    # --- Add entities to DXF ---
    for x, y, h, rot, txt in pe_texts:
        msp.add_text(txt, height=h, rotation=rot, dxfattribs={
            "layer": "DAY_DAN", "style": "VN_STYLE", "insert": (x, y)
        })

    for tri, col_idx, mid, ang in pe_arrows:
        msp.add_solid(tri, dxfattribs={"layer": "MUI_TEN", "color": col_idx})

    auditor = doc.audit()
    assert len(auditor.errors) == 0, f"DXF audit errors: {auditor.errors}"
    doc.saveas(OUT_DXF)

    # --- Build matching AutoLISP draw_angiang_2030_PE.lsp ---
    with open(R2_LSP, encoding="utf-8") as f:
        r2_lsp_lines = f.read().splitlines()

    new_lsp = []
    inserted_layers = False
    inserted_ag_solidc = False
    for line in r2_lsp_lines:
        if line.startswith(";;; SO DO NGUYEN LY"):
            new_lsp.append(";;; SO DO NGUYEN LY LUOI DIEN TINH AN GIANG NAM 2030 - CHUAN PE.EXE (PSS/E-30.2)")
            continue
        if line.startswith(";;; Command: DRAW-ANGIANG-2030"):
            new_lsp.append(";;; Command: DRAW-ANGIANG-2030-PE")
            continue
        if line.startswith("(defun c:draw-angiang-2030 "):
            new_lsp.append("(defun c:draw-angiang-2030-pe ( / )")
            continue
        if "SDNL-AG-2030-R2" in line:
            line = line.replace("SDNL-AG-2030-R2", "SDNL-AG-2030-PE")
        if "Mui ten ra: Phu tai" in line or "M\\U+0169i t\\U+00EAn ra: Ph\\U+1EE5 t\\U+1EA3i" in line:
            line = line.replace(
                "M\\U+0169i t\\U+00EAn ra: Ph\\U+1EE5 t\\U+1EA3i | V\\U+00E0o: Ngu\\U+1ED3n ph\\U+00E1t",
                to_lisp_unicode("Chuẩn PE.EXE | Mũi tên trên dây: Bus đầu -> cuối"),
            )
        if '  (ag-layer "TEXT_INFO" 7 "CONTINUOUS")' in line and not inserted_layers:
            new_lsp.append(line)
            new_lsp.append('  (ag-layer "DAY_DAN" 4 "CONTINUOUS")')
            new_lsp.append('  (ag-layer "MUI_TEN" 7 "CONTINUOUS")')
            inserted_layers = True
            continue
        if '  (defun ag-text ' in line and not inserted_ag_solidc:
            new_lsp.extend([
                '  (defun ag-solidc (p1 p2 p3 p4 col lay)',
                '    (entmake (list \'(0 . "SOLID") (cons 8 lay) (cons 62 col)',
                '                   (list 10 (float (car p1)) (float (cadr p1)) 0.0)',
                '                   (list 11 (float (car p2)) (float (cadr p2)) 0.0)',
                '                   (list 12 (float (car p4)) (float (cadr p4)) 0.0)',
                '                   (list 13 (float (car p3)) (float (cadr p3)) 0.0)))',
                '  )',
            ])
            inserted_ag_solidc = True
        if '  (command "_.ZOOM" "_E")' in line:
            new_lsp.append("  ;; --- PE.EXE DAY_DAN Tags & Power-Flow Directional Arrows (MUI_TEN) ---")
            for x, y, h, rot, txt in pe_texts:
                rad = round(math.radians(rot), 5)
                new_lsp.append(f'  (ag-text {x} {y} "{to_lisp_unicode(txt)}" {h} {rad} "DAY_DAN")')
            for tri, col_idx, mid, ang in pe_arrows:
                p1, p2, p3 = tri
                new_lsp.append(
                    f'  (ag-solidc \'({p1[0]} {p1[1]}) \'({p2[0]} {p2[1]}) \'({p3[0]} {p3[1]}) \'({p3[0]} {p3[1]}) {col_idx} "MUI_TEN")'
                )
            new_lsp.append(line)
            continue
        if "R2)!" in line or "R2 hoan tat" in line:
            line = line.replace("R2", "PE")
        new_lsp.append(line)

    lsp_content = "\n".join(new_lsp) + "\n"
    with open(OUT_LSP, "w", encoding="utf-8") as f:
        f.write(lsp_content)

    # Check LISP paren balance
    bal = 0
    in_str = False
    esc = False
    for ch in lsp_content:
        if esc:
            esc = False; continue
        if ch == "\\" and in_str:
            esc = True; continue
        if ch == '"':
            in_str = not in_str; continue
        if not in_str:
            if ch == "(": bal += 1
            elif ch == ")": bal -= 1
    assert bal == 0 and not in_str, f"LISP paren balance={bal}, in_str={in_str}"

    print(f"Generated {OUT_DXF} (audit errors={len(auditor.errors)}, fixes={len(auditor.fixes)}, entities={len(msp)})")
    print(f"Generated {OUT_LSP} (paren balance=0, size={len(lsp_content)} bytes)")
    print(f"Summary: {len(BUSES)} buses, {len(XFMRS)} xfmrs, {len(LINES)} lines, {len(pe_texts)} DAY_DAN tags, {len(pe_arrows)} flow arrows")
    print(f"Power balance estimate (excl. slack 63202): Total Gen={total_gen_p} MW, Total Load={total_load_p} MW, Net to Slack={total_load_p - total_gen_p} MW")

    # --- Render Full & Zoomed PNG Previews ---
    W, H = 3600, 2600
    img = Image.new("RGB", (W, H), (14, 18, 26))
    draw = ImageDraw.Draw(img)
    xmax, ymax = 1170.0, 835.0
    def px(x): return x / xmax * W
    def py(y): return H - y / ymax * H

    col_map = {
        "KHUNG": (200, 200, 200),
        "TRAM_500": (235, 235, 235),
        "LINE_220": (255, 75, 75),
        "LINE_110": (80, 175, 255),
        "PHU_TAI": (80, 195, 255),
        "NGUON_PHAT": (80, 240, 120),
        "TEXT_TITLE": (90, 240, 120),
        "TEXT_SUBSTATION": (255, 230, 100),
        "TEXT_INFO": (215, 220, 225),
        "DAY_DAN": (0, 235, 235),
    }

    for e in msp:
        lay = e.dxf.layer
        col = col_map.get(lay, (200, 200, 200))
        if lay == "MUI_TEN":
            col = (255, 95, 95) if e.dxf.color == 1 else (95, 195, 255)
        tp = e.dxftype()
        if tp == "LWPOLYLINE":
            pts = [(px(p[0]), py(p[1])) for p in e.get_points("xy")]
            if e.closed and len(pts) >= 2: pts.append(pts[0])
            w = 3 if lay in ("LINE_220", "KHUNG") else 2
            if len(pts) >= 2: draw.line(pts, fill=col, width=w)
        elif tp == "LINE":
            draw.line([(px(e.dxf.start.x), py(e.dxf.start.y)), (px(e.dxf.end.x), py(e.dxf.end.y))], fill=col, width=2)
        elif tp == "SOLID":
            spts = [(e.dxf.vtx0.x, e.dxf.vtx0.y), (e.dxf.vtx1.x, e.dxf.vtx1.y), (e.dxf.vtx2.x, e.dxf.vtx2.y), (e.dxf.vtx3.x, e.dxf.vtx3.y)]
            ppts = [(px(a), py(b)) for a, b in spts]
            draw.polygon(ppts, fill=col, outline=(255, 255, 255) if lay == "MUI_TEN" else col)
        elif tp == "CIRCLE":
            cx, cy, r = e.dxf.center.x, e.dxf.center.y, e.dxf.radius
            draw.ellipse([px(cx - r), py(cy + r), px(cx + r), py(cy - r)], outline=col, width=2)
        elif tp == "ARC":
            cx, cy, r = e.dxf.center.x, e.dxf.center.y, e.dxf.radius
            sa, ea = e.dxf.start_angle, e.dxf.end_angle
            if ea < sa: ea += 360.0
            apts = [(px(cx + r * math.cos(math.radians(sa + (ea - sa) * k / 16))),
                     py(cy + r * math.sin(math.radians(sa + (ea - sa) * k / 16)))) for k in range(17)]
            draw.line(apts, fill=col, width=2)
        elif tp == "TEXT":
            ins = e.dxf.insert
            txt = e.dxf.text
            rot = e.dxf.rotation
            fsize = max(7, int(e.dxf.height * H / ymax * 1.15))
            try:
                font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", fsize)
            except Exception:
                font = ImageFont.load_default()
            # Handle MIDDLE_CENTER title block entries cleanly
            if e.dxf.halign == 1 and e.dxf.valign == 2:
                ap = e.dxf.align_point
                bbox = draw.textbbox((0, 0), txt, font=font)
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                draw.text((px(ap.x) - tw / 2, py(ap.y) - th / 2), txt, fill=col, font=font)
            elif abs(rot - 90.0) < 5.0:
                bbox = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), txt, font=font)
                tw, th = max(1, bbox[2] - bbox[0] + 4), max(1, bbox[3] - bbox[1] + 4)
                timg = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
                ImageDraw.Draw(timg).text((0, 0), txt, fill=col + (255,), font=font)
                rimg = timg.rotate(90, expand=True)
                ix, iy = int(px(ins.x) - fsize), int(py(ins.y) - rimg.height)
                img.paste(rimg, (ix, iy), rimg)
            else:
                draw.text((px(ins.x), py(ins.y) - fsize), txt, fill=col, font=font)

    full_png = os.path.join(SCRATCH, "pe_full.png")
    img.save(full_png)

    # Save 4 zoomed regions covering every part of the province!
    crops = [
        ("pe_zoom_pq_kb.png", (20, 420, 460, 815)),     # Phu Quoc + Kien Binh + Ha Tien
        ("pe_zoom_cd_lx.png", (420, 480, 1080, 815)),   # Chau Doc + Tinh Bien + Sao Mai + Chau Thanh + Cho Moi + Long Xuyen
        ("pe_zoom_rg_ab.png", (350, 100, 990, 560)),    # Rach Gia + Thach Dong + An Bien + Minh Phong + Vinh Thuan
        ("pe_zoom_chauthanh_chomoi.png", (560, 560, 910, 765)), # Dense Cai Dau - Chau Thanh - Cho Moi - An Chau hub
    ]
    for fname, (wx1, wy1, wx2, wy2) in crops:
        cbox = (int(px(wx1)), int(py(wy2)), int(px(wx2)), int(py(wy1)))
        img.crop(cbox).save(os.path.join(SCRATCH, fname))
    print("Saved PNG previews in scratch/!")


if __name__ == "__main__":
    main()

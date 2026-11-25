"""Build v4 PE.EXE An Giang 2030 schematic + matching AutoLISP.

Applies user's refinements on top of v3:
1. Remove 22kV tertiary winding circle/arcs & 22kV mini-busbars from all 8 220/110kV transformers (pure 2-winding HV/LV).
2. Add smaller PURPLE (color=6) SOLID power-flow arrows on each 220/110kV transformer stem (HV -> LV, smaller than line MUI_TEN arrows).
3. Enlarge & highlight the 8 220/110kV substation names (h=3.8, VN_BOLD, WHITE=7) placed cleanly in the open space beside each transformer.
4. Rotate/reposition ACSR/ACKP/ALMELEC/XLPE line-spec labels (rot=90 along vertical wire corridors) with strong line-avoidance so none are obscured by double-circuit wires.
"""
import math
import os
import re
import ezdxf
from PIL import Image, ImageDraw, ImageFont

import sys
sys.path.insert(0, r"C:\Users\haunt\.gemini\antigravity\brain\ba2e08e1-bf90-4325-9fdf-2d4125929cf3\scratch")
from define_pe_network import BUSES, VALID_XFMR_MVA_220_110, VALID_S_110_220
from build_pe_angiang_2030 import XFMRS, LINES, to_lisp_unicode

R2_DXF = r"C:\Users\haunt\.gemini\antigravity\brain\ba2e08e1-bf90-4325-9fdf-2d4125929cf3\scratch\R2_base.dxf"
DXF_CANDIDATES = [
    r"c:\Users\haunt\Desktop\IE\Gemini CLI\SDNL_An_Giang_2030_PE_R2.dxf",
    r"c:\Users\haunt\Desktop\IE\Gemini CLI\SDNL_An_Giang_2030_PE_R1.dxf",
    r"c:\Users\haunt\Desktop\IE\Gemini CLI\SDNL_An_Giang_2030_PE.dxf",
]
OUT_LSP = r"c:\Users\haunt\Desktop\IE\Gemini CLI\draw_angiang_2030_PE.lsp"
OUT_LSP_R2 = r"c:\Users\haunt\Desktop\IE\Gemini CLI\draw_angiang_2030_PE_R2.lsp"
SCRATCH = r"C:\Users\haunt\.gemini\antigravity\brain\ba2e08e1-bf90-4325-9fdf-2d4125929cf3\scratch"

RE_VOLT = re.compile(r"^(220|110|35|22|24|6|500)\s*kV$", re.IGNORECASE)
RE_VOLT_RATIO = re.compile(r"^\d+/\d+(/\d+)?\s*kV$", re.IGNORECASE)
RE_CAP = re.compile(r"^\d+([.,]\d+)?\s*(MVA|MWp|MW)$", re.IGNORECASE)

# 220/110kV transformer stems, coil span (y_bot..y_top), and purple arrow y-positions
XFMR_STEMS = {
    67209: ([159.49, 171.27], 701.3, 704.33, 713.41),  # Phu Quoc
    67202: ([320.67, 337.99], 702.6, 706.93, 716.11),  # Kien Binh
    63201: ([562.07, 579.40], 702.6, 706.93, 716.11),  # Chau Doc
    63203: ([685.54], 700.3, 703.27, 712.34),          # Chau Thanh
    63204: ([754.00], 700.3, 703.27, 712.34),          # Cho Moi
    63202: ([924.36, 941.68], 702.6, 706.93, 716.11),  # Long Xuyen
    67203: ([479.72, 497.04], 375.8, 380.13, 389.31),  # Rach Gia
    67201: ([782.27, 794.05], 374.5, 377.53, 386.59),  # An Bien
}
XFMR_COIL_R = 2.95


def approx_text_box(x: float, y: float, text: str, h: float, rot: float = 0.0) -> tuple[float, float, float, float]:
    w = max(3.5, len(text) * h * 0.65)
    if abs(rot - 90.0) < 5.0:
        return (x - h - 0.4, y - 0.4, x + 0.4, y + w + 0.4)
    return (x - 0.4, y - 0.4, x + w + 0.4, y + h + 0.4)


def boxes_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def in_work_area(b: tuple[float, float, float, float]) -> bool:
    return b[0] >= 10.0 and b[2] <= 1148.0 and b[1] >= 12.0 and b[3] <= 812.0


def seg_intersects_box(p0: tuple[float, float], p1: tuple[float, float], box: tuple[float, float, float, float]) -> bool:
    x1, y1, x2, y2 = box
    if max(p0[0], p1[0]) < x1 or min(p0[0], p1[0]) > x2 or max(p0[1], p1[1]) < y1 or min(p0[1], p1[1]) > y2:
        return False
    for k in range(13):
        t = k / 12.0
        px = p0[0] + t * (p1[0] - p0[0])
        py = p0[1] + t * (p1[1] - p0[1])
        if x1 <= px <= x2 and y1 <= py <= y2:
            return True
    return False


def is_in_old_legend(x: float, y: float) -> bool:
    return x < 380.0 and y < 120.0


def is_in_old_title_block(x: float, y: float) -> bool:
    return x > 845.0 and y < 110.0


def is_old_frame_or_legend_entity(e) -> bool:
    lay = e.dxf.layer
    tp = e.dxftype()
    if lay == "KHUNG":
        return True
    if tp == "LWPOLYLINE":
        pts = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
        if not pts:
            return True
        if all(is_in_old_legend(px, py) for px, py in pts):
            return True
        if all(is_in_old_title_block(px, py) for px, py in pts):
            return True
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if (max(xs) - min(xs)) > 1000 and (max(ys) - min(ys)) > 700:
            return True
    elif tp in ("CIRCLE", "ARC"):
        cx, cy = e.dxf.center.x, e.dxf.center.y
        if is_in_old_legend(cx, cy):
            return True
    elif tp == "LINE":
        if is_in_old_legend(e.dxf.start.x, e.dxf.start.y) or is_in_old_title_block(e.dxf.start.x, e.dxf.start.y):
            return True
    elif tp == "TEXT":
        ix, iy = e.dxf.insert.x, e.dxf.insert.y
        txt = e.dxf.text.strip()
        if "SƠ ĐỒ NGUYÊN LÝ LƯỚI ĐIỆN" in txt or "QUY HOẠCH PHÁT TRIỂN" in txt:
            return True
        if is_in_old_legend(ix, iy) or is_in_old_title_block(ix, iy):
            return True
        if e.dxf.halign == 1 and e.dxf.valign == 2 and e.dxf.align_point.y < 115:
            return True
    return False


def is_22kv_tertiary_entity(e, bus_map) -> bool:
    """Return True if entity belongs to a 22kV tertiary branch or fragmented old coil symbol in the 8 transformer bays."""
    lay = e.dxf.layer
    tp = e.dxftype()
    if lay not in ("LINE_110", "LINE_220"):
        return False
    for hv, lv, *_ in XFMRS:
        hb = bus_map[hv][5]; lb = bus_map[lv][5]
        cx = (hb[0] + hb[2]) / 2.0
        y1, y2 = lb[3] + 0.3, hb[1] - 0.3
        stems, _, yb, yt = XFMR_STEMS[hv]
        if tp == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
            if not pts or not all(cx - 35 <= x <= cx + 45 and y1 <= y <= y2 for x, y in pts):
                continue
            if lay == "LINE_110":
                return True
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            pxc = (min(xs) + max(xs)) / 2.0
            near_s = min(stems, key=lambda sx: abs(pxc - sx))
            # Remove broken old transformer coil arcs/ticks between y_bot and y_top, keeping vertical stem & breaker boxes
            if abs(pxc - near_s) <= 7.0 and min(ys) >= yb - 0.6 and max(ys) <= yt + 0.6:
                is_vert_stem = len(pts) == 2 and (max(xs) - min(xs)) < 0.35 and abs(pxc - near_s) < 0.4
                if not is_vert_stem:
                    return True
            if min(xs) >= near_s + 0.8 and (max(xs) - min(xs)) < 6.5 and (max(ys) - min(ys)) < 6.5:
                return True
        elif tp in ("CIRCLE", "ARC") and lay == "LINE_220":
            c = e.dxf.center
            if cx - 35 <= c.x <= cx + 45 and y1 <= c.y <= y2:
                near_s = min(stems, key=lambda sx: abs(c.x - sx))
                if abs(c.x - near_s) <= 7.5 and yb - 1.5 <= c.y <= yt + 1.5:
                    return True
                if c.x >= near_s + 2.0 and e.dxf.radius < 2.5:
                    return True
    return False


def main():
    src = ezdxf.readfile(R2_DXF)
    smsp = src.modelspace()
    bus_map = {b[0]: b for b in BUSES}

    doc = ezdxf.new("R2010")
    doc.styles.add("VN_STYLE", font="arial.ttf")
    doc.styles.add("VN_BOLD", font="arialbd.ttf")
    doc.styles.add("VN_TIMES_BOLD", font="timesbd.ttf")
    doc.linetypes.add("DASHED", pattern=[0.6, 0.4, -0.2])

    layer_defs = [
        ("TRAM_500", 7, "CONTINUOUS"),
        ("TRAM_500_QH", 7, "DASHED"),
        ("LINE_220", 1, "CONTINUOUS"),
        ("LINE_220_QH", 1, "DASHED"),
        ("LINE_110", 5, "CONTINUOUS"),
        ("LINE_110_QH", 5, "DASHED"),
        ("PHU_TAI", 5, "CONTINUOUS"),
        ("NGUON_PHAT", 3, "CONTINUOUS"),
        ("TEXT_TITLE", 7, "CONTINUOUS"),
        ("TEXT_SUBSTATION", 7, "CONTINUOUS"),
        ("TEXT_INFO", 7, "CONTINUOUS"),
        ("DAY_DAN", 4, "CONTINUOUS"),
        ("MUI_TEN", 7, "CONTINUOUS"),
        ("TIEU_DE", 7, "CONTINUOUS"),
    ]
    for lname, lcol, llt in layer_defs:
        if lname not in doc.layers:
            doc.layers.add(lname, color=lcol, linetype=llt)

    msp = doc.modelspace()

    removed_22kv = 0
    line_spec_texts = []
    station_name_items = []
    arrow_geoms = []
    arrow_stems = []
    idx_map = {}

    for src_idx, e in enumerate(smsp):
        if is_old_frame_or_legend_entity(e):
            continue
        if is_22kv_tertiary_entity(e, bus_map):
            removed_22kv += 1
            continue

        tp = e.dxftype()
        lay = e.dxf.layer

        if tp == "LWPOLYLINE":
            pts = [(round(float(p[0]), 2), round(float(p[1]), 2)) for p in e.get_points("xy")]
            if lay in ("PHU_TAI", "NGUON_PHAT") and len(pts) == 3:
                msp.add_solid(pts, dxfattribs={"layer": lay})
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                arrow_geoms.append(((min(xs)+max(xs))/2, (min(ys)+max(ys))/2, min(xs), min(ys), max(xs), max(ys), lay))
                continue
            if lay in ("PHU_TAI", "NGUON_PHAT") and len(pts) == 2:
                arrow_stems.append((pts[0][0], pts[0][1], pts[1][0], pts[1][1], lay))

            new_e = msp.add_lwpolyline(pts, close=e.closed, dxfattribs={"layer": lay})
            idx_map[src_idx] = new_e
        elif tp == "LINE":
            p1 = (round(e.dxf.start.x, 2), round(e.dxf.start.y, 2))
            p2 = (round(e.dxf.end.x, 2), round(e.dxf.end.y, 2))
            msp.add_line(p1, p2, dxfattribs={"layer": lay})
        elif tp == "SOLID":
            spts = [
                (round(e.dxf.vtx0.x, 2), round(e.dxf.vtx0.y, 2)),
                (round(e.dxf.vtx1.x, 2), round(e.dxf.vtx1.y, 2)),
                (round(e.dxf.vtx2.x, 2), round(e.dxf.vtx2.y, 2)),
                (round(e.dxf.vtx3.x, 2), round(e.dxf.vtx3.y, 2)),
            ]
            msp.add_solid(spts, dxfattribs={"layer": lay})
        elif tp == "CIRCLE":
            msp.add_circle((round(e.dxf.center.x, 2), round(e.dxf.center.y, 2)), round(e.dxf.radius, 2), dxfattribs={"layer": lay})
        elif tp == "ARC":
            msp.add_arc(
                (round(e.dxf.center.x, 2), round(e.dxf.center.y, 2)),
                round(e.dxf.radius, 2),
                round(e.dxf.start_angle, 4),
                round(e.dxf.end_angle, 4),
                dxfattribs={"layer": lay},
            )
        elif tp == "TEXT":
            txt = e.dxf.text.strip()
            ix, iy = round(e.dxf.insert.x, 2), round(e.dxf.insert.y, 2)
            if RE_VOLT.match(txt) or RE_VOLT_RATIO.match(txt) or RE_CAP.match(txt) or txt in ("MVA", "kV"):
                continue
            if txt.startswith("ĐI ") or lay == "TEXT_SUBSTATION":
                station_name_items.append((ix, iy, txt.upper(), round(e.dxf.rotation, 2)))
                continue
            if "Đường dây cấp 220kV" in txt:
                msp.add_text(txt, height=1.7, rotation=0.0, dxfattribs={
                    "layer": "TEXT_INFO", "style": "VN_STYLE", "insert": (ix, iy)
                })
                continue
            line_spec_texts.append((ix, iy, txt))

    print(f"Removed {removed_22kv} 22kV tertiary entities; {len(arrow_geoms)} SOLID load/gen arrows; {len(station_name_items)} station names.")

    # --- Add the TWO Custom Title & Result Summary Boxes ---
    lb_x1, lb_y1, lb_x2, lb_y2 = 35.0, 22.0, 425.0, 92.0
    msp.add_lwpolyline([(lb_x1, lb_y1), (lb_x2, lb_y1), (lb_x2, lb_y2), (lb_x1, lb_y2)], close=True, dxfattribs={"layer": "TIEU_DE"})

    rb_x1, rb_y1, rb_x2, rb_y2 = 465.0, 22.0, 660.0, 56.0
    msp.add_lwpolyline([(rb_x1, rb_y1), (rb_x2, rb_y1), (rb_x2, rb_y2), (rb_x1, rb_y2)], close=True, dxfattribs={"layer": "TIEU_DE"})

    title_texts = [
        (43.0, 74.0, 10.2, "VN_TIMES_BOLD", "TIEU_DE", "HỆ THỐNG ĐIỆN KHU VỰC AN GIANG NĂM 2030"),
        (45.0, 57.5, 5.2, "VN_BOLD", "TIEU_DE", "- Nguồn điện:"),
        (45.0, 43.0, 5.2, "VN_BOLD", "TIEU_DE", "- Phụ tải:"),
        (45.0, 28.5, 5.2, "VN_BOLD", "TIEU_DE", "- Chế độ vận hành:"),
        (475.0, 42.5, 4.8, "VN_STYLE", "TIEU_DE", "Pmax Hệ thống"),
        (575.0, 42.5, 4.8, "VN_STYLE", "TIEU_DE", "$"),
        (475.0, 28.5, 4.8, "VN_STYLE", "TIEU_DE", "Tổn thất hệ thống"),
        (575.0, 28.5, 4.8, "VN_STYLE", "TIEU_DE", "!"),
    ]
    for tx, ty, th, tst, tlay, tstr in title_texts:
        msp.add_text(tstr, height=th, rotation=0.0, dxfattribs={
            "layer": tlay, "style": tst, "insert": (tx, ty)
        })

    # --- Draw crisp, standardized 2-winding MBA circles (HV=LINE_220 Red + LV=LINE_110 Blue) & PURPLE (color=6) SOLID arrows ---
    # Line MUI_TEN arrows have L_ahead=2.5, L_back=1.8, W_half=1.65 (total len=4.3, width=3.3).
    # Transformer arrows are noticeably smaller: L_ahead=1.5, L_back=1.1, W_half=1.05 (total len=2.6, width=2.1).
    pe_arrows = []  # (tri_pts, col_idx)
    xfmr_boxes = []
    for hv, lv, mva, tap, units, pdx, pdy in XFMRS:
        stems, y_arr, yb, yt = XFMR_STEMS[hv]
        cy_hv = round(yt - XFMR_COIL_R, 2)
        cy_lv = round(yb + XFMR_COIL_R, 2)
        for sx in stems:
            msp.add_circle((round(sx, 2), cy_hv), XFMR_COIL_R, dxfattribs={"layer": "LINE_220"})
            msp.add_circle((round(sx, 2), cy_lv), XFMR_COIL_R, dxfattribs={"layer": "LINE_110"})
            xfmr_boxes.append((sx - XFMR_COIL_R - 0.5, yb - 0.5, sx + XFMR_COIL_R + 0.5, yt + 0.5))

            L_a, L_b, W_h = 1.5, 1.1, 1.05
            # Pointing strictly DOWN (0, -1) from HV 220kV -> LV 110kV
            tip = (round(sx, 2), round(y_arr - L_a, 2))
            w1 = (round(sx - W_h, 2), round(y_arr + L_b, 2))
            w2 = (round(sx + W_h, 2), round(y_arr + L_b, 2))
            pe_arrows.append(([tip, w1, w2], 6))  # color=6 (Magenta / Purple)

    # --- Build Obstacle Table ---
    occupied_boxes = [
        (lb_x1 - 2.0, lb_y1 - 2.0, lb_x2 + 2.0, lb_y2 + 2.0),
        (rb_x1 - 2.0, rb_y1 - 2.0, rb_x2 + 2.0, rb_y2 + 2.0),
    ] + xfmr_boxes
    line_segments = []
    for e in msp:
        if e.dxftype() == "TEXT":
            ins = e.dxf.insert
            occupied_boxes.append(approx_text_box(ins.x, ins.y, e.dxf.text, e.dxf.height, e.dxf.rotation))
        elif e.dxftype() == "LWPOLYLINE" and e.dxf.layer in ("LINE_220", "LINE_110", "TRAM_500", "PHU_TAI", "NGUON_PHAT"):
            pts = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
            for i in range(len(pts) - 1):
                line_segments.append((pts[i], pts[i + 1]))

    for _, _, bx1, by1, bx2, by2, _ in arrow_geoms:
        occupied_boxes.append((bx1 - 0.6, by1 - 0.6, bx2 + 0.6, by2 + 0.6))

    for bid, u, pname, vn, role, box, val in BUSES:
        occupied_boxes.append((box[0] - 0.4, box[1] - 0.4, box[2] + 0.4, box[3] + 0.4))

    for tri, _ in pe_arrows:
        xs = [p[0] for p in tri]; ys = [p[1] for p in tri]
        occupied_boxes.append((min(xs) - 0.4, min(ys) - 0.4, max(xs) + 0.4, max(ys) + 0.4))

    def place_tag(ax: float, ay: float, txt: str, h: float, candidates: list, line_pen: float = 550.0, rot_pen: float = 2.5) -> tuple[float, float, float]:
        c0 = candidates[0]
        best = (round(ax + c0[0], 2), round(ay + c0[1], 2), float(c0[2]) if len(c0) > 2 else 0.0)
        best_score = 1e18
        for c in candidates:
            dx, dy = c[0], c[1]
            rot = float(c[2]) if len(c) > 2 else 0.0
            px, py = round(ax + dx, 2), round(ay + dy, 2)
            tb = approx_text_box(px, py, txt, h, rot)
            if not in_work_area(tb):
                continue
            ov_text = sum(1 for ob in occupied_boxes if boxes_overlap(tb, ob))
            ov_line = sum(1 for s0, s1 in line_segments if seg_intersects_box(s0, s1, tb))
            dist = math.hypot(dx, dy) + (rot_pen if rot != 0.0 else 0.0)
            score = ov_text * 10000.0 + ov_line * line_pen + dist
            if score < best_score:
                best_score = score
                best = (px, py, rot)
                if ov_text == 0 and ov_line == 0:
                    break
        occupied_boxes.append(approx_text_box(best[0], best[1], txt, h, best[2]))
        return best

    full_arrows = []
    for acx, acy, bx1, by1, bx2, by2, lay in arrow_geoms:
        fx1, fy1, fx2, fy2 = bx1, by1, bx2, by2
        for sx1, sy1, sx2, sy2, slay in arrow_stems:
            if slay == lay and min(
                math.hypot(sx1 - acx, sy1 - acy), math.hypot(sx2 - acx, sy2 - acy)
            ) < 15.0:
                fx1 = min(fx1, sx1, sx2); fy1 = min(fy1, sy1, sy2)
                fx2 = max(fx2, sx1, sx2); fy2 = max(fy2, sy1, sy2)
        full_arrows.append((acx, acy, fx1, fy1, fx2, fy2, lay))

    # --- STEP 1: Control lines & Busbar Names @bus/U/Name (WHITE=7, BOLD, snug on busbar) ---
    pe_texts = []
    pe_texts.append((35.0, 795.0, 3.2, 0.0, "*AnGiang-2030/3/0/0", None))
    pe_texts.append((35.0, 789.0, 3.2, 0.0, "**0.95/63202/220", None))
    occupied_boxes.append(approx_text_box(35.0, 795.0, "*AnGiang-2030/3/0/0", 3.2))
    occupied_boxes.append(approx_text_box(35.0, 789.0, "**0.95/63202/220", 3.2))

    h_bus = 1.75
    for bid, u, pname, vn, role, box, val in BUSES:
        bx1, by1, bx2, by2 = box
        cx = (bx1 + bx2) / 2.0
        cy = (by1 + by2) / 2.0
        btag = f"@{bid}/{u}/{pname}"
        w_est = len(btag) * h_bus * 0.65
        bw, bh = bx2 - bx1, by2 - by1
        if bh > bw * 2.0:
            cands = [
                (-w_est / 2, by2 + 1.2 - cy, 0.0),
                (bx2 + 1.2 - cx, cy - 0.8 - cy, 0.0),
                (bx1 - w_est - 1.2 - cx, cy - 0.8 - cy, 0.0),
                (-w_est / 2, by1 - 2.6 - cy, 0.0),
            ]
        elif role in ("EXT_LOAD", "EXT_GEN"):
            cands = [
                (bx2 + 1.5 - cx, cy - 0.8 - cy, 0.0),
                (bx1 - w_est - 1.5 - cx, cy - 0.8 - cy, 0.0),
                (-w_est / 2, by2 + 1.5 - cy, 0.0),
                (-w_est / 2, by1 - 3.0 - cy, 0.0),
            ]
        else:
            cands = [
                (bx2 + 1.2 - cx, by1 - 0.3 - cy, 0.0),
                (bx1 - w_est - 1.2 - cx, by1 - 0.3 - cy, 0.0),
                (bx1 - cx, by2 + 1.0 - cy, 0.0),
                (-w_est / 2, by2 + 1.2 - cy, 0.0),
                (bx2 + 1.2 - cx, by2 + 1.2 - cy, 0.0),
                (bx1 - w_est - 1.2 - cx, by2 + 1.2 - cy, 0.0),
                (bx1 - cx, by1 - 2.7 - cy, 0.0),
            ]
        tx, ty, tr = place_tag(cx, cy, btag, h_bus, cands, line_pen=650.0)
        pe_texts.append((tx, ty, h_bus, tr, btag, 7))

    # --- STEP 2: Load/Gen Arrows -> ~ / & -> STATION NAME ---
    used_arrows = set()
    bus_arrow_pairs = []
    for bid, u, pname, vn, role, box, val in BUSES:
        if role not in ("LOAD", "GEN", "LOAD_GEN") and not (role == "110_220" and val > 0):
            continue
        bcx = (box[0] + box[2]) / 2.0
        bcy = (box[1] + box[3]) / 2.0
        if role == "LOAD_GEN":
            blue_idx = min(
                (i for i, a in enumerate(full_arrows) if a[6] == "PHU_TAI"),
                key=lambda i: math.hypot(full_arrows[i][0] - bcx, full_arrows[i][1] - bcy),
            )
            green_idx = min(
                (i for i, a in enumerate(full_arrows) if a[6] == "NGUON_PHAT"),
                key=lambda i: math.hypot(full_arrows[i][0] - bcx, full_arrows[i][1] - bcy),
            )
            used_arrows.add(blue_idx)
            used_arrows.add(green_idx)
            p_load = round(val * 0.8)
            p_gen = round(100 * 0.8)
            q_gen = round(p_gen * 0.3287)
            bus_arrow_pairs.append((bid, f"~{bid}/{p_load}", full_arrows[blue_idx], "TỊNH BIÊN"))
            bus_arrow_pairs.append((bid, f"&{bid}/{p_gen}+{q_gen}", full_arrows[green_idx], "ĐMT VĂN GIÁO 1, 2"))
        elif role == "GEN":
            idx = min(
                (i for i, a in enumerate(full_arrows) if a[6] == "NGUON_PHAT" and i not in used_arrows),
                key=lambda i: math.hypot(full_arrows[i][0] - bcx, full_arrows[i][1] - bcy),
            )
            used_arrows.add(idx)
            p_mw = round(val * 0.8)
            q_mvar = round(p_mw * 0.3287)
            bus_arrow_pairs.append((bid, f"&{bid}/{p_mw}+{q_mvar}", full_arrows[idx], None))
        else:
            idx = min(
                (i for i, a in enumerate(full_arrows) if a[6] == "PHU_TAI" and i not in used_arrows),
                key=lambda i: math.hypot(full_arrows[i][0] - bcx, full_arrows[i][1] - bcy),
            )
            used_arrows.add(idx)
            p_mw = round(val * 0.8)
            hint = "NC LONG XUYÊN 2" if bid == 63104 else None
            bus_arrow_pairs.append((bid, f"~{bid}/{p_mw}", full_arrows[idx], hint))

    unmatched_station_items = list(station_name_items)
    h_lg = 1.65
    h_st = 2.4

    for bid, lg_tag, arr, hint in bus_arrow_pairs:
        acx, acy, fx1, fy1, fx2, fy2, alay = arr
        bx1, by1, bx2, by2 = bus_map[bid][5]
        bcx, bcy = (bx1 + bx2) / 2.0, (by1 + by2) / 2.0
        arr_cx, arr_cy = (fx1 + fx2) / 2.0, (fy1 + fy2) / 2.0
        if abs(arr_cy - bcy) >= abs(arr_cx - bcx) or alay == "NGUON_PHAT":
            d_kind = "ABOVE" if arr_cy > bcy else "BELOW"
        else:
            d_kind = "RIGHT" if arr_cx > bcx else "LEFT"

        if hint is not None:
            cand_i = next(i for i, it in enumerate(unmatched_station_items) if it[2] == hint)
        else:
            cand_i = min(
                (i for i, it in enumerate(unmatched_station_items) if not it[2].startswith("ĐI ") and it[2] != "TRẠM CẮT PHÚ QUỐC"),
                key=lambda i: math.hypot(unmatched_station_items[i][0] - acx, unmatched_station_items[i][1] - acy),
            )
        _, _, st_txt, _ = unmatched_station_items.pop(cand_i)

        w_tag = len(lg_tag) * h_lg * 0.65
        w_st = len(st_txt) * h_st * 0.65

        if d_kind == "ABOVE":
            lg_cands = [
                (-w_tag / 2, fy2 - acy + 1.2, 0.0),
                (fx2 - acx + 1.5, -0.8, 0.0),
                (fx1 - acx - w_tag - 1.5, -0.8, 0.0),
            ]
            lx, ly, lr = place_tag(acx, acy, lg_tag, h_lg, lg_cands, line_pen=700.0)
            pe_texts.append((lx, ly, h_lg, lr, lg_tag, None))
            st_cands = [
                (-w_st / 2, h_lg + 1.0, 0.0),
                (-w_st / 2, -(h_st + 1.2), 0.0),
                (w_tag / 2 + 1.8, -0.4, 0.0),
                (-w_st - w_tag / 2 - 1.8, -0.4, 0.0),
            ]
            sx, sy, sr = place_tag(lx + w_tag / 2, ly, st_txt, h_st, st_cands, line_pen=700.0)
        else:
            lg_cands = [
                (-w_tag / 2, fy1 - acy - 2.5, 0.0),
                (-w_tag / 2, fy1 - acy - 4.3, 0.0),
                (fx2 - acx + 1.5, -0.8, 0.0),
                (fx1 - acx - w_tag - 1.5, -0.8, 0.0),
            ]
            lx, ly, lr = place_tag(acx, acy, lg_tag, h_lg, lg_cands, line_pen=700.0)
            pe_texts.append((lx, ly, h_lg, lr, lg_tag, None))
            st_cands = [
                (-w_st / 2, -3.2, 0.0),
                (-w_st / 2, -5.0, 0.0),
                (-w_st / 2, 2.4, 0.0),
                (w_tag / 2 + 2.0, -0.5, 0.0),
                (-w_st - w_tag / 2 - 2.0, -0.5, 0.0),
            ]
            sx, sy, sr = place_tag(lx + w_tag / 2, ly, st_txt, h_st, st_cands, line_pen=700.0)

        msp.add_text(st_txt, height=h_st, rotation=sr, dxfattribs={
            "layer": "TEXT_SUBSTATION", "style": "VN_BOLD", "insert": (sx, sy)
        })

    # --- Place 220/110kV Substation Names LARGER & PROMINENT (h=3.6, VN_BOLD, WHITE=7) in freed right-side space! ---
    h_220_st = 3.6
    SPECIAL_TARGET = {
        "TRẠM CẮT PHÚ QUỐC": (187.0, 696.0),
    }
    for ix, iy, st_txt, st_rot in unmatched_station_items:
        if st_txt.startswith("ĐI "):
            st_cands = [
                (0.0, 0.0, 0.0), (0.0, 2.0, 0.0), (0.0, -2.5, 0.0),
                (3.0, 0.0, 0.0), (-5.0, 0.0, 0.0), (-5.0, 3.0, 0.0), (3.0, -3.5, 0.0),
            ]
            sx, sy, sr = place_tag(ix, iy, st_txt, h_st, st_cands, line_pen=700.0)
            msp.add_text(st_txt, height=h_st, rotation=sr, dxfattribs={
                "layer": "TEXT_SUBSTATION", "style": "VN_BOLD", "insert": (sx, sy)
            })
            continue

        if st_txt in SPECIAL_TARGET:
            w_est = len(st_txt) * h_st * 0.65
            ax, ay = SPECIAL_TARGET[st_txt]
            cands = [(-w_est / 2, -2.8, 0.0), (-w_est / 2, 1.5, 0.0), (2.0, -1.0, 0.0)]
            sx, sy, sr = place_tag(ax, ay, st_txt, h_st, cands, line_pen=700.0)
            msp.add_text(st_txt, height=h_st, rotation=sr, dxfattribs={
                "layer": "TEXT_SUBSTATION", "style": "VN_BOLD", "insert": (sx, sy)
            })
            continue

        # 220/110kV hub stations! Make them larger (h=3.6) and prominent right beside the 2-winding transformers!
        best_bus = min(
            (b for b in BUSES if b[4] in ("220", "SLACK")),
            key=lambda b: math.hypot(ix - (b[5][0] + b[5][2]) / 2.0, iy - (b[5][1] + b[5][3]) / 2.0),
        )
        hbox = best_bus[5]
        cx = (hbox[0] + hbox[2]) / 2.0
        cy = (hbox[1] + hbox[3]) / 2.0 - 15.0  # center of transformer bay
        w_est = len(st_txt) * h_220_st * 0.65
        # Since 22kV tertiary was removed, the right side (cx + 12) of the transformer bay is wide open!
        cands = [
            (13.0, -1.0, 0.0), (16.0, -1.0, 0.0), (13.0, 4.0, 0.0), (13.0, -5.5, 0.0),
            (-w_est - 12.0, -1.0, 0.0), (-w_est - 12.0, 4.0, 0.0),
            (hb_off := (hbox[2] - cx + 2.0), 17.0, 0.0),
        ]
        sx, sy, sr = place_tag(cx, cy, st_txt, h_220_st, cands, line_pen=800.0)
        msp.add_text(st_txt, height=h_220_st, rotation=sr, dxfattribs={
            "layer": "TEXT_SUBSTATION", "style": "VN_BOLD", "insert": (sx, sy)
        })

    # --- STEP 3: External Tie Loads ~bus/P & Gens &bus/P+Q ---
    ext_lg_candidates = [
        (3.0, -6.5), (-11.0, -6.5), (3.0, 4.0), (-14.0, 4.0),
        (7.5, -3.5), (-18.0, -3.5), (3.0, -11.0), (-11.0, -11.0),
    ]
    for bid, u, pname, vn, role, box, val in BUSES:
        cx = (box[0] + box[2]) / 2.0
        cy = (box[1] + box[3]) / 2.0
        if role == "EXT_LOAD":
            ltag = f"~{bid}/{val}"
            lx, ly, lr = place_tag(cx, cy, ltag, h_lg, ext_lg_candidates)
            pe_texts.append((lx, ly, h_lg, lr, ltag, None))
        elif role == "EXT_GEN":
            q_mvar = round(val * 0.3287)
            gtag = f"&{bid}/{val}+{q_mvar}"
            gx, gy, gr = place_tag(cx, cy, gtag, h_lg, ext_lg_candidates)
            pe_texts.append((gx, gy, h_lg, gr, gtag, None))

    # --- STEP 4: Transformers #HV-LV/MVA/tap/units (CYAN=4, BOLD) ---
    for hv, lv, mva, tap, units, pdx, pdy in XFMRS:
        hbox = bus_map[hv][5]
        lbox = bus_map[lv][5]
        cx = (hbox[0] + hbox[2]) / 2.0
        cy = ((hbox[1] + hbox[3]) / 2.0 + (lbox[1] + lbox[3]) / 2.0) / 2.0
        xtag = f"#{hv}-{lv}/{mva}/{tap}/{units}"
        cands = [(-38.0, -2.0), (-38.0, 2.5), (-38.0, -6.0), (14.0, -6.5), (14.0, 4.5), (-40.0, -10.0)]
        xx, xy, xr = place_tag(cx, cy, xtag, 1.65, cands)
        pe_texts.append((xx, xy, 1.65, xr, xtag, None))

    # --- STEP 5: Transmission Arrows (MUI_TEN) & Compact #from-to/L/S/c Tags ---
    STAGGER_SEGT = {
        (67101, 67113): 0.35,
        (67101, 67115): 0.65,
        (67101, 67114): 0.42,
        (67101, 67117): 0.60,
        (67101, 67116): 0.28,
        (67101, 67118): 0.55,
        (67101, 67119): 0.50,
        (63101, 63126): 0.45,
        (63101, 63125): 0.60,
        (63130, 63101): 0.68,
        (63101, 63123): 0.40,
        (63103, 63135): 0.78,
        (99104, 63139): 0.65,
    }
    for u, v, L, S, ckt, volt, src_pi, si, st, rev in LINES:
        st = STAGGER_SEGT.get((u, v), st)
        e = idx_map[src_pi]
        pts = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
        p0, p1 = pts[si], pts[si + 1]
        a, b = (p1, p0) if rev else (p0, p1)
        dx, dy = b[0] - a[0], b[1] - a[1]
        seg_len = math.hypot(dx, dy)
        ux, uy = dx / seg_len, dy / seg_len
        nx, ny = -uy, ux

        mx = round(a[0] + st * dx, 2)
        my = round(a[1] + st * dy, 2)

        L_ahead, L_back, W_half = 2.5, 1.8, 1.65
        tip = (round(mx + ux * L_ahead, 2), round(my + uy * L_ahead, 2))
        w1 = (round(mx - ux * L_back + nx * W_half, 2), round(my - uy * L_back + ny * W_half, 2))
        w2 = (round(mx - ux * L_back - nx * W_half, 2), round(my - uy * L_back - ny * W_half, 2))
        col_idx = 1 if volt == 220 else 5
        pe_arrows.append(([tip, w1, w2], col_idx))
        occupied_boxes.append((mx - 2.6, my - 2.6, mx + 2.6, my + 2.6))

        l_str = str(int(L)) if abs(L - round(L)) < 1e-6 else f"{L:.1f}"
        ltag = f"#{u}-{v}/{l_str}/{S}/{ckt}"
        h_line = 1.40

        if abs(ux) >= abs(uy):
            lcands = [
                (-8.5, 2.3, 0.0), (-8.5, -3.9, 0.0),
                (-16.0, 2.3, 0.0), (-16.0, -3.9, 0.0),
                (3.0, 2.3, 0.0), (3.0, -3.9, 0.0),
                (-8.5, 5.2, 0.0), (-8.5, -6.8, 0.0),
                (-22.0, 5.2, 0.0), (8.0, 5.2, 0.0),
            ]
        else:
            lcands = [
                (2.4, -0.7, 0.0), (-18.5, -0.7, 0.0),
                (-0.8, -7.5, 90.0), (2.4, -7.5, 90.0), (-0.8, 3.2, 90.0), (2.4, 3.2, 90.0),
                (2.4, 3.5, 0.0), (-18.5, 3.5, 0.0), (2.4, -4.5, 0.0), (-18.5, -4.5, 0.0),
                (-0.8, -16.0, 90.0), (2.4, -16.0, 90.0),
                (6.0, -0.7, 0.0), (-23.0, -0.7, 0.0),
            ]
        lx, ly, lr = place_tag(mx, my, ltag, h_line, lcands, line_pen=700.0)
        pe_texts.append((lx, ly, h_line, lr, ltag, None))

    # --- STEP 6: Re-place small ACSR/ACKP/ALMELEC/XLPE labels (h=1.35) rotating 90 deg cleanly along vertical corridors! ---
    spec_h = 1.35
    spec_cands = [
        # Horizontal candidates near original spot
        (0.0, 0.0, 0.0), (0.0, 2.8, 0.0), (0.0, -3.0, 0.0),
        (5.0, 2.8, 0.0), (-7.0, 2.8, 0.0), (5.0, -3.0, 0.0), (-7.0, -3.0, 0.0),
        # Rotated 90 deg candidates directly in gap (dx around 0..1) and stepping laterally clear of parallel wires
        (0.5, -5.0, 90.0), (1.0, 0.0, 90.0), (0.5, -12.0, 90.0), (0.5, 4.0, 90.0),
        (2.5, -6.0, 90.0), (4.5, -6.0, 90.0), (-2.0, -6.0, 90.0), (-4.0, -6.0, 90.0),
        (6.5, -6.0, 90.0), (9.0, -6.0, 90.0), (-6.5, -6.0, 90.0), (-9.0, -6.0, 90.0),
        (2.5, 2.0, 90.0), (5.0, 2.0, 90.0), (-2.5, 2.0, 90.0), (-5.0, 2.0, 90.0),
        (2.5, -14.0, 90.0), (5.5, -14.0, 90.0), (-2.5, -14.0, 90.0), (-5.5, -14.0, 90.0),
        (0.5, -24.0, 90.0), (3.5, -24.0, 90.0), (-3.5, -24.0, 90.0), (7.0, -24.0, 90.0), (-7.0, -24.0, 90.0),
        (11.5, -6.0, 90.0), (-11.5, -6.0, 90.0), (14.5, -6.0, 90.0), (-14.5, -6.0, 90.0),
        # Wider horizontal fallbacks
        (0.0, 6.0, 0.0), (0.0, -6.0, 0.0), (10.0, 3.5, 0.0), (-14.0, 3.5, 0.0),
    ]
    for ix, iy, txt in line_spec_texts:
        # Very high line_pen (12000.0) & low rot_pen (0.5) so labels overlapping vertical wires rotate 90 deg clear of wires!
        sx, sy, sr = place_tag(ix, iy, txt, spec_h, spec_cands, line_pen=12000.0, rot_pen=0.5)
        msp.add_text(txt, height=spec_h, rotation=sr, dxfattribs={
            "layer": "TEXT_INFO", "style": "VN_STYLE", "insert": (sx, sy)
        })

    for x, y, h, rot, txt, col_ov in pe_texts:
        attrs = {"layer": "DAY_DAN", "style": "VN_BOLD", "insert": (x, y)}
        if col_ov is not None:
            attrs["color"] = col_ov
        msp.add_text(txt, height=h, rotation=rot, dxfattribs=attrs)

    for tri, col_idx in pe_arrows:
        msp.add_solid(tri, dxfattribs={"layer": "MUI_TEN", "color": col_idx})

    auditor = doc.audit()
    assert len(auditor.errors) == 0, f"DXF audit errors: {auditor.errors}"
    saved_dxfs = []
    for dxf_path in DXF_CANDIDATES:
        try:
            doc.saveas(dxf_path)
            saved_dxfs.append(dxf_path)
        except PermissionError:
            print(f"Skipped {dxf_path} (open/locked in AutoCAD)")
    assert saved_dxfs, "Failed to write any output DXF file!"
    OUT_DXF = saved_dxfs[0]

    # --- Export AutoLISP matching ALL entities in msp ---
    lisp = [
        ";;; ============================================================================",
        ";;; SO DO NGUYEN LY LUOI DIEN TINH AN GIANG NAM 2030 - CHUAN PE.EXE (PSS/E-30.2)",
        ";;; - Bo doan noi 22kV, MBA 2 cuon day co mui ten dong cong suat mau tim (6)",
        ";;; - Ten tram 220/110kV co chu lon (3.6) noi bat, mau trang (7), in dam",
        ";;; - Mui ten phu tai & nguon phat to dac SOLID, xep ~ / & ngay duoi mui ten",
        ";;; - Thong so day AC... xoay doc khi can de khong bi che giua 2 duong day",
        ";;; Command: DRAW-ANGIANG-2030-PE",
        ";;; ============================================================================",
        "(defun c:draw-angiang-2030-pe ( / )",
        '  (setvar "CMDECHO" 0)',
        '  (setvar "OSMODE" 0)',
        '  (setvar "FILLMODE" 1)',
        '  (setvar "LTSCALE" 12.0)',
        '  (if (not (tblsearch "LTYPE" "DASHED")) (command "_.-LINETYPE" "_L" "DASHED" "acad.lin" ""))',
        '  (defun ag-mkstyle (sname fname)',
        '    (if (not (tblsearch "STYLE" sname))',
        '      (entmake (list \'(0 . "STYLE") \'(100 . "AcDbSymbolTableRecord") \'(100 . "AcDbTextStyleTableRecord")',
        '                     (cons 2 sname) \'(70 . 0) \'(40 . 0.0) \'(41 . 1.0) \'(50 . 0.0)',
        '                     \'(71 . 0) \'(42 . 5.0) (cons 3 fname) \'(4 . "")))',
        '    )',
        '  )',
        '  (ag-mkstyle "VN_STYLE" "arial.ttf")',
        '  (ag-mkstyle "VN_BOLD" "arialbd.ttf")',
        '  (ag-mkstyle "VN_TIMES_BOLD" "timesbd.ttf")',
        '  (defun ag-layer (name col lt)',
        '    (if (not (tblsearch "LAYER" name))',
        '      (entmake (list \'(0 . "LAYER") \'(100 . "AcDbSymbolTableRecord") \'(100 . "AcDbLayerTableRecord")',
        '                     (cons 2 name) \'(70 . 0) (cons 62 col) (cons 6 lt)))',
        '    )',
        '  )',
    ]
    for lname, lcol, llt in layer_defs:
        lisp.append(f'  (ag-layer "{lname}" {lcol} "{llt}")')

    lisp.extend([
        '  (defun ag-pline (pts closed lay)',
        '    (entmake (append',
        '      (list \'(0 . "LWPOLYLINE") \'(100 . "AcDbEntity") (cons 8 lay)',
        '            \'(100 . "AcDbPolyline") (cons 90 (length pts)) (cons 70 (if closed 1 0)))',
        '      (mapcar \'(lambda (p) (list 10 (float (car p)) (float (cadr p)))) pts)))',
        '  )',
        '  (defun ag-solid (p1 p2 p3 p4 lay)',
        '    (entmake (list \'(0 . "SOLID") (cons 8 lay)',
        '                   (list 10 (float (car p1)) (float (cadr p1)) 0.0)',
        '                   (list 11 (float (car p2)) (float (cadr p2)) 0.0)',
        '                   (list 12 (float (car p4)) (float (cadr p4)) 0.0)',
        '                   (list 13 (float (car p3)) (float (cadr p3)) 0.0)))',
        '  )',
        '  (defun ag-solidc (p1 p2 p3 p4 col lay)',
        '    (entmake (list \'(0 . "SOLID") (cons 8 lay) (cons 62 col)',
        '                   (list 10 (float (car p1)) (float (cadr p1)) 0.0)',
        '                   (list 11 (float (car p2)) (float (cadr p2)) 0.0)',
        '                   (list 12 (float (car p4)) (float (cadr p4)) 0.0)',
        '                   (list 13 (float (car p3)) (float (cadr p3)) 0.0)))',
        '  )',
        '  (defun ag-circle (cx cy r lay)',
        '    (entmake (list \'(0 . "CIRCLE") (cons 8 lay) (list 10 (float cx) (float cy) 0.0) (cons 40 (float r))))',
        '  )',
        '  (defun ag-arc (cx cy r sa ea lay)',
        '    (entmake (list \'(0 . "ARC") (cons 8 lay) (list 10 (float cx) (float cy) 0.0)',
        '                   (cons 40 (float r)) (cons 50 (float sa)) (cons 51 (float ea))))',
        '  )',
        '  (defun ag-text (x y txt h rot st lay)',
        '    (entmake (list \'(0 . "TEXT") (cons 8 lay) (cons 7 st)',
        '                   (list 10 (float x) (float y) 0.0) (cons 40 (float h))',
        '                   (cons 50 (float rot)) (cons 1 txt)))',
        '  )',
        '  (defun ag-textc (x y txt h rot st col lay)',
        '    (entmake (list \'(0 . "TEXT") (cons 8 lay) (cons 62 col) (cons 7 st)',
        '                   (list 10 (float x) (float y) 0.0) (cons 40 (float h))',
        '                   (cons 50 (float rot)) (cons 1 txt)))',
        '  )',
    ])

    for e in msp:
        tp = e.dxftype()
        lay = e.dxf.layer
        if tp == "LWPOLYLINE":
            pts = [(round(float(p[0]), 2), round(float(p[1]), 2)) for p in e.get_points("xy")]
            pstr = " ".join(f"({x} {y})" for x, y in pts)
            cl = "T" if e.closed else "nil"
            lisp.append(f'  (ag-pline \'({pstr}) {cl} "{lay}")')
        elif tp == "LINE":
            p1 = (round(e.dxf.start.x, 2), round(e.dxf.start.y, 2))
            p2 = (round(e.dxf.end.x, 2), round(e.dxf.end.y, 2))
            lisp.append(f'  (ag-pline \'(({p1[0]} {p1[1]}) ({p2[0]} {p2[1]})) nil "{lay}")')
        elif tp == "SOLID":
            spts = [
                (round(e.dxf.vtx0.x, 2), round(e.dxf.vtx0.y, 2)),
                (round(e.dxf.vtx1.x, 2), round(e.dxf.vtx1.y, 2)),
                (round(e.dxf.vtx2.x, 2), round(e.dxf.vtx2.y, 2)),
                (round(e.dxf.vtx3.x, 2), round(e.dxf.vtx3.y, 2)),
            ]
            c = e.dxf.color
            if c not in (0, 256):
                lisp.append(f'  (ag-solidc \'({spts[0][0]} {spts[0][1]}) \'({spts[1][0]} {spts[1][1]}) \'({spts[2][0]} {spts[2][1]}) \'({spts[3][0]} {spts[3][1]}) {c} "{lay}")')
            else:
                lisp.append(f'  (ag-solid \'({spts[0][0]} {spts[0][1]}) \'({spts[1][0]} {spts[1][1]}) \'({spts[2][0]} {spts[2][1]}) \'({spts[3][0]} {spts[3][1]}) "{lay}")')
        elif tp == "CIRCLE":
            lisp.append(f'  (ag-circle {round(e.dxf.center.x, 2)} {round(e.dxf.center.y, 2)} {round(e.dxf.radius, 2)} "{lay}")')
        elif tp == "ARC":
            lisp.append(f'  (ag-arc {round(e.dxf.center.x, 2)} {round(e.dxf.center.y, 2)} {round(e.dxf.radius, 2)} {round(e.dxf.start_angle, 4)} {round(e.dxf.end_angle, 4)} "{lay}")')
        elif tp == "TEXT":
            ins = e.dxf.insert
            rad = round(math.radians(e.dxf.rotation), 5)
            st = e.dxf.style
            c = e.dxf.color
            if c not in (0, 256):
                lisp.append(f'  (ag-textc {round(ins.x, 2)} {round(ins.y, 2)} "{to_lisp_unicode(e.dxf.text)}" {round(e.dxf.height, 2)} {rad} "{st}" {c} "{lay}")')
            else:
                lisp.append(f'  (ag-text {round(ins.x, 2)} {round(ins.y, 2)} "{to_lisp_unicode(e.dxf.text)}" {round(e.dxf.height, 2)} {rad} "{st}" "{lay}")')

    lisp.extend([
        '  (command "_.REGEN")',
        '  (command "_.ZOOM" "_E")',
        '  (princ "\\nHoan tat ve SDNL An Giang 2030 chuan PE.EXE!")',
        '  "SDNL An Giang 2030 PE hoan tat"',
        ")",
    ])
    lsp_content = "\n".join(lisp) + "\n"
    for lp in (OUT_LSP, OUT_LSP_R2):
        with open(lp, "w", encoding="utf-8") as f:
            f.write(lsp_content)

    bal = 0; in_str = False; esc = False
    for ch in lsp_content:
        if esc: esc = False; continue
        if ch == "\\" and in_str: esc = True; continue
        if ch == '"': in_str = not in_str; continue
        if not in_str:
            if ch == "(": bal += 1
            elif ch == ")": bal -= 1
    assert bal == 0 and not in_str, f"LISP balance={bal}"

    print(f"Saved DXF: {saved_dxfs} (audit errors=0, entities={len(msp)})")
    print(f"Saved LISP: {OUT_LSP} & {OUT_LSP_R2} (paren balance=0, bytes={len(lsp_content)})")

    # --- Render PNG Previews ---
    W, H = 3600, 2600
    img = Image.new("RGB", (W, H), (14, 18, 26))
    draw = ImageDraw.Draw(img)
    xmax, ymax = 1170.0, 835.0
    def px(x): return x / xmax * W
    def py(y): return H - y / ymax * H

    col_map = {
        "TIEU_DE": (245, 245, 245),
        "TRAM_500": (235, 235, 235),
        "LINE_220": (255, 75, 75),
        "LINE_110": (80, 175, 255),
        "PHU_TAI": (80, 175, 255),
        "NGUON_PHAT": (80, 240, 120),
        "TEXT_TITLE": (245, 245, 245),
        "TEXT_SUBSTATION": (248, 248, 248),
        "TEXT_INFO": (210, 215, 220),
        "DAY_DAN": (0, 235, 235),
    }
    font_cache = {}
    def get_font(style_name, fsize):
        key = (style_name, fsize)
        if key not in font_cache:
            fpath = r"C:\Windows\Fonts\arial.ttf"
            if style_name == "VN_BOLD":
                fpath = r"C:\Windows\Fonts\arialbd.ttf"
            elif style_name == "VN_TIMES_BOLD":
                fpath = r"C:\Windows\Fonts\timesbd.ttf"
            try:
                font_cache[key] = ImageFont.truetype(fpath, fsize)
            except Exception:
                font_cache[key] = ImageFont.load_default()
        return font_cache[key]

    for e in msp:
        lay = e.dxf.layer
        col = col_map.get(lay, (220, 220, 220))
        if e.dxf.color == 7:
            col = (248, 248, 248)
        elif e.dxf.color == 1:
            col = (255, 85, 85)
        elif e.dxf.color == 5:
            col = (80, 175, 255)
        elif e.dxf.color == 3:
            col = (80, 240, 120)
        elif e.dxf.color == 6:
            col = (225, 85, 255)  # Purple / Magenta for transformer flow arrows!

        tp = e.dxftype()
        if tp == "LWPOLYLINE":
            pts = [(px(p[0]), py(p[1])) for p in e.get_points("xy")]
            if e.closed and len(pts) >= 2: pts.append(pts[0])
            w = 3 if lay in ("LINE_220", "TIEU_DE") else 2
            if len(pts) >= 2: draw.line(pts, fill=col, width=w)
        elif tp == "LINE":
            draw.line([(px(e.dxf.start.x), py(e.dxf.start.y)), (px(e.dxf.end.x), py(e.dxf.end.y))], fill=col, width=2)
        elif tp == "SOLID":
            spts = [(e.dxf.vtx0.x, e.dxf.vtx0.y), (e.dxf.vtx1.x, e.dxf.vtx1.y), (e.dxf.vtx2.x, e.dxf.vtx2.y), (e.dxf.vtx3.x, e.dxf.vtx3.y)]
            ppts = [(px(a), py(b)) for a, b in spts]
            draw.polygon(ppts, fill=col, outline=col)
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
            font = get_font(e.dxf.style, fsize)
            if abs(rot - 90.0) < 5.0:
                bbox = draw.textbbox((0, 0), txt, font=font)
                tw, th = max(1, bbox[2] - bbox[0] + 4), max(1, bbox[3] - bbox[1] + 4)
                timg = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
                ImageDraw.Draw(timg).text((0, 0), txt, fill=col + (255,), font=font)
                rimg = timg.rotate(90, expand=True)
                ix, iy = int(px(ins.x) - fsize), int(py(ins.y) - rimg.height)
                img.paste(rimg, (ix, iy), rimg)
            else:
                draw.text((px(ins.x), py(ins.y) - fsize), txt, fill=col, font=font)

    img.save(os.path.join(SCRATCH, "pe_v4_full.png"))
    crops = [
        ("pe_v4_zoom_pq_kb.png", (20, 420, 460, 815)),
        ("pe_v4_zoom_chauthanh_chomoi.png", (550, 560, 910, 765)),
        ("pe_v4_zoom_rg_ab.png", (380, 100, 980, 560)),
    ]
    for fname, (wx1, wy1, wx2, wy2) in crops:
        cbox = (int(px(wx1)), int(py(wy2)), int(px(wx2)), int(py(wy1)))
        img.crop(cbox).save(os.path.join(SCRATCH, fname))
    print("Saved v4 PNG previews!")


if __name__ == "__main__":
    main()

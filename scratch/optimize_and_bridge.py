import math
import re
from pathlib import Path
from PIL import ImageFont
import ezdxf

DXF_PATH = r"C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf"
LSP_OUT = Path(r"c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\apply_format_and_bridges.lsp")
TEXTBOX_PATH = Path(r"c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\acad_textboxes.txt")

FONT_REG = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 100)
FONT_BOLD = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 100)
FONT_TIMES = ImageFont.truetype(r"C:\Windows\Fonts\timesbd.ttf", 100)

BRIDGE_R = 2.0

ACAD_BOXES = {}
if TEXTBOX_PATH.exists():
    for ln in TEXTBOX_PATH.read_text(encoding="utf-8").splitlines():
        parts = ln.strip().split("|")
        if len(parts) == 3:
            ACAD_BOXES[parts[0]] = (float(parts[1]), float(parts[2]))


def text_size(text, h, style, handle=None):
    if handle and handle in ACAD_BOXES:
        return ACAD_BOXES[handle]
    s = (style or "").upper()
    if "TIMES" in s:
        font = FONT_TIMES
    elif "BOLD" in s or "VN_BOLD" in s:
        font = FONT_BOLD
    else:
        font = FONT_REG
    # AutoCAD Height = CapHeight (~0.716 * EM)
    w = font.getlength(text) * (h / 71.6)
    return max(w, 0.5), h * 1.05


def text_bbox(x, y, w, th, halign, valign, rot):
    """Return (xmin, ymin, xmax, ymax) in WCS for AutoCAD TEXT anchor (x, y)."""
    # Local unrotated extents relative to anchor
    if halign == 0 and valign == 0:
        lx1, lx2 = 0.0, w
        ly1, ly2 = 0.0, th
    else:
        if halign == 0:      # Left
            lx1, lx2 = 0.0, w
        elif halign == 1:    # Center
            lx1, lx2 = -w / 2.0, w / 2.0
        elif halign == 2:    # Right
            lx1, lx2 = -w, 0.0
        else:
            lx1, lx2 = -w / 2.0, w / 2.0

        if valign in (0, 1): # Baseline / Bottom
            ly1, ly2 = 0.0, th
        elif valign == 2:    # Middle
            ly1, ly2 = -th / 2.0, th / 2.0
        elif valign == 3:    # Top
            ly1, ly2 = -th, 0.0
        else:
            ly1, ly2 = -th / 2.0, th / 2.0

    r = rot % 360.0
    if abs(r - 90.0) < 10.0:
        # rotate +90 deg CCW: (lx, ly) -> (-ly, lx)
        xs = [-ly1, -ly2]
        ys = [lx1, lx2]
        return min(xs) + x, min(ys) + y, max(xs) + x, max(ys) + y
    elif abs(r - 270.0) < 10.0:
        xs = [ly1, ly2]
        ys = [-lx1, -lx2]
        return min(xs) + x, min(ys) + y, max(xs) + x, max(ys) + y
    else:
        return x + lx1, y + ly1, x + lx2, y + ly2


def box_area_overlap(a, b, pad=0.0):
    ix = min(a[2], b[2] + pad) - max(a[0], b[0] - pad)
    if ix <= 0:
        return 0.0
    iy = min(a[3], b[3] + pad) - max(a[1], b[1] - pad)
    if iy <= 0:
        return 0.0
    return ix * iy


def seg_box_cross_len(seg, box):
    """Exact/fast clipping length of axis-aligned (or near-ortho) segment inside box."""
    x1, y1, x2, y2 = seg
    bx1, by1, bx2, by2 = box
    # Quick AABB reject
    if max(x1, x2) <= bx1 or min(x1, x2) >= bx2 or max(y1, y2) <= by1 or min(y1, y2) >= by2:
        return 0.0
    if abs(y1 - y2) < 0.8:  # horizontal
        yc = 0.5 * (y1 + y2)
        if by1 <= yc <= by2:
            return max(0.0, min(max(x1, x2), bx2) - max(min(x1, x2), bx1))
    elif abs(x1 - x2) < 0.8:  # vertical
        xc = 0.5 * (x1 + x2)
        if bx1 <= xc <= bx2:
            return max(0.0, min(max(y1, y2), by2) - max(min(y1, y2), by1))
    return 0.0


def anchor_point(e):
    ha = e.dxf.halign
    va = e.dxf.valign
    if (ha != 0 or va != 0) and hasattr(e.dxf, "align_point"):
        ap = e.dxf.align_point
        return float(ap.x), float(ap.y)
    ins = e.dxf.insert
    return float(ins.x), float(ins.y)


def lisp_str(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def to_lisp_u(s):
    out = []
    for ch in s:
        if ord(ch) > 127:
            out.append(f"\\U+{ord(ch):04X}")
        else:
            out.append(ch)
    return lisp_str("".join(out))


def main():
    doc = ezdxf.readfile(DXF_PATH)
    msp = doc.modelspace()

    # 1. Collect Left-side linework & static geometry
    busbars = []       # (x1, y1, x2, y2, cw, handle, layer)
    wire_polylines = []  # LWPOLYLINE with cw < 0.4 on LINE_110/220/TRAM_500
    wire_lines = []    # LINE on LINE_110/220/TRAM_500
    arrow_tails = []   # (x1, y1, x2, y2) on PHU_TAI/NGUON_PHAT/MUI_TEN
    solid_boxes = []   # (x1, y1, x2, y2, cx, cy, lyr)
    circle_boxes = []  # (x1, y1, x2, y2, cx, cy)
    existing_arcs = [] # (cx, cy, r)

    for e in msp:
        tp = e.dxftype()
        lyr = e.dxf.layer
        if tp == "ARC":
            if e.dxf.center.x <= 1650:
                existing_arcs.append((float(e.dxf.center.x), float(e.dxf.center.y), float(e.dxf.radius)))
        elif tp == "CIRCLE":
            cx, cy, r = float(e.dxf.center.x), float(e.dxf.center.y), float(e.dxf.radius)
            if cx <= 1650:
                circle_boxes.append((cx - r, cy - r, cx + r, cy + r, cx, cy))
        elif tp == "SOLID":
            pts = [tuple(e.dxf.vtx0)[:2], tuple(e.dxf.vtx1)[:2], tuple(e.dxf.vtx2)[:2], tuple(e.dxf.vtx3)[:2]]
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            if max(xs) <= 1650:
                solid_boxes.append((min(xs), min(ys), max(xs), max(ys), sum(xs) / 4.0, sum(ys) / 4.0, lyr))
        elif tp == "LINE":
            s, t = e.dxf.start, e.dxf.end
            if max(s.x, t.x) <= 1650:
                seg = (float(s.x), float(s.y), float(t.x), float(t.y))
                if lyr in ("LINE_110", "LINE_220", "TRAM_500"):
                    wire_lines.append((e.dxf.handle, lyr, seg, e.dxf.color))
                elif lyr in ("PHU_TAI", "NGUON_PHAT", "MUI_TEN"):
                    arrow_tails.append((seg, lyr))
        elif tp == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in e.get_points()]
            if not pts or max(p[0] for p in pts) > 1650:
                continue
            cw = float(getattr(e.dxf, "const_width", 0.0) or 0.0)
            if lyr in ("LINE_110", "LINE_220", "TRAM_500"):
                if cw >= 0.4:
                    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                    busbars.append((min(xs), min(ys), max(xs), max(ys), cw, e.dxf.handle, lyr))
                else:
                    wire_polylines.append((e.dxf.handle, lyr, pts, cw, e.dxf.color))

    # 2. Compute Wire-Crossing Jumper Arcs (horizontal polylines broken at vertical wire crossings)
    v_segs = []
    for h, lyr, seg, col in wire_lines:
        x1, y1, x2, y2 = seg
        if abs(x1 - x2) < 1e-4 and abs(y1 - y2) > 0.5:
            v_segs.append((0.5 * (x1 + x2), min(y1, y2), max(y1, y2)))
    for h, lyr, pts, cw, col in wire_polylines:
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]; x2, y2 = pts[i + 1]
            if abs(x1 - x2) < 1e-4 and abs(y1 - y2) > 0.5:
                v_segs.append((0.5 * (x1 + x2), min(y1, y2), max(y1, y2)))

    # Collect existing arc centers to skip duplicates
    def has_arc(cx, cy):
        return any(math.hypot(cx - ax, cy - ay) < 0.8 for ax, ay, _ in existing_arcs)

    polyline_splits = []   # (old_handle, layer, cw, color, list_of_new_polylines, list_of_new_arcs)
    new_wires_for_collision = list(wire_lines)  # rebuild wire segments post-bridge

    for h, lyr, pts, cw, col in wire_polylines:
        # Build piece-wise sub-polylines breaking any horizontal segment at strict interior v_segs crossings
        current_pts = [pts[0]]
        pieces = []
        arcs = []
        did_split = False

        for i in range(len(pts) - 1):
            x1, y1 = pts[i]; x2, y2 = pts[i + 1]
            if abs(y1 - y2) < 1e-4 and abs(x1 - x2) > 0.5:
                hy = 0.5 * (y1 + y2)
                xmin, xmax = min(x1, x2), max(x1, x2)
                cross_xs = []
                for vx, vy1, vy2 in v_segs:
                    if xmin + 0.05 < vx < xmax - 0.05 and vy1 + 0.05 < hy < vy2 - 0.05:
                        if not has_arc(vx, hy):
                            # Check clearance from segment ends & neighbor crosses
                            cross_xs.append(vx)
                cross_xs = sorted(set(round(v, 4) for v in cross_xs))
                if cross_xs:
                    did_split = True
                    going_right = x2 > x1
                    ordered_xs = cross_xs if going_right else list(reversed(cross_xs))
                    for cx in ordered_xs:
                        left_gap = cx - BRIDGE_R
                        right_gap = cx + BRIDGE_R
                        p_enter = (left_gap, hy) if going_right else (right_gap, hy)
                        p_exit = (right_gap, hy) if going_right else (left_gap, hy)
                        current_pts.append(p_enter)
                        pieces.append(current_pts)
                        current_pts = [p_exit]
                        arcs.append((cx, hy, BRIDGE_R, lyr, col))
                    current_pts.append((x2, y2))
                else:
                    current_pts.append((x2, y2))
            else:
                current_pts.append((x2, y2))

        if did_split:
            pieces.append(current_pts)
            # Clean any degenerate consecutive duplicate points
            clean_pieces = []
            for p_list in pieces:
                cp = [p_list[0]]
                for pt in p_list[1:]:
                    if math.hypot(pt[0] - cp[-1][0], pt[1] - cp[-1][1]) > 1e-4:
                        cp.append(pt)
                if len(cp) >= 2:
                    clean_pieces.append(cp)
            polyline_splits.append((h, lyr, cw, col, clean_pieces, arcs))
            for cp in clean_pieces:
                for i in range(len(cp) - 1):
                    new_wires_for_collision.append((h, lyr, (cp[i][0], cp[i][1], cp[i + 1][0], cp[i + 1][1]), col))
        else:
            for i in range(len(pts) - 1):
                new_wires_for_collision.append((h, lyr, (pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]), col))

    print(f"Bridge splits: {len(polyline_splits)} polylines -> {sum(len(s[5]) for s in polyline_splits)} new jumper arcs")

    wire_segs = [s[2] for s in new_wires_for_collision] + [s[0] for s in arrow_tails]

    # 3. Collect all Left TEXT entities & target new heights
    texts = {}
    fixed_boxes = []
    # Busbar & frame static boxes
    busbar_boxes = [(x1, y1 - max(cw * 0.5, 0.5), x2, y2 + max(cw * 0.5, 0.5)) for x1, y1, x2, y2, cw, _, _ in busbars]
    # Vertical/single busbars fix
    for idx, (x1, y1, x2, y2, cw, hh, ll) in enumerate(busbars):
        if abs(x1 - x2) < abs(y1 - y2):  # vertical busbar
            busbar_boxes[idx] = (x1 - cw * 0.5, y1, x2 + cw * 0.5, y2)

    HUB_SUBS = {"3DE", "3E2", "3E4", "3EB", "3ED", "3EF", "3F1", "3F3", "3F5", "3F7"}
    XFMR_220_110 = {"4CD", "4CE", "4CF", "4D0", "4D2", "4D3"}

    for e in msp.query("TEXT"):
        x, y = anchor_point(e)
        if x > 1650:
            continue
        t = e.dxf.text.strip()
        if not t:
            continue
        h = e.dxf.handle
        lyr = e.dxf.layer
        style = e.dxf.style
        old_ht = float(e.dxf.height)
        ha, va = int(e.dxf.halign), int(e.dxf.valign)
        rot = float(e.dxf.rotation) % 360.0
        if abs(rot - 270.0) < 5.0:
            rot = 90.0
        elif abs(rot - 360.0) < 5.0:
            rot = 0.0

        cat = None
        new_ht = old_ht
        if t[0] in "~@&#":
            cat = t[0]
            new_ht = 4.0
        elif lyr == "TEXT_SUBSTATION":
            if h in HUB_SUBS:
                cat = "HUB"
                new_ht = 8.5
            else:
                cat = "SUB110"
                new_ht = 5.5
        elif lyr == "DAY_DAN":
            cat = "DAY_DAN"
            new_ht = old_ht
        else:
            w, th = text_size(t, old_ht, style, h)
            fixed_boxes.append(text_bbox(x, y, w, th, ha, va, rot))
            continue

        texts[h] = {
            "h": h, "lyr": lyr, "style": style, "t": t, "cat": cat,
            "old_ht": old_ht, "new_ht": new_ht,
            "x0": x, "y0": y, "ha0": ha, "va0": va, "rot0": rot,
            "x": x, "y": y, "ha": ha, "va": va, "rot": rot,
        }

    # Build lookup of PHU_TAI / NGUON_PHAT arrows for ~ / & coupling
    pg_arrows = []  # (cx, cy, tip_x, tip_y, base_x, base_y, ux, uy)
    for sb in solid_boxes:
        if sb[6] in ("PHU_TAI", "NGUON_PHAT"):
            x1, y1, x2, y2, cx, cy, _ = sb
            # Find matching tail segment
            best_t = None
            best_d = 1e9
            for (tx1, ty1, tx2, ty2), tlyr in arrow_tails:
                if tlyr == sb[6]:
                    d = min(math.hypot(tx1 - cx, ty1 - cy), math.hypot(tx2 - cx, ty2 - cy))
                    if d < best_d and d < 4.0:
                        best_d = d
                        best_t = (tx1, ty1, tx2, ty2)
            if best_t:
                tx1, ty1, tx2, ty2 = best_t
                if math.hypot(tx1 - cx, ty1 - cy) < math.hypot(tx2 - cx, ty2 - cy):
                    base = (tx2, ty2); tip = (cx, cy)
                else:
                    base = (tx1, ty1); tip = (cx, cy)
                dx, dy = cx - base[0], cy - base[1]
                L = math.hypot(dx, dy) or 1.0
                # For NGUON_PHAT arrow points INTO bus (towards tip), so outward direction away from bus is base - tip!
                # Wait: PHU_TAI arrow points OUT away from bus (base is at bus, tip is outside);
                # NGUON_PHAT tip touches bus, base is outside!
                if sb[6] == "PHU_TAI":
                    ux, uy = dx / L, dy / L
                    outer = (cx, cy)
                else:
                    ux, uy = -dx / L, -dy / L
                    outer = base
                pg_arrows.append((outer[0], outer[1], ux, uy, sb[6]))

    # Pair each ~ / & with nearest SUB110 within 28 mm (and nearest pg_arrow)
    sub110_list = [v for v in texts.values() if v["cat"] == "SUB110"]
    pg_list = [v for v in texts.values() if v["cat"] in ("~", "&")]
    paired_subs = set()
    clusters = []

    for pg in pg_list:
        # find closest unused SUB110 within distance 28 along same general side
        best_s = None
        best_d = 26.0
        for sb in sub110_list:
            if sb["h"] in paired_subs:
                continue
            d = math.hypot(sb["x0"] - pg["x0"], sb["y0"] - pg["y0"])
            if d < best_d:
                best_d = d
                best_s = sb
        # find closest pg_arrow
        best_a = None
        best_da = 22.0
        for ar in pg_arrows:
            d = math.hypot(ar[0] - pg["x0"], ar[1] - pg["y0"])
            if d < best_da:
                best_da = d
                best_a = ar
        if best_s:
            paired_subs.add(best_s["h"])
        clusters.append((pg, best_s, best_a))

    unpaired_subs = [sb for sb in sub110_list if sb["h"] not in paired_subs]

    # Pre-match each @ to nearest busbar
    at_list = [v for v in texts.values() if v["cat"] == "@"]
    bus_for_at = {}
    for at in at_list:
        ax, ay = at["x0"], at["y0"]
        best_b = None
        best_d = 18.0
        for bb in busbars:
            bx1, by1, bx2, by2, cw, hh, ll = bb
            # distance to segment
            cx = max(bx1, min(ax, bx2))
            cy = max(by1, min(ay, by2))
            d = math.hypot(ax - cx, ay - cy)
            if d < best_d:
                best_d = d
                best_b = bb
        bus_for_at[at["h"]] = best_b

    # Pre-match each # to host wire segment
    hash_list = [v for v in texts.values() if v["cat"] == "#"]
    wire_for_hash = {}
    for hs in hash_list:
        hx, hy = hs["x0"], hs["y0"]
        best_seg = None
        best_d = 28.0
        for seg in wire_segs:
            sx1, sy1, sx2, sy2 = seg
            if math.hypot(sx2 - sx1, sy2 - sy1) < 10.0:
                continue
            # Prefer matching orientation
            is_h = abs(sy1 - sy2) < 0.8
            is_v = abs(sx1 - sx2) < 0.8
            if abs(hs["rot0"]) < 10 and not is_h:
                continue
            if abs(hs["rot0"] - 90.0) < 10 and not is_v:
                continue
            if is_h:
                cx = max(min(sx1, sx2), min(hx, max(sx1, sx2)))
                d = math.hypot(hx - cx, hy - sy1)
            else:
                cy = max(min(sy1, sy2), min(hy, max(sy1, sy2)))
                d = math.hypot(hx - sx1, hy - cy)
            if d < best_d:
                best_d = d
                best_seg = seg
        wire_for_hash[hs["h"]] = best_seg

    def nearby_static(rx1, ry1, rx2, ry2):
        # Pre-filter static obstacles inside search envelope [rx1,rx2]x[ry1,ry2]
        n_fb = [b for b in fixed_boxes if b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        n_bb = [b for b in busbar_boxes if b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        n_cb = [b[:4] for b in circle_boxes if b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        n_sb = [b[:4] for b in solid_boxes if b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        n_ws = [ws for ws in wire_segs if max(ws[0], ws[2]) >= rx1 and min(ws[0], ws[2]) <= rx2 and max(ws[1], ws[3]) >= ry1 and min(ws[1], ws[3]) <= ry2]
        return n_fb, n_bb, n_cb, n_sb, n_ws

    def score_box(box, x0, y0, cx_box, cy_box, placed_boxes, stat=None, ignore_bus=False, pref=0.0):
        bx1, by1, bx2, by2 = box
        s = pref
        if bx1 < 82 or bx2 > 1610 or by1 < 120 or by2 > 1178:
            s += 5000.0
        for pb in placed_boxes:
            if bx2 >= pb[0] - 1.0 and bx1 <= pb[2] + 1.0 and by2 >= pb[1] - 1.0 and by1 <= pb[3] + 1.0:
                ov = box_area_overlap(box, pb, pad=1.0)
                if ov > 0:
                    s += 350.0 * ov + 30.0
        n_fb, n_bb, n_cb, n_sb, n_ws = stat if stat else (fixed_boxes, busbar_boxes, [c[:4] for c in circle_boxes], [sb[:4] for sb in solid_boxes], wire_segs)
        for fb in n_fb:
            ov = box_area_overlap(box, fb, pad=0.8)
            if ov > 0:
                s += 300.0 * ov + 25.0
        if not ignore_bus:
            for bb in n_bb:
                ov = box_area_overlap(box, bb, pad=0.6)
                if ov > 0:
                    s += 220.0 * ov + 25.0
        for cb in n_cb:
            ov = box_area_overlap(box, cb, pad=0.8)
            if ov > 0:
                s += 200.0 * ov + 25.0
        for sb in n_sb:
            ov = box_area_overlap(box, sb, pad=0.8)
            if ov > 0:
                s += 200.0 * ov + 25.0
        for ws in n_ws:
            cl = seg_box_cross_len(ws, box)
            if cl > 0.2:
                s += 22.0 * cl + 5.0
        s += 0.15 * math.hypot(cx_box - x0, cy_box - y0)
        return s

    placed = {}  # handle -> bbox

    def active_placed(exclude_handles, env=None):
        if env is None:
            return [b for h, b in placed.items() if h not in exclude_handles]
        rx1, ry1, rx2, ry2 = env
        return [b for h, b in placed.items() if h not in exclude_handles and b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]

    # --- TIER 1: Hub Titles (h = 8.5) ---
    for hs_h in HUB_SUBS:
        if hs_h not in texts:
            continue
        item = texts[hs_h]
        w, th = text_size(item["t"], item["new_ht"], item["style"], hs_h)
        best = None
        others = active_placed({hs_h})
        for dx in (0, -8, 8, -18, 18, -32, 32, -45, 45):
            for dy in (0, 6, -6, 12, -12, 20, -20, 28, -28):
                cx, cy = item["x0"] + dx, item["y0"] + dy
                bx = text_bbox(cx, cy, w, th, 1, 2, 0.0)
                sc = score_box(bx, item["x0"], item["y0"], cx, cy, others, pref=0.05 * math.hypot(dx, dy))
                if best is None or sc < best[0]:
                    best = (sc, cx, cy, 1, 2, 0.0, bx)
        _, nx, ny, nha, nva, nrot, nbx = best
        item.update({"x": nx, "y": ny, "ha": nha, "va": nva, "rot": nrot})
        placed[hs_h] = nbx

    # --- TIER 2: Coupled (~ / & + SUB110) Clusters ---
    def solve_cluster(pg, sb, ar, pass_num=0):
        pg_w, pg_th = text_size(pg["t"], pg["new_ht"], pg["style"], pg["h"])
        excl = {pg["h"]} | ({sb["h"]} if sb else set())
        env = (pg["x0"] - 120, pg["y0"] - 120, pg["x0"] + 120, pg["y0"] + 120)
        others = active_placed(excl, env)
        stat = nearby_static(*env)

        ux, uy = (ar[2], ar[3]) if ar else (0.0, -1.0)
        ox, oy = (ar[0], ar[1]) if ar else (pg["x0"], pg["y0"] + 3.0)

        best = None
        lat_shifts = (0.0, -8.0, 8.0, -16.0, 16.0, -26.0, 26.0, -38.0, 38.0)
        d_pgs = (4.2, 6.8, 10.0, 14.5, 20.0, 26.0)
        px, py = -uy, ux

        for dpg in d_pgs:
            for lat in lat_shifts:
                pgx = ox + ux * dpg + px * lat
                pgy = oy + uy * dpg + py * lat
                pg_box = text_bbox(pgx, pgy, pg_w, pg_th, 1, 2, 0.0)
                pg_sc = score_box(pg_box, pg["x0"], pg["y0"], pgx, pgy, others, stat=stat, pref=abs(lat) * 0.25 + max(0, dpg - 5.0) * 0.4)
                if best and pg_sc >= best[0]:
                    continue
                if sb is None:
                    if best is None or pg_sc < best[0]:
                        best = (pg_sc, pgx, pgy, pg_box, None)
                else:
                    sb_w, sb_th = text_size(sb["t"], sb["new_ht"], sb["style"], sb["h"])
                    sub_cands = [
                        (pgx + ux * 6.5, pgy + uy * 6.5, 0.0),
                        (pgx + ux * 9.5, pgy + uy * 9.5, 1.0),
                        (pgx + ux * 13.0, pgy + uy * 13.0, 2.5),
                        (pgx + ux * 6.5 + px * 10.0, pgy + uy * 6.5 + py * 10.0, 3.0),
                        (pgx + ux * 6.5 - px * 10.0, pgy + uy * 6.5 - py * 10.0, 3.0),
                        (sb["x0"], sb["y0"], 4.0),
                        (sb["x0"], sb["y0"] + 7.5, 5.0),
                        (sb["x0"], sb["y0"] - 7.5, 5.0),
                        (sb["x0"] + 18.0, sb["y0"], 7.0),
                        (sb["x0"] - 18.0, sb["y0"], 7.0),
                        (sb["x0"] + 32.0, sb["y0"] - 7.5, 10.0),
                        (sb["x0"] - 32.0, sb["y0"] - 7.5, 10.0),
                    ]
                    others_plus_pg = others + [pg_box]
                    for sbx, sby, spref in sub_cands:
                        sb_box = text_bbox(sbx, sby, sb_w, sb_th, 1, 2, 0.0)
                        sb_sc = score_box(sb_box, sb["x0"], sb["y0"], sbx, sby, others_plus_pg, stat=stat, pref=spref)
                        tot = pg_sc + sb_sc
                        if best is None or tot < best[0]:
                            best = (tot, pgx, pgy, pg_box, (sbx, sby, sb_box))

        _, pgx, pgy, pg_box, sb_res = best
        pg.update({"x": pgx, "y": pgy, "ha": 1, "va": 2, "rot": 0.0})
        placed[pg["h"]] = pg_box
        if sb and sb_res:
            sb.update({"x": sb_res[0], "y": sb_res[1], "ha": 1, "va": 2, "rot": 0.0})
            placed[sb["h"]] = sb_res[2]

    for pg, sb, ar in clusters:
        solve_cluster(pg, sb, ar)

    # Unpaired SUB110 stubs ("ĐI ...", "ĐỒNG HÀNH ĐẾN", etc.)
    def solve_single(item, cands):
        env = (item["x0"] - 140, item["y0"] - 140, item["x0"] + 140, item["y0"] + 140)
        others = active_placed({item["h"]}, env)
        stat = nearby_static(*env)
        w, th = text_size(item["t"], item["new_ht"], item["style"], item["h"])
        best = None
        for cx, cy, ha, va, rot, pref in cands:
            bx = text_bbox(cx, cy, w, th, ha, va, rot)
            ign = item["h"] in XFMR_220_110
            sc = score_box(bx, item["x0"], item["y0"], cx, cy, others, stat=stat, ignore_bus=ign, pref=pref)
            if best is None or sc < best[0]:
                best = (sc, cx, cy, ha, va, rot, bx)
        _, nx, ny, nha, nva, nrot, nbx = best
        item.update({"x": nx, "y": ny, "ha": nha, "va": nva, "rot": nrot})
        placed[item["h"]] = nbx

    for sb in unpaired_subs:
        cands = []
        for dx in (0, -6, 6, -14, 14, -24, 24, -36, 36):
            for dy in (0, 5, -5, 10, -10, 16, -16):
                cands.append((sb["x0"] + dx, sb["y0"] + dy, 1, 2, 0.0, 0.1 * math.hypot(dx, dy)))
        solve_single(sb, cands)

    # --- TIER 3: @ Bus Labels (h = 4.0) ---
    def at_cands(at):
        bb = bus_for_at.get(at["h"])
        cands = []
        if bb:
            bx1, by1, bx2, by2, cw, _, _ = bb
            bxc = 0.5 * (bx1 + bx2)
            byc = 0.5 * (by1 + by2)
            # Preferred right-middle edge (SKILL.md!)
            cands.append((bx2 + 1.2, byc, 0, 2, 0.0, 0.0))
            cands.append((bx2 + 1.2, byc + 3.5, 0, 2, 0.0, 4.0))
            cands.append((bx2 + 1.2, byc - 3.5, 0, 2, 0.0, 4.0))
            cands.append((bx2 + 4.0, byc, 0, 2, 0.0, 5.0))
            # Left-middle edge
            cands.append((bx1 - 1.2, byc, 2, 2, 0.0, 5.0))
            cands.append((bx1 - 1.2, byc + 3.5, 2, 2, 0.0, 8.0))
            cands.append((bx1 - 1.2, byc - 3.5, 2, 2, 0.0, 8.0))
            # Above / below busbar centered
            for dy in (4.0, -4.0, 7.5, -7.5, 11.5, -11.5):
                for dx in (0, -10, 10, -20, 20):
                    cands.append((bxc + dx, byc + dy, 1, 2, 0.0, 7.0 + 0.15 * (abs(dx) + abs(dy))))
            # Wider right/left shifts in case neighbors crowd edge
            for dx in (8, 16, 25):
                for dy in (0, 5.5, -5.5):
                    cands.append((bx2 + dx, byc + dy, 0, 2, 0.0, 10.0 + 0.2 * (dx + abs(dy))))
                    cands.append((bx1 - dx, byc + dy, 2, 2, 0.0, 10.0 + 0.2 * (dx + abs(dy))))
        else:
            for dx in (0, 6, -6, 14, -14, 24, -24):
                for dy in (0, 4.5, -4.5, 9, -9, 14, -14):
                    cands.append((at["x0"] + dx, at["y0"] + dy, at["ha0"], at["va0"], 0.0, 0.2 * math.hypot(dx, dy)))
        return cands

    for at in at_list:
        solve_single(at, at_cands(at))

    # --- TIER 4: # Branch & XFMR Labels (h = 4.0) ---
    def hash_cands(hs):
        h = hs["h"]
        cands = []
        if h in XFMR_220_110:
            # Keep 90 deg rotation per user rule, search around XFMR gap
            y_mid = 796.8 if abs(hs["y0"] - 783.5) < 30 else (203.1 if abs(hs["y0"] - 189.8) < 30 else 577.5)
            for dx in (0, 6, -6, 14, -14, 22, -22, 32, -32):
                for dy in (0, 5, -5, 10, -10):
                    cands.append((hs["x0"] + dx, y_mid + dy, 1, 2, 90.0, 0.2 * math.hypot(dx, dy)))
            return cands

        seg = wire_for_hash.get(h)
        rot = hs["rot0"]
        if seg:
            sx1, sy1, sx2, sy2 = seg
            if abs(sy1 - sy2) < 0.8:  # horizontal wire
                xmin, xmax = min(sx1, sx2), max(sx1, sx2)
                hy = 0.5 * (sy1 + sy2)
                step = max(8.0, (xmax - xmin) / 8.0)
                along_xs = [hs["x0"]]
                k = 1
                while hs["x0"] - k * step >= xmin + 5 or hs["x0"] + k * step <= xmax - 5:
                    if hs["x0"] + k * step <= xmax - 5:
                        along_xs.append(hs["x0"] + k * step)
                    if hs["x0"] - k * step >= xmin + 5:
                        along_xs.append(hs["x0"] - k * step)
                    k += 1
                    if k > 10:
                        break
                for ax in along_xs[:12]:
                    for perp in (3.2, -3.2, 5.5, -5.5, 8.5, -8.5):
                        cands.append((ax, hy + perp, 1, 2, 0.0, abs(perp) * 0.4 + 0.05 * abs(ax - hs["x0"])))
            else:  # vertical wire
                ymin, ymax = min(sy1, sy2), max(sy1, sy2)
                vx = 0.5 * (sx1 + sx2)
                step = max(8.0, (ymax - ymin) / 8.0)
                along_ys = [hs["y0"]]
                k = 1
                while hs["y0"] - k * step >= ymin + 5 or hs["y0"] + k * step <= ymax - 5:
                    if hs["y0"] + k * step <= ymax - 5:
                        along_ys.append(hs["y0"] + k * step)
                    if hs["y0"] - k * step >= ymin + 5:
                        along_ys.append(hs["y0"] - k * step)
                    k += 1
                    if k > 10:
                        break
                for ay in along_ys[:12]:
                    for perp in (-3.2, 3.2, -5.5, 5.5, -8.5, 8.5):
                        cands.append((vx + perp, ay, 1, 2, 90.0, abs(perp) * 0.4 + 0.05 * abs(ay - hs["y0"])))
        # Fallback local search around orig pos (same rot)
        for dx in (0, -8, 8, -18, 18, -30, 30):
            for dy in (0, -5, 5, -10, 10, -18, 18):
                cands.append((hs["x0"] + dx, hs["y0"] + dy, 1, 2, rot, 12.0 + 0.25 * math.hypot(dx, dy)))
        return cands

    for hs in hash_list:
        solve_single(hs, hash_cands(hs))

    # --- TIER 5: DAY_DAN yellow labels (h = 1.85) ---
    dd_list = [v for v in texts.values() if v["cat"] == "DAY_DAN"]
    def dd_cands(dd):
        rot = dd["rot0"]
        cands = []
        for dx in (0, -6, 6, -14, 14, -24, 24, -36, 36):
            for dy in (0, -3.5, 3.5, -7, 7, -11, 11):
                cands.append((dd["x0"] + dx, dd["y0"] + dy, 1, 2, rot, 0.2 * math.hypot(dx, dy)))
        # Also allow flipping 0<->90 only as last resort
        alt_rot = 90.0 if abs(rot) < 10 else 0.0
        for dx in (0, -8, 8):
            for dy in (0, -6, 6):
                cands.append((dd["x0"] + dx, dd["y0"] + dy, 1, 2, alt_rot, 15.0 + 0.2 * math.hypot(dx, dy)))
        return cands

    for dd in dd_list:
        solve_single(dd, dd_cands(dd))

    # --- REFINEMENT PASSES (2 passes) ---
    for p_idx in range(2):
        for pg, sb, ar in clusters:
            solve_cluster(pg, sb, ar, pass_num=p_idx + 1)
        for sb in unpaired_subs:
            solve_single(sb, [(sb["x0"] + dx, sb["y0"] + dy, 1, 2, 0.0, 0.1 * math.hypot(dx, dy))
                              for dx in (0, -6, 6, -14, 14, -24, 24, -36, 36)
                              for dy in (0, 5, -5, 10, -10, 16, -16)])
        for at in at_list:
            solve_single(at, at_cands(at))
        for hs in hash_list:
            solve_single(hs, hash_cands(hs))
        for dd in dd_list:
            solve_single(dd, dd_cands(dd))

    # 4. Report overlap audit!
    all_items = list(texts.values())
    text_overlaps = 0
    for i in range(len(all_items)):
        b1 = placed[all_items[i]["h"]]
        for j in range(i + 1, len(all_items)):
            b2 = placed[all_items[j]["h"]]
            if box_area_overlap(b1, b2, pad=0.1) > 0.2:
                text_overlaps += 1
    bus_overlaps = 0
    for it in all_items:
        if it["h"] in XFMR_220_110:
            continue
        b = placed[it["h"]]
        if any(box_area_overlap(b, bb, pad=0.1) > 0.2 for bb in busbar_boxes):
            bus_overlaps += 1
    print(f"Post-optimization collisions: text-vs-text={text_overlaps}, text-vs-busbar={bus_overlaps}")

    # 5. Emit AutoLISP script!
    lines = []
    lines.append("(defun _upd-text-geom (h ht ha va rot x y / ent ed rad)")
    lines.append("  (setq ent (handent h))")
    lines.append("  (if ent")
    lines.append("    (progn")
    lines.append("      (setq ed (entget ent))")
    lines.append("      (setq rad (* rot (/ pi 180.0)))")
    lines.append("      (setq ed (subst (cons 40 ht) (assoc 40 ed) ed))")
    lines.append("      (setq ed (subst (cons 72 ha) (assoc 72 ed) ed))")
    lines.append("      (setq ed (subst (cons 73 va) (assoc 73 ed) ed))")
    lines.append("      (setq ed (subst (cons 50 rad) (assoc 50 ed) ed))")
    lines.append("      (setq ed (subst (list 10 x y 0.0) (assoc 10 ed) ed))")
    lines.append("      (if (assoc 11 ed)")
    lines.append("        (setq ed (subst (list 11 x y 0.0) (assoc 11 ed) ed))")
    lines.append("        (setq ed (append ed (list (list 11 x y 0.0))))")
    lines.append("      )")
    lines.append("      (entmod ed)")
    lines.append("      (entupd ent)")
    lines.append("    )")
    lines.append("  )")
    lines.append(")")
    lines.append("")
    lines.append("(defun _mk-poly (lyr col cw pts / dxf)")
    lines.append('  (setq dxf (list \'(0 . "LWPOLYLINE") \'(100 . "AcDbEntity") (cons 8 lyr) \'(100 . "AcDbPolyline") (cons 90 (length pts)) \'(70 . 0) (cons 43 cw)))')
    lines.append("  (if (and col (/= col 256)) (setq dxf (append dxf (list (cons 62 col)))))")
    lines.append("  (foreach p pts (setq dxf (append dxf (list (cons 10 p)))))")
    lines.append("  (entmake dxf)")
    lines.append(")")
    lines.append("")
    lines.append("(defun _mk-arc (lyr col cx cy r a1 a2 / dxf)")
    lines.append('  (setq dxf (list \'(0 . "ARC") \'(100 . "AcDbEntity") (cons 8 lyr) \'(100 . "AcDbCircle") (list 10 cx cy 0.0) (cons 40 r) \'(100 . "AcDbArc") (cons 50 a1) (cons 51 a2)))')
    lines.append("  (if (and col (/= col 256)) (setq dxf (append dxf (list (cons 62 col)))))")
    lines.append("  (entmake dxf)")
    lines.append(")")
    lines.append("")
    lines.append("(defun c:FORMAT_LEFT_AND_BRIDGES ( / old_os )")
    lines.append('  (setq old_os (getvar "OSMODE"))')
    lines.append('  (setvar "OSMODE" 0)')
    lines.append("")
    lines.append("  ;; 1. Wire-crossing jumper arcs (cầu nhảy bán nguyệt r=2.0)")
    for old_h, lyr, cw, col, pieces, arcs in polyline_splits:
        lines.append(f'  (if (handent "{old_h}") (entdel (handent "{old_h}")))')
        for cp in pieces:
            pts_lsp = " ".join(f"(list {p[0]:.4f} {p[1]:.4f})" for p in cp)
            lines.append(f'  (_mk-poly "{lyr}" {col} {cw:.4f} (list {pts_lsp}))')
        for cx, cy, r, alyr, acol in arcs:
            lines.append(f'  (_mk-arc "{alyr}" {acol} {cx:.4f} {cy:.4f} {r:.4f} 0.0 pi)')

    lines.append("")
    lines.append("  ;; 2. Resize & reposition Left-side TEXTs cleanly")
    for item in all_items:
        lines.append(
            f'  (_upd-text-geom "{item["h"]}" {item["new_ht"]:.2f} {item["ha"]} {item["va"]} '
            f'{item["rot"]:.1f} {item["x"]:.3f} {item["y"]:.3f})'
        )
    lines.append("")
    lines.append('  (setvar "OSMODE" old_os)')
    lines.append('  (princ "\\nFORMAT_LEFT_AND_BRIDGES DONE\\n")')
    lines.append("  (princ)")
    lines.append(")")
    lines.append("(c:FORMAT_LEFT_AND_BRIDGES)")

    LSP_OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {LSP_OUT} ({len(all_items)} text updates, {len(polyline_splits)} wire splits)")


if __name__ == "__main__":
    main()

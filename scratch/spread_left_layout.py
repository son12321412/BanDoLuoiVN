import math
import subprocess
from pathlib import Path
from PIL import ImageFont
import ezdxf

DXF_PATH = r"C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf"
LSP_OUT = Path(r"c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\apply_spread_and_layout.lsp")
TEXTBOX_PATH = Path(r"c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\acad_textboxes.txt")

BRIDGE_R = 2.0

ACAD_BOXES = {}
if TEXTBOX_PATH.exists():
    for ln in TEXTBOX_PATH.read_text(encoding="utf-8").splitlines():
        parts = ln.strip().split("|")
        if len(parts) == 3:
            ACAD_BOXES[parts[0]] = (float(parts[1]), float(parts[2]))

FONT_REG = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 100)
FONT_BOLD = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 100)
FONT_TIMES = ImageFont.truetype(r"C:\Windows\Fonts\timesbd.ttf", 100)


def pw_map(v, knots):
    """Strictly monotonic piecewise-linear mapping from [(src, dst), ...]."""
    if v <= knots[0][0]:
        return knots[0][1] + (v - knots[0][0])
    for i in range(len(knots) - 1):
        s0, d0 = knots[i]
        s1, d1 = knots[i + 1]
        if v <= s1:
            t = (v - s0) / (s1 - s0) if s1 != s0 else 0.0
            return d0 + t * (d1 - d0)
    return knots[-1][1] + (v - knots[-1][0])


# Carefully tuned monotonic knots inside outer frame (80, 118) -> (1612, 1180)
# Keeping Title Box (100.7, 1020.0) -> (780.7, 1160.3) and outer border fixed!
X_KNOTS = [
    (80.0, 80.0),
    (100.7, 90.0),    # left edge 220kV vertical drop (-10.7mm)
    (251.7, 252.0),   # DoLuong 220V
    (286.8, 294.0),   # DoLuong 110V (widen MBA gap 35->42)
    (415.0, 445.0),   # HungDong east (+30mm space)
    (720.0, 795.0),   # NamCam east (+45mm space across dense 110kV bays!)
    (1010.0, 1105.0), # QuynhLuu east (+20mm space)
    (1260.0, 1360.0), # QuyHop / NghiSon (+5mm)
    (1555.0, 1592.0), # QuyChau / NhanHac / DongVan (+37mm into empty right margin!)
    (1612.0, 1612.0),
]

Y_KNOTS = [
    (118.0, 118.0),
    (146.7, 132.0),   # bottom feeder trunk (-14.7mm)
    (185.6, 168.0),   # TuongDuong 220kV
    (220.6, 218.0),   # TuongDuong 110kV (MBA gap 35 -> 50mm!)
    (305.0, 328.0),   # QuePhong / SongQuang / TTHoaBinh (+23mm vertical spread!)
    (420.0, 458.0),   # YenThanh / TanKy row
    (560.0, 590.0),   # QuyHop 110kV
    (595.0, 640.0),   # QuyHop 220kV (MBA gap 35 -> 50mm!)
    (779.3, 815.0),   # HungDong / NamCam / QuynhLuu / NghiSon 110kV
    (814.35, 865.0),  # HungDong / NamCam / QuynhLuu / NghiSon 220kV (MBA gap 35 -> 50mm!)
    (903.0, 945.0),   # Top 220kV loop (75mm clean gap below Title Box y=1020!)
    (1020.0, 1038.0), # QLuu52 & right 500kV
    (1142.0, 1165.0), # Top 500kV feeders
    (1180.0, 1180.0),
]


def fx(x):
    return pw_map(x, X_KNOTS)


def fy(y):
    return pw_map(y, Y_KNOTS)


def is_title_or_frame(e):
    lyr = e.dxf.layer
    if lyr == "TIEU_DE":
        return True
    return False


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
    w = font.getlength(text) * (h / 71.6)
    return max(w, 0.5), h * 1.05


def text_bbox(x, y, w, th, halign, valign, rot):
    if halign == 0 and valign == 0:
        lx1, lx2 = 0.0, w
        ly1, ly2 = 0.0, th
    else:
        if halign == 0:
            lx1, lx2 = 0.0, w
        elif halign == 1:
            lx1, lx2 = -w / 2.0, w / 2.0
        elif halign == 2:
            lx1, lx2 = -w, 0.0
        else:
            lx1, lx2 = -w / 2.0, w / 2.0
        if valign in (0, 1):
            ly1, ly2 = 0.0, th
        elif valign == 2:
            ly1, ly2 = -th / 2.0, th / 2.0
        elif valign == 3:
            ly1, ly2 = -th, 0.0
        else:
            ly1, ly2 = -th / 2.0, th / 2.0
    r = rot % 360.0
    if abs(r - 90.0) < 10.0:
        xs = [-ly1, -ly2]; ys = [lx1, lx2]
        return min(xs) + x, min(ys) + y, max(xs) + x, max(ys) + y
    elif abs(r - 270.0) < 10.0:
        xs = [ly1, ly2]; ys = [-lx1, -lx2]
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
    x1, y1, x2, y2 = seg
    bx1, by1, bx2, by2 = box
    if max(x1, x2) <= bx1 or min(x1, x2) >= bx2 or max(y1, y2) <= by1 or min(y1, y2) >= by2:
        return 0.0
    if abs(y1 - y2) < 0.8:
        yc = 0.5 * (y1 + y2)
        if by1 <= yc <= by2:
            return max(0.0, min(max(x1, x2), bx2) - max(min(x1, x2), bx1))
    elif abs(x1 - x2) < 0.8:
        xc = 0.5 * (x1 + x2)
        if bx1 <= xc <= bx2:
            return max(0.0, min(max(y1, y2), by2) - max(min(y1, y2), by1))
    return 0.0


def anchor_point(e):
    ha, va = e.dxf.halign, e.dxf.valign
    if (ha != 0 or va != 0) and hasattr(e.dxf, "align_point"):
        ap = e.dxf.align_point
        return float(ap.x), float(ap.y)
    ins = e.dxf.insert
    return float(ins.x), float(ins.y)


def main():
    doc = ezdxf.readfile(DXF_PATH)
    msp = doc.modelspace()

    # Track entity transforms before bridge rebuilding
    poly_updates = []   # (handle, lyr, col, cw, new_pts)
    line_updates = []   # (handle, (nx1,ny1), (nx2,ny2))
    circle_updates = [] # (handle, ncx, ncy, old_r)
    solid_updates = []  # (handle, new_4_pts)
    arc_updates = []    # (handle, ncx, ncy, old_r)

    # First collect all transformed geometries cleanly
    raw_h_polylines_to_merge = []  # transformed polylines grouped by (lyr, cw, col, new_pts)
    transformed_arcs = []          # (handle, cx, cy, r, lyr, col)
    transformed_lines = []         # (handle, lyr, (x1,y1,x2,y2), col)
    busbar_boxes = []
    circle_boxes = []
    solid_boxes = []
    arrow_tails = []

    for e in msp:
        tp = e.dxftype()
        lyr = e.dxf.layer
        h = e.dxf.handle

        if tp == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in e.get_points()]
            if not pts or max(p[0] for p in pts) > 1650:
                continue
            if is_title_or_frame(e):
                continue
            cw = float(getattr(e.dxf, "const_width", 0.0) or 0.0)
            col = int(e.dxf.color)
            npts = [(fx(px), fy(py)) for px, py in pts]
            poly_updates.append((h, lyr, col, cw, npts))
            if lyr in ("LINE_110", "LINE_220", "TRAM_500"):
                if cw >= 0.4:
                    xs = [p[0] for p in npts]; ys = [p[1] for p in npts]
                    if abs(xs[0] - xs[-1]) < abs(ys[0] - ys[-1]):
                        busbar_boxes.append((min(xs) - cw * 0.5, min(ys), max(xs) + cw * 0.5, max(ys)))
                    else:
                        busbar_boxes.append((min(xs), min(ys) - max(cw * 0.5, 0.5), max(xs), max(ys) + max(cw * 0.5, 0.5)))
                    busbar_boxes[-1] = (*busbar_boxes[-1], min(xs), min(ys), max(xs), max(ys), cw)
                else:
                    raw_h_polylines_to_merge.append((h, lyr, col, cw, npts))

        elif tp == "LINE":
            s, t = e.dxf.start, e.dxf.end
            if max(s.x, t.x) > 1650 or is_title_or_frame(e):
                continue
            ns = (fx(s.x), fy(s.y))
            nt = (fx(t.x), fy(t.y))
            line_updates.append((h, ns, nt, (float(s.x), float(s.y)), (float(t.x), float(t.y)), lyr))
            if lyr in ("LINE_110", "LINE_220", "TRAM_500"):
                transformed_lines.append((h, lyr, (*ns, *nt), int(e.dxf.color)))
            elif lyr in ("PHU_TAI", "NGUON_PHAT", "MUI_TEN"):
                arrow_tails.append(((*ns, *nt), lyr, h))

        elif tp == "CIRCLE":
            cx, cy, r = float(e.dxf.center.x), float(e.dxf.center.y), float(e.dxf.radius)
            if cx > 1650 or is_title_or_frame(e):
                continue
            ncx, ncy = fx(cx), fy(cy)
            # Keep twin XFMR circles separated cleanly when vertical/horizontal gap expands:
            circle_updates.append((h, ncx, ncy, r))
            circle_boxes.append((ncx - r, ncy - r, ncx + r, ncy + r, ncx, ncy))

        elif tp == "SOLID":
            pts = [tuple(e.dxf.vtx0)[:2], tuple(e.dxf.vtx1)[:2], tuple(e.dxf.vtx2)[:2], tuple(e.dxf.vtx3)[:2]]
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            if max(xs) > 1650 or is_title_or_frame(e):
                continue
            cx0, cy0 = sum(xs) / 4.0, sum(ys) / 4.0
            ncx, ncy = fx(cx0), fy(cy0)
            dx, dy = ncx - cx0, ncy - cy0
            npts = [(px + dx, py + dy) for px, py in pts]  # Rigid translation preserves exact arrowhead!
            solid_updates.append((h, npts, cx0, cy0, dx, dy, lyr))
            nxs = [p[0] for p in npts]; nys = [p[1] for p in npts]
            solid_boxes.append((min(nxs), min(nys), max(nxs), max(nys), ncx, ncy, lyr))

        elif tp == "ARC":
            cx, cy, r = float(e.dxf.center.x), float(e.dxf.center.y), float(e.dxf.radius)
            if cx > 1650 or is_title_or_frame(e):
                continue
            ncx, ncy = fx(cx), fy(cy)
            arc_updates.append((h, ncx, ncy, BRIDGE_R))
            transformed_arcs.append((h, ncx, ncy, BRIDGE_R, lyr, int(e.dxf.color)))

    # Rigidly lock arrow tails (LINEs on PHU_TAI / NGUON_PHAT / MUI_TEN) to their SOLID arrowheads & busbars!
    fixed_line_updates = []
    arrow_tails = []
    for h, ns, nt, os_pt, ot_pt, lyr in line_updates:
        if lyr in ("PHU_TAI", "NGUON_PHAT", "MUI_TEN"):
            # find closest SOLID on same layer within 5mm of raw endpoint
            best_sb = None; best_d = 6.0; end_near = None
            for sh, spts, scx0, scy0, sdx, sdy, slyr in solid_updates:
                if slyr == lyr:
                    d_s = math.hypot(os_pt[0] - scx0, os_pt[1] - scy0)
                    d_t = math.hypot(ot_pt[0] - scx0, ot_pt[1] - scy0)
                    dm = min(d_s, d_t)
                    if dm < best_d:
                        best_d = dm; best_sb = (sdx, sdy); end_near = 's' if d_s <= d_t else 't'
            if best_sb:
                sdx, sdy = best_sb
                if lyr == "MUI_TEN":
                    # Translate entire arrow stem identically with arrowhead!
                    ns = (os_pt[0] + sdx, os_pt[1] + sdy)
                    nt = (ot_pt[0] + sdx, ot_pt[1] + sdy)
                else:
                    # Keep bus-anchored end at (fx, fy), shift arrowhead end by (sdx, sdy)
                    if end_near == 's':
                        ns = (os_pt[0] + sdx, os_pt[1] + sdy)
                    else:
                        nt = (ot_pt[0] + sdx, ot_pt[1] + sdy)
            arrow_tails.append(((*ns, *nt), lyr, h))
        fixed_line_updates.append((h, ns, nt))
    line_updates = [(h, ns, nt) for h, ns, nt in fixed_line_updates]
    solid_updates = [(h, npts) for h, npts, *_ in solid_updates]
    # Group XFMR circles into close pairs (< 10mm apart) and pin both relative to pair midpoint!
    orig_circs = {h: (ncx, ncy, r) for h, ncx, ncy, r in circle_updates}
    raw_circs = {e.dxf.handle: (float(e.dxf.center.x), float(e.dxf.center.y)) for e in msp.query("CIRCLE") if e.dxf.center.x <= 1650}
    used_c = set()
    fixed_circle_updates = []
    circle_boxes = []
    for h, ncx, ncy, r in circle_updates:
        if h in used_c:
            continue
        ox, oy = raw_circs[h]
        partner = None
        for h2, ncx2, ncy2, r2 in circle_updates:
            if h2 == h or h2 in used_c:
                continue
            ox2, oy2 = raw_circs[h2]
            if math.hypot(ox2 - ox, oy2 - oy) < 8.0:
                partner = (h2, ox2, oy2, r2)
                break
        if partner:
            h2, ox2, oy2, r2 = partner
            used_c.add(h); used_c.add(h2)
            mx, my = fx(0.5 * (ox + ox2)), fy(0.5 * (oy + oy2))
            dx, dy = 0.5 * (ox2 - ox), 0.5 * (oy2 - oy)
            c1 = (mx - dx, my - dy)
            c2 = (mx + dx, my + dy)
            fixed_circle_updates.append((h, c1[0], c1[1], r))
            fixed_circle_updates.append((h2, c2[0], c2[1], r2))
            circle_boxes.append((c1[0] - r, c1[1] - r, c1[0] + r, c1[1] + r, c1[0], c1[1]))
            circle_boxes.append((c2[0] - r2, c2[1] - r2, c2[0] + r2, c2[1] + r2, c2[0], c2[1]))
        else:
            used_c.add(h)
            fixed_circle_updates.append((h, ncx, ncy, r))
            circle_boxes.append((ncx - r, ncy - r, ncx + r, ncy + r, ncx, ncy))
    circle_updates = fixed_circle_updates

    # Snap broken bridge-gap endpoints cleanly to exact (ncx +- BRIDGE_R, ncy) so ARCs stay r=2.0 exact!
    # An arc at original (ox, oy) moved to (ncx, ncy); any polyline endpoint near (ox +- BRIDGE_R, oy) snaps to (ncx +- BRIDGE_R, ncy)
    arc_orig_new = []
    for e in msp.query("ARC"):
        if e.dxf.center.x <= 1650:
            arc_orig_new.append((float(e.dxf.center.x), float(e.dxf.center.y), fx(e.dxf.center.x), fy(e.dxf.center.y)))

    # Re-snap poly_updates endpoints matching old arc gap ends
    raw_poly_map = {e.dxf.handle: [(float(p[0]), float(p[1])) for p in e.get_points()] for e in msp.query("LWPOLYLINE") if e.get_points() and e.get_points()[0][0] <= 1650}
    snapped_poly_updates = []
    wire_segs = [s[2] for s in transformed_lines] + [s[0] for s in arrow_tails]

    for h, lyr, col, cw, npts in poly_updates:
        opts = raw_poly_map.get(h, npts)
        fixed_pts = list(npts)
        for idx, (ox, oy) in enumerate(opts):
            for aox, aoy, ancx, ancy in arc_orig_new:
                if abs(oy - aoy) < 0.05:
                    if abs(ox - (aox - BRIDGE_R)) < 0.05:
                        fixed_pts[idx] = (ancx - BRIDGE_R, ancy)
                    elif abs(ox - (aox + BRIDGE_R)) < 0.05:
                        fixed_pts[idx] = (ancx + BRIDGE_R, ancy)
        snapped_poly_updates.append((h, lyr, col, cw, fixed_pts))
        if lyr in ("LINE_110", "LINE_220", "TRAM_500") and cw < 0.4:
            for i in range(len(fixed_pts) - 1):
                wire_segs.append((fixed_pts[i][0], fixed_pts[i][1], fixed_pts[i + 1][0], fixed_pts[i + 1][1]))
    poly_updates = snapped_poly_updates

    # Check if Stage 2 bottom-right move is needed cleanly:
    # Let's pull the clean right-bottom standalone 110kV branches below y=495 (Quỳ Hợp 110kV east):
    # Specifically shift TruongBanh (37306), QuePhong (37307), QuyHop110 (37171), TD.NamPong (37197), TD.NhanHac (37303)
    # Wait: first check how clean purely Stage 1 (fx, fy) already is! Let's optimize texts on transformed (fx, fy) and print collision stats!

    # Collect transformed busbar boxes properly
    busbars_clean = []  # (x1, y1, x2, y2, cw, handle, lyr)
    busbar_boxes_only = []
    for b in busbar_boxes:
        bx1, by1, bx2, by2 = b[:4]
        busbar_boxes_only.append((bx1, by1, bx2, by2))
        busbars_clean.append((b[4], b[5], b[6], b[7], b[8]))

    # Collect Left TEXTs & transform initial anchors to (fx(x0), fy(y0))
    HUB_SUBS = {"3DE", "3E2", "3E4", "3EB", "3ED", "3EF", "3F1", "3F3", "3F5", "3F7"}
    XFMR_220_110 = {"4CD", "4CE", "4CF", "4D0", "4D2", "4D3"}

    texts = {}
    fixed_boxes = []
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

        if is_title_or_frame(e):
            w, th = text_size(t, old_ht, style, h)
            fixed_boxes.append(text_bbox(x, y, w, th, ha, va, rot))
            continue

        cat = None
        if t[0] in "~@&#":
            cat = t[0]
        elif lyr == "TEXT_SUBSTATION":
            cat = "HUB" if h in HUB_SUBS else "SUB110"
        elif lyr == "DAY_DAN":
            cat = "DAY_DAN"
        else:
            w, th = text_size(t, old_ht, style, h)
            fixed_boxes.append(text_bbox(fx(x), fy(y), w, th, ha, va, rot))
            continue

        nx0, ny0 = fx(x), fy(y)
        texts[h] = {
            "h": h, "lyr": lyr, "style": style, "t": t, "cat": cat,
            "new_ht": old_ht,
            "x0": nx0, "y0": ny0, "ha0": ha, "va0": va, "rot0": rot,
            "x": nx0, "y": ny0, "ha": ha, "va": va, "rot": rot,
        }

    # Build pg_arrows from solid_boxes + arrow_tails
    pg_arrows = []
    for sb in solid_boxes:
        if sb[6] in ("PHU_TAI", "NGUON_PHAT"):
            cx, cy = sb[4], sb[5]
            best_t = None; best_d = 1e9
            for (tx1, ty1, tx2, ty2), tlyr, _ in arrow_tails:
                if tlyr == sb[6]:
                    d = min(math.hypot(tx1 - cx, ty1 - cy), math.hypot(tx2 - cx, ty2 - cy))
                    if d < best_d and d < 6.0:
                        best_d = d; best_t = (tx1, ty1, tx2, ty2)
            if best_t:
                tx1, ty1, tx2, ty2 = best_t
                base = (tx2, ty2) if math.hypot(tx1 - cx, ty1 - cy) < math.hypot(tx2 - cx, ty2 - cy) else (tx1, ty1)
                dx, dy = cx - base[0], cy - base[1]
                L = math.hypot(dx, dy) or 1.0
                if sb[6] == "PHU_TAI":
                    ux, uy, outer = dx / L, dy / L, (cx, cy)
                else:
                    ux, uy, outer = -dx / L, -dy / L, base
                pg_arrows.append((outer[0], outer[1], ux, uy, sb[6]))

    sub110_list = [v for v in texts.values() if v["cat"] == "SUB110"]
    pg_list = [v for v in texts.values() if v["cat"] in ("~", "&")]
    paired_subs = set()
    clusters = []
    for pg in pg_list:
        best_s = None; best_d = 35.0
        for sb in sub110_list:
            if sb["h"] in paired_subs: continue
            d = math.hypot(sb["x0"] - pg["x0"], sb["y0"] - pg["y0"])
            if d < best_d: best_d = d; best_s = sb
        best_a = None; best_da = 28.0
        for ar in pg_arrows:
            d = math.hypot(ar[0] - pg["x0"], ar[1] - pg["y0"])
            if d < best_da: best_da = d; best_a = ar
        if best_s: paired_subs.add(best_s["h"])
        clusters.append((pg, best_s, best_a))
    unpaired_subs = [sb for sb in sub110_list if sb["h"] not in paired_subs]

    at_list = [v for v in texts.values() if v["cat"] == "@"]
    bus_for_at = {}
    for at in at_list:
        ax, ay = at["x0"], at["y0"]
        best_b = None; best_d = 28.0
        for bb in busbars_clean:
            bx1, by1, bx2, by2, cw = bb
            d = math.hypot(ax - max(bx1, min(ax, bx2)), ay - max(by1, min(ay, by2)))
            if d < best_d: best_d = d; best_b = bb
        bus_for_at[at["h"]] = best_b

    hash_list = [v for v in texts.values() if v["cat"] == "#"]
    wire_for_hash = {}
    for hs in hash_list:
        hx, hy = hs["x0"], hs["y0"]
        best_seg = None; best_d = 28.0
        for seg in wire_segs:
            sx1, sy1, sx2, sy2 = seg
            if math.hypot(sx2 - sx1, sy2 - sy1) < 10.0: continue
            is_h = abs(sy1 - sy2) < 0.8; is_v = abs(sx1 - sx2) < 0.8
            if abs(hs["rot0"]) < 10 and not is_h: continue
            if abs(hs["rot0"] - 90.0) < 10 and not is_v: continue
            d = math.hypot(hx - max(min(sx1, sx2), min(hx, max(sx1, sx2))), hy - sy1) if is_h else math.hypot(hx - sx1, hy - max(min(sy1, sy2), min(hy, max(sy1, sy2))))
            if d < best_d: best_d = d; best_seg = seg
        wire_for_hash[hs["h"]] = best_seg

    def nearby_static(rx1, ry1, rx2, ry2):
        n_fb = [b for b in fixed_boxes if b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        n_bb = [b for b in busbar_boxes_only if b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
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
                if ov > 0: s += 350.0 * ov + 30.0
        n_fb, n_bb, n_cb, n_sb, n_ws = stat
        for fb in n_fb:
            ov = box_area_overlap(box, fb, pad=0.8)
            if ov > 0: s += 300.0 * ov + 25.0
        if not ignore_bus:
            for bb in n_bb:
                ov = box_area_overlap(box, bb, pad=0.6)
                if ov > 0: s += 220.0 * ov + 25.0
        for cb in n_cb:
            ov = box_area_overlap(box, cb, pad=0.8)
            if ov > 0: s += 200.0 * ov + 25.0
        for sb in n_sb:
            ov = box_area_overlap(box, sb, pad=0.8)
            if ov > 0: s += 200.0 * ov + 25.0
        for ws in n_ws:
            cl = seg_box_cross_len(ws, box)
            if cl > 0.2: s += 22.0 * cl + 5.0
        s += 0.15 * math.hypot(cx_box - x0, cy_box - y0)
        return s

    placed = {}
    def active_placed(excl, env):
        rx1, ry1, rx2, ry2 = env
        return [b for h, b in placed.items() if h not in excl and b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]

    def solve_single(item, cands):
        env = (item["x0"] - 140, item["y0"] - 140, item["x0"] + 140, item["y0"] + 140)
        others = active_placed({item["h"]}, env)
        stat = nearby_static(*env)
        w, th = text_size(item["t"], item["new_ht"], item["style"], item["h"])
        best = None
        for cx, cy, ha, va, rot, pref in cands:
            bx = text_bbox(cx, cy, w, th, ha, va, rot)
            ign = False  # After widening 220/110 gap 35->50mm, even XFMR labels fit inside WITHOUT touching busbars!
            sc = score_box(bx, item["x0"], item["y0"], cx, cy, others, stat=stat, ignore_bus=ign, pref=pref)
            if best is None or sc < best[0]:
                best = (sc, cx, cy, ha, va, rot, bx)
        _, nx, ny, nha, nva, nrot, nbx = best
        item.update({"x": nx, "y": ny, "ha": nha, "va": nva, "rot": nrot})
        placed[item["h"]] = nbx

    for hs_h in HUB_SUBS:
        if hs_h not in texts: continue
        it = texts[hs_h]
        solve_single(it, [(it["x0"]+dx, it["y0"]+dy, 1, 2, 0.0, 0.05*math.hypot(dx,dy))
                          for dx in (0,-8,8,-18,18,-32,32) for dy in (0,6,-6,12,-12,20,-20)])

    def solve_cluster(pg, sb, ar):
        pg_w, pg_th = text_size(pg["t"], pg["new_ht"], pg["style"], pg["h"])
        excl = {pg["h"]} | ({sb["h"]} if sb else set())
        env = (pg["x0"] - 130, pg["y0"] - 130, pg["x0"] + 130, pg["y0"] + 130)
        others = active_placed(excl, env)
        stat = nearby_static(*env)
        ux, uy = (ar[2], ar[3]) if ar else (0.0, -1.0)
        ox, oy = (ar[0], ar[1]) if ar else (pg["x0"], pg["y0"] + 3.0)
        px, py = -uy, ux
        best = None
        for dpg in (4.5, 7.0, 10.5, 15.0, 21.0):
            for lat in (0.0, -8.0, 8.0, -16.0, 16.0, -26.0, 26.0, -36.0, 36.0):
                pgx = ox + ux * dpg + px * lat
                pgy = oy + uy * dpg + py * lat
                pg_box = text_bbox(pgx, pgy, pg_w, pg_th, 1, 2, 0.0)
                pg_sc = score_box(pg_box, pg["x0"], pg["y0"], pgx, pgy, others, stat=stat, pref=abs(lat)*0.25 + max(0, dpg-5.0)*0.4)
                if best and pg_sc >= best[0]: continue
                if sb is None:
                    best = (pg_sc, pgx, pgy, pg_box, None)
                else:
                    sb_w, sb_th = text_size(sb["t"], sb["new_ht"], sb["style"], sb["h"])
                    sub_cands = [
                        (pgx + ux*6.5, pgy + uy*6.5, 0.0),
                        (pgx + ux*9.5, pgy + uy*9.5, 1.0),
                        (pgx + ux*13.0, pgy + uy*13.0, 2.5),
                        (pgx + ux*6.5 + px*10.0, pgy + uy*6.5 + py*10.0, 3.0),
                        (pgx + ux*6.5 - px*10.0, pgy + uy*6.5 - py*10.0, 3.0),
                        (sb["x0"], sb["y0"], 4.0),
                        (sb["x0"]+16, sb["y0"], 6.0),
                        (sb["x0"]-16, sb["y0"], 6.0),
                    ]
                    op = others + [pg_box]
                    for sbx, sby, spref in sub_cands:
                        sb_box = text_bbox(sbx, sby, sb_w, sb_th, 1, 2, 0.0)
                        tot = pg_sc + score_box(sb_box, sb["x0"], sb["y0"], sbx, sby, op, stat=stat, pref=spref)
                        if best is None or tot < best[0]:
                            best = (tot, pgx, pgy, pg_box, (sbx, sby, sb_box))
        _, pgx, pgy, pg_box, sb_res = best
        pg.update({"x": pgx, "y": pgy, "ha": 1, "va": 2, "rot": 0.0})
        placed[pg["h"]] = pg_box
        if sb and sb_res:
            sb.update({"x": sb_res[0], "y": sb_res[1], "ha": 1, "va": 2, "rot": 0.0})
            placed[sb["h"]] = sb_res[2]

    for pg, sb, ar in clusters: solve_cluster(pg, sb, ar)
    for sb in unpaired_subs:
        solve_single(sb, [(sb["x0"]+dx, sb["y0"]+dy, 1, 2, 0.0, 0.1*math.hypot(dx,dy))
                          for dx in (0,-8,8,-16,16,-28,28) for dy in (0,5,-5,10,-10,16,-16)])

    def at_cands(at):
        bb = bus_for_at.get(at["h"])
        cands = []
        if bb:
            bx1, by1, bx2, by2, cw = bb
            bxc, byc = 0.5*(bx1+bx2), 0.5*(by1+by2)
            cands += [(bx2+1.2, byc, 0, 2, 0.0, 0.0), (bx2+1.2, byc+3.8, 0, 2, 0.0, 4.0), (bx2+1.2, byc-3.8, 0, 2, 0.0, 4.0),
                      (bx1-1.2, byc, 2, 2, 0.0, 5.0), (bx1-1.2, byc+3.8, 2, 2, 0.0, 8.0), (bx1-1.2, byc-3.8, 2, 2, 0.0, 8.0)]
            for dy in (4.5, -4.5, 8.5, -8.5):
                for dx in (0, -10, 10, -20, 20):
                    cands.append((bxc+dx, byc+dy, 1, 2, 0.0, 7.0 + 0.15*(abs(dx)+abs(dy))))
        else:
            for dx in (0, 8, -8, 18, -18):
                for dy in (0, 5, -5, 10, -10):
                    cands.append((at["x0"]+dx, at["y0"]+dy, at["ha0"], at["va0"], 0.0, 0.2*math.hypot(dx,dy)))
        return cands
    for at in at_list: solve_single(at, at_cands(at))

    def hash_cands(hs):
        h = hs["h"]
        if h in XFMR_220_110:
            # Midpoint of widened 220/110 gap!
            y_mid = fy(796.8) if abs(hs["y0"] - fy(796.8)) < 35 else (fy(203.1) if abs(hs["y0"] - fy(203.1)) < 35 else fy(577.5))
            return [(hs["x0"]+dx, y_mid+dy, 1, 2, 90.0, 0.2*math.hypot(dx,dy)) for dx in (0,5,-5,12,-12,22,-22,32,-32) for dy in (0,4,-4)]
        seg = wire_for_hash.get(h)
        rot = hs["rot0"]
        cands = []
        if seg:
            sx1, sy1, sx2, sy2 = seg
            if abs(sy1 - sy2) < 0.8:
                xmin, xmax = min(sx1, sx2), max(sx1, sx2); hy = 0.5*(sy1+sy2)
                step = max(8.0, (xmax-xmin)/8.0)
                xs = [hs["x0"]] + [hs["x0"]+s*k*step for k in range(1,9) for s in (1,-1) if xmin+5 <= hs["x0"]+s*k*step <= xmax-5]
                for ax in xs[:12]:
                    for p in (3.2, -3.2, 5.5, -5.5, 8.5, -8.5):
                        cands.append((ax, hy+p, 1, 2, 0.0, abs(p)*0.4 + 0.05*abs(ax-hs["x0"])))
            else:
                ymin, ymax = min(sy1, sy2), max(sy1, sy2); vx = 0.5*(sx1+sx2)
                step = max(8.0, (ymax-ymin)/8.0)
                ys = [hs["y0"]] + [hs["y0"]+s*k*step for k in range(1,9) for s in (1,-1) if ymin+5 <= hs["y0"]+s*k*step <= ymax-5]
                for ay in ys[:12]:
                    for p in (-3.2, 3.2, -5.5, 5.5, -8.5, 8.5):
                        cands.append((vx+p, ay, 1, 2, 90.0, abs(p)*0.4 + 0.05*abs(ay-hs["y0"])))
        for dx in (0,-8,8,-18,18,-30,30):
            for dy in (0,-5,5,-10,10,-18,18):
                cands.append((hs["x0"]+dx, hs["y0"]+dy, 1, 2, rot, 12.0+0.25*math.hypot(dx,dy)))
        return cands
    for hs in hash_list: solve_single(hs, hash_cands(hs))

    dd_list = [v for v in texts.values() if v["cat"] == "DAY_DAN"]
    for dd in dd_list:
        solve_single(dd, [(dd["x0"]+dx, dd["y0"]+dy, 1, 2, dd["rot0"], 0.2*math.hypot(dx,dy)) for dx in (0,-8,8,-18,18,-30,30) for dy in (0,-4,4,-8,8,-12,12)])

    # Refinement pass
    for _ in range(2):
        for pg, sb, ar in clusters: solve_cluster(pg, sb, ar)
        for at in at_list: solve_single(at, at_cands(at))
        for hs in hash_list: solve_single(hs, hash_cands(hs))
        for dd in dd_list:
            solve_single(dd, [(dd["x0"]+dx, dd["y0"]+dy, 1, 2, dd["rot0"], 0.2*math.hypot(dx,dy)) for dx in (0,-8,8,-18,18,-30,30) for dy in (0,-4,4,-8,8,-12,12)])

    all_items = list(texts.values())
    t_ov = sum(1 for i in range(len(all_items)) for j in range(i+1, len(all_items)) if box_area_overlap(placed[all_items[i]["h"]], placed[all_items[j]["h"]], pad=0.1) > 0.2)
    b_ov = sum(1 for it in all_items if any(box_area_overlap(placed[it["h"]], bb, pad=0.1) > 0.2 for bb in busbar_boxes_only))
    print(f"Post-spread metrics: text-vs-text={t_ov}, text-vs-busbar={b_ov}")

    # Write LISP script updating ALL polylines, lines, circles, solids, arcs, and texts!
    lines = [
        '(defun _set-pt-ent (h p10 p11 / ent ed)',
        '  (setq ent (handent h))',
        '  (if ent (progn (setq ed (entget ent))',
        '    (setq ed (subst (cons 10 p10) (assoc 10 ed) ed))',
        '    (if p11 (setq ed (subst (cons 11 p11) (assoc 11 ed) ed)))',
        '    (entmod ed) (entupd ent))))',
        '',
        '(defun _upd-text (h ha va rot x y / ent ed rad)',
        '  (setq ent (handent h))',
        '  (if ent (progn (setq ed (entget ent)) (setq rad (* rot (/ pi 180.0)))',
        '    (setq ed (subst (cons 72 ha) (assoc 72 ed) ed))',
        '    (setq ed (subst (cons 73 va) (assoc 73 ed) ed))',
        '    (setq ed (subst (cons 50 rad) (assoc 50 ed) ed))',
        '    (setq ed (subst (list 10 x y 0.0) (assoc 10 ed) ed))',
        '    (if (assoc 11 ed) (setq ed (subst (list 11 x y 0.0) (assoc 11 ed) ed))',
        '      (setq ed (append ed (list (list 11 x y 0.0)))))',
        '    (entmod ed) (entupd ent))))',
        '',
        '(defun _upd-solid (h p0 p1 p2 p3 / ent ed)',
        '  (setq ent (handent h))',
        '  (if ent (progn (setq ed (entget ent))',
        '    (setq ed (subst (list 10 (car p0) (cadr p0) 0.0) (assoc 10 ed) ed))',
        '    (setq ed (subst (list 11 (car p1) (cadr p1) 0.0) (assoc 11 ed) ed))',
        '    (setq ed (subst (list 12 (car p2) (cadr p2) 0.0) (assoc 12 ed) ed))',
        '    (setq ed (subst (list 13 (car p3) (cadr p3) 0.0) (assoc 13 ed) ed))',
        '    (entmod ed) (entupd ent))))',
        '',
        '(defun _repl-poly (h lyr col cw pts / dxf)',
        '  (if (handent h) (entdel (handent h)))',
        '  (setq dxf (list \'(0 . "LWPOLYLINE") \'(100 . "AcDbEntity") (cons 8 lyr) \'(100 . "AcDbPolyline") (cons 90 (length pts)) \'(70 . 0) (cons 43 cw)))',
        '  (if (and col (/= col 256)) (setq dxf (append dxf (list (cons 62 col)))))',
        '  (foreach p pts (setq dxf (append dxf (list (cons 10 p)))))',
        '  (entmake dxf))',
        '',
        '(defun c:SPREAD_LEFT ( / old_os)',
        '  (setq old_os (getvar "OSMODE")) (setvar "OSMODE" 0)',
    ]
    for h, ns, nt in line_updates:
        lines.append(f'  (_set-pt-ent "{h}" (list {ns[0]:.4f} {ns[1]:.4f} 0.0) (list {nt[0]:.4f} {nt[1]:.4f} 0.0))')
    for h, ncx, ncy, r in circle_updates:
        lines.append(f'  (_set-pt-ent "{h}" (list {ncx:.4f} {ncy:.4f} 0.0) nil)')
    for h, ncx, ncy, r in arc_updates:
        lines.append(f'  (_set-pt-ent "{h}" (list {ncx:.4f} {ncy:.4f} 0.0) nil)')
    for h, pts4 in solid_updates:
        ps = " ".join(f"(list {p[0]:.4f} {p[1]:.4f})" for p in pts4)
        lines.append(f'  (_upd-solid "{h}" {ps})')
    for h, lyr, col, cw, npts in poly_updates:
        ps = " ".join(f"(list {p[0]:.4f} {p[1]:.4f})" for p in npts)
        lines.append(f'  (_repl-poly "{h}" "{lyr}" {col} {cw:.4f} (list {ps}))')
    for it in all_items:
        lines.append(f'  (_upd-text "{it["h"]}" {it["ha"]} {it["va"]} {it["rot"]:.1f} {it["x"]:.3f} {it["y"]:.3f})')

    lines += ['  (setvar "OSMODE" old_os)', '  (princ "\\nSPREAD_LEFT DONE\\n")', '  (princ))', '(c:SPREAD_LEFT)']
    LSP_OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {LSP_OUT} ({len(lines)} lines)")


if __name__ == "__main__":
    main()

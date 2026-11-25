import math
import re
from pathlib import Path
from PIL import ImageFont
import ezdxf

DXF_PATH = r"C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf"
LSP_OUT = Path(r"c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\apply_py_ready_layout.lsp")
TEXTBOX_PATH = Path(r"c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\acad_textboxes.txt")

ACAD_BOXES = {}
if TEXTBOX_PATH.exists():
    for ln in TEXTBOX_PATH.read_text(encoding="utf-8").splitlines():
        parts = ln.strip().split("|")
        if len(parts) == 3:
            ACAD_BOXES[parts[0]] = (float(parts[1]), float(parts[2]))

FONT_REG = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 100)
FONT_BOLD = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 100)
FONT_TIMES = ImageFont.truetype(r"C:\Windows\Fonts\timesbd.ttf", 100)

WIRE_LAYERS = ("LINE_110", "LINE_220", "TRAM_500", "110", "220", "500")


def acad_width(text, h, style, handle=None):
    if handle and handle in ACAD_BOXES:
        return ACAD_BOXES[handle]
    s = (style or "").upper()
    font = FONT_TIMES if "TIMES" in s else (FONT_BOLD if ("BOLD" in s or "VN_BOLD" in s) else FONT_REG)
    return max(font.getlength(text) * (h / 71.6), 0.5), h * 1.05


def post_py_text(t):
    """Exact representative string produced by the user's PSS/E -> DXF Python script."""
    if t.startswith("@"):
        return "220.5"  # 512.3 / 220.5 / 112.4
    if t.startswith("~"):
        # Parse MW to estimate digit count realistically (~80 -> "101.0 + j33.2")
        return "150.0 + j49.3"
    if t.startswith("&"):
        return "1200.0 + j394.0" if len(t) > 12 else "250.0 + j82.0"
    if t.startswith("#"):
        return "-250.4 + j45.6"
    if t == "$":
        return "9500.0 MW"
    if t == "!":
        return "180.5 MW"
    return t


def post_py_size(t, h, style):
    pt = post_py_text(t)
    s = (style or "").upper()
    font = FONT_TIMES if "TIMES" in s else (FONT_BOLD if ("BOLD" in s or "VN_BOLD" in s) else FONT_REG)
    return max(font.getlength(pt) * (h / 71.6), 0.5), h * 1.05


def text_bbox(x, y, w, th, halign, valign, rot):
    if halign == 0 and valign == 0:
        lx1, lx2, ly1, ly2 = 0.0, w, 0.0, th
    else:
        lx1, lx2 = (0.0, w) if halign == 0 else ((-w / 2.0, w / 2.0) if halign == 1 else (-w, 0.0))
        ly1, ly2 = (0.0, th) if valign in (0, 1) else ((-th / 2.0, th / 2.0) if valign == 2 else (-th, 0.0))
    r = rot % 360.0
    if abs(r - 90.0) < 10.0:
        xs = [-ly1, -ly2]; ys = [lx1, lx2]
        return min(xs) + x, min(ys) + y, max(xs) + x, max(ys) + y
    elif abs(r - 270.0) < 10.0:
        xs = [ly1, ly2]; ys = [-lx1, -lx2]
        return min(xs) + x, min(ys) + y, max(xs) + x, max(ys) + y
    return x + lx1, y + ly1, x + lx2, y + ly2


def box_area_overlap(a, b, pad=0.0):
    ix = min(a[2], b[2] + pad) - max(a[0], b[0] - pad)
    if ix <= 0:
        return 0.0
    iy = min(a[3], b[3] + pad) - max(a[1], b[1] - pad)
    return ix * iy if iy > 0 else 0.0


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


def pt_seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def main():
    doc = ezdxf.readfile(DXF_PATH)
    msp = doc.modelspace()

    busbars = {}       # handle -> (x1, y1, x2, y2, cw, lyr)
    busbar_boxes = []
    wire_segs = []     # (x1, y1, x2, y2, poly_handle)
    arrow_tails = []
    solid_boxes = []   # (x1, y1, x2, y2, cx, cy, lyr, color, handle, horiz)
    circle_boxes = []

    for e in msp:
        tp = e.dxftype()
        lyr = e.dxf.layer
        h = e.dxf.handle
        if tp == "CIRCLE":
            cx, cy, r = float(e.dxf.center.x), float(e.dxf.center.y), float(e.dxf.radius)
            if cx <= 1670:
                circle_boxes.append((cx - r, cy - r, cx + r, cy + r, cx, cy))
        elif tp == "SOLID":
            pts = [tuple(e.dxf.vtx0)[:2], tuple(e.dxf.vtx1)[:2], tuple(e.dxf.vtx2)[:2], tuple(e.dxf.vtx3)[:2]]
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            if max(xs) <= 1670:
                horiz = (max(xs) - min(xs)) >= (max(ys) - min(ys))
                solid_boxes.append((min(xs), min(ys), max(xs), max(ys), sum(xs) / 4.0, sum(ys) / 4.0, lyr, int(e.dxf.color), h, horiz))
        elif tp == "LINE":
            s, t = e.dxf.start, e.dxf.end
            if max(s.x, t.x) <= 1670:
                seg = (float(s.x), float(s.y), float(t.x), float(t.y))
                if lyr in WIRE_LAYERS:
                    wire_segs.append((*seg, h))
                elif lyr in ("PHU_TAI", "NGUON_PHAT", "MUI_TEN"):
                    arrow_tails.append((seg, lyr))
        elif tp == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in e.get_points()]
            if not pts or max(p[0] for p in pts) > 1670:
                continue
            cw = float(getattr(e.dxf, "const_width", 0.0) or 0.0)
            if lyr in WIRE_LAYERS:
                if cw >= 0.4:
                    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                    x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
                    busbars[h] = (x1, y1, x2, y2, cw, lyr)
                    if abs(x2 - x1) < abs(y2 - y1):
                        busbar_boxes.append((x1 - cw * 0.5, y1, x2 + cw * 0.5, y2))
                    else:
                        busbar_boxes.append((x1, y1 - max(cw * 0.5, 0.5), x2, y2 + max(cw * 0.5, 0.5)))
                else:
                    for i in range(len(pts) - 1):
                        wire_segs.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], h))

    HUB_SUBS = {"3DE", "3E2", "3E4", "3EB", "3ED", "3EF", "3F1", "3F3", "3F5", "3F7"}
    XFMR_220_110 = {"4CD", "4CE", "4CF", "4D0", "4D2", "4D3"}

    placed_opt = {}   # primary post-PY collision boxes
    placed_raw = {}   # raw collision boxes (soft penalty so raw DXF looks clean too)
    # Collect Left TEXT entities
    texts = {}
    fixed_boxes = []
    # Keep track of pre-known anchor fixes
    # 3DA & 4C5 -> DI HA TINH (36E at 167.0, 680.6); 3DB & 4C7 -> DI NGHI XUAN (370 at 555.7, 867.2)
    OVERRIDE_XY0 = {
        "3DA": (147.5, 681.5),
        "4C5": (169.0, 684.5),
        "3DB": (532.0, 875.0),
        "4C7": (558.0, 875.0),
    }

    for e in msp.query("TEXT"):
        x, y = anchor_point(e)
        h = e.dxf.handle
        if h in OVERRIDE_XY0:
            x, y = OVERRIDE_XY0[h]
        elif x > 1670:
            continue
        t = e.dxf.text.strip()
        if not t:
            continue
        lyr = e.dxf.layer
        style = e.dxf.style
        ht = float(e.dxf.height)
        ha, va = int(e.dxf.halign), int(e.dxf.valign)
        rot = float(e.dxf.rotation) % 360.0
        if abs(rot - 270.0) < 5.0:
            rot = 90.0
        elif abs(rot - 360.0) < 5.0:
            rot = 0.0

        # Handle $ and ! right-alignment inside box 654
        if h in ("45", "47"):
            nx, nva, nha = 478.0, 2, 2
            ny = 1012.0 if h == "45" else 984.0
            w_p, th_p = post_py_size(t, ht, style)
            rw, rth = acad_width(t, ht, style, h)
            bx_p = text_bbox(nx, ny, w_p, th_p, nha, nva, 0.0)
            texts[h] = {
                "h": h, "lyr": lyr, "style": style, "t": t, "cat": "RESULT_VAL",
                "ht": ht, "x0": nx, "y0": ny, "ha0": nha, "va0": nva, "rot0": 0.0,
                "x": nx, "y": ny, "ha": nha, "va": nva, "rot": 0.0,
                "raw_size": (rw, rth), "post_size": (w_p, th_p), "opt_size": (w_p, th_p),
            }
            fixed_boxes.append(bx_p)
            placed_opt[h] = bx_p
            placed_raw[h] = text_bbox(nx, ny, rw, rth, nha, nva, 0.0)
            continue

        if lyr == "TIEU_DE":
            w, th = acad_width(t, ht, style, h)
            fixed_boxes.append(text_bbox(x, y, w, th, ha, va, rot))
            continue

        cat = t[0] if t[0] in "~@&#" else ("HUB" if (lyr == "TEXT_SUBSTATION" and h in HUB_SUBS) else ("SUB110" if lyr == "TEXT_SUBSTATION" else ("DAY_DAN" if lyr == "DAY_DAN" else None)))
        if cat is None:
            w, th = acad_width(t, ht, style, h)
            fixed_boxes.append(text_bbox(x, y, w, th, ha, va, rot))
            continue

        # Enforce exact standard heights on newly added entities too
        if cat in "~@&#":
            ht = 4.0
        elif cat == "SUB110":
            ht = 5.5
        elif cat == "HUB":
            ht = 8.5

        texts[h] = {
            "h": h, "lyr": lyr, "style": style, "t": t, "cat": cat, "ht": ht,
            "x0": x, "y0": y, "ha0": ha, "va0": va, "rot0": rot,
            "x": x, "y": y, "ha": ha, "va": va, "rot": rot,
        }

    # Pre-compute BOTH dual widths:
    # - post_w, post_th: size AFTER running .py script!
    # - opt_w, opt_th: conservative envelope max(raw, post) for ~ & DAY_DAN SUB110 HUB,
    #                  and for @ we optimize post_w ("220.5" = 14.5mm) STRICTLY at right edge!
    for it in texts.values():
        rw, rth = acad_width(it["t"], it["ht"], it["style"], it["h"])
        pw, pth = post_py_size(it["t"], it["ht"], it["style"])
        it["raw_size"] = (rw, rth)
        it["post_size"] = (pw, pth)
        if it["cat"] == "@":
            it["opt_size"] = (pw, pth)  # Voltage "512.3" post-py size!
        elif it["cat"] in ("~", "&"):
            it["opt_size"] = (max(rw, pw), max(rth, pth))
        elif it["cat"] == "#":
            # Keep compact post-py LF box (still ~38mm) + soft check on raw
            it["opt_size"] = (pw, pth)
        else:
            it["opt_size"] = (rw, rth)

    # Pair SOLID PG arrows for ~ / &
    pg_arrows = []
    for sb in solid_boxes:
        if sb[6] in ("PHU_TAI", "NGUON_PHAT"):
            cx, cy = sb[4], sb[5]
            best_t = None; best_d = 1e9
            for (tx1, ty1, tx2, ty2), tlyr in arrow_tails:
                if tlyr == sb[6]:
                    d = min(math.hypot(tx1 - cx, ty1 - cy), math.hypot(tx2 - cx, ty2 - cy))
                    if d < best_d and d < 6.0:
                        best_d = d; best_t = (tx1, ty1, tx2, ty2)
            if best_t:
                tx1, ty1, tx2, ty2 = best_t
                base = (tx2, ty2) if math.hypot(tx1 - cx, ty1 - cy) < math.hypot(tx2 - cx, ty2 - cy) else (tx1, ty1)
                dx, dy = cx - base[0], cy - base[1]; L = math.hypot(dx, dy) or 1.0
                ux, uy, outer = (dx / L, dy / L, (cx, cy)) if sb[6] == "PHU_TAI" else (-dx / L, -dy / L, base)
                pg_arrows.append((outer[0], outer[1], ux, uy, sb[6]))

    # Special two-line stacked station title: 1C6B (DIEN GIO) + 1C75 (TRUONG SON)
    # Pair clusters: pg (~ / &) + SUB110 + arrow
    sub110_list = [v for v in texts.values() if v["cat"] == "SUB110" and v["h"] != "1C6B"]
    pg_list = [v for v in texts.values() if v["cat"] in ("~", "&")]
    paired_subs = set()
    clusters = []
    for pg in pg_list:
        best_s = None; best_d = 42.0
        for sb in sub110_list:
            if sb["h"] in paired_subs: continue
            d = math.hypot(sb["x0"] - pg["x0"], sb["y0"] - pg["y0"])
            if d < best_d: best_d = d; best_s = sb
        best_a = None; best_da = 35.0
        for ar in pg_arrows:
            d = math.hypot(ar[0] - pg["x0"], ar[1] - pg["y0"])
            if d < best_da: best_da = d; best_a = ar
        if best_s: paired_subs.add(best_s["h"])
        clusters.append((pg, best_s, best_a))
    unpaired_subs = [sb for sb in sub110_list if sb["h"] not in paired_subs]

    # Match ALL @ labels 1-to-1 to their TRUE busbars (using ~ / & anchors FIRST, never allowing 2 @s on 1 busbar!)
    PIN_BUS = {
        "3F2": "1AEA",   # DoLuong220
        "403": "1AF3",   # NamCam110B
        "409": "1AF9",   # HungDong110
        "427": "1B08",   # MT.KheGo
        "1C8E": "1C90",  # MT.BachHa
    }
    BORDER_AT = {"4B9", "4C5", "4C7"}  # true border stubs without busbar

    # Map bus_id -> arrow outer/bus-touch coord or pg anchor
    pg_anchor_by_bid = {}
    for pg, sb, ar in clusters:
        bid = pg["t"][1:].split("/")[0]
        if ar:
            pg_anchor_by_bid[bid] = (ar[0], ar[1])
        else:
            pg_anchor_by_bid[bid] = (pg["x0"], pg["y0"])

    at_list = [v for v in texts.values() if v["cat"] == "@"]
    bus_for_at = {}
    used_busbars = set()

    # Pass 1: Explicit pins
    for at in at_list:
        h = at["h"]
        if h in BORDER_AT:
            bus_for_at[h] = None
        elif h in PIN_BUS and PIN_BUS[h] in busbars:
            bh = PIN_BUS[h]
            bus_for_at[h] = (bh, *busbars[bh])
            used_busbars.add(bh)

    # Pass 2: Match via ~<bus> / &<bus> anchor (within 25mm of an unused busbar)
    for at in at_list:
        h = at["h"]
        if h in bus_for_at:
            continue
        bid = at["t"][1:].split("/")[0]
        if bid in pg_anchor_by_bid:
            px, py = pg_anchor_by_bid[bid]
            best_b = None; bd = 25.0
            for bh, bb in busbars.items():
                if bh in used_busbars:
                    continue
                x1, y1, x2, y2, cw, lyr = bb
                d = math.hypot(px - max(x1, min(px, x2)), py - max(y1, min(py, y2)))
                if d < bd:
                    bd = d; best_b = (bh, *bb)
            if best_b:
                bus_for_at[h] = best_b
                used_busbars.add(best_b[0])

    # Pass 3: Greedy bipartite matching by closest distance for remaining @s (220kV/500kV/110kV main hubs without ~/&)
    rem_pairs = []
    for at in at_list:
        h = at["h"]
        if h in bus_for_at:
            continue
        ax, ay = at["x0"], at["y0"]
        for bh, bb in busbars.items():
            if bh in used_busbars:
                continue
            x1, y1, x2, y2, cw, lyr = bb
            d = math.hypot(ax - max(x1, min(ax, x2)), ay - max(y1, min(ay, y2)))
            if d < 50.0:
                rem_pairs.append((d, h, bh, bb))
    rem_pairs.sort()
    for d, h, bh, bb in rem_pairs:
        if h in bus_for_at or bh in used_busbars:
            continue
        bus_for_at[h] = (bh, *bb)
        used_busbars.add(bh)

    for at in at_list:
        if at["h"] not in bus_for_at:
            bus_for_at[at["h"]] = None
            if at["h"] not in BORDER_AT:
                print("WARNING unmatched @ without free busbar:", at["h"], at["t"])

    # Match EVERY # label to its exact MUI_TEN flow arrow!
    mui_arrows = [s for s in solid_boxes if s[6] == "MUI_TEN"]
    pink_arrows = [s for s in mui_arrows if s[7] == 6]
    PIN_ARROW = {
        "4CB": "190",
        "4CC": "19D",
        "4CD": "1A4",
        "4CE": "1B0",
        "4CF": "1BC",
        "4D0": "1C8",
        "4D1": "1D4",
        "4D2": "1E0",
        "4D3": "1EC",
        "4F6": "202",
        "50B": "6A6",
        "50C": "6A5",
        "58D": "25B",
    }

    hash_list = [v for v in texts.values() if v["cat"] == "#"]
    wire_for_hash = {}
    arrow_for_hash = {}
    for hs in hash_list:
        h = hs["h"]
        hx, hy = hs["x0"], hs["y0"]
        is_h = abs(hs["rot0"]) < 10.0

        # Host wire lookup
        best_seg = None; bsd = 28.0
        for seg in wire_segs:
            sx1, sy1, sx2, sy2, _ = seg
            if math.hypot(sx2 - sx1, sy2 - sy1) < 8.0: continue
            sh = abs(sy1 - sy2) < 0.8; sv = abs(sx1 - sx2) < 0.8
            if is_h and not sh: continue
            if not is_h and not sv: continue
            d = pt_seg_dist(hx, hy, sx1, sy1, sx2, sy2)
            if d < bsd: bsd = d; best_seg = seg
        wire_for_hash[h] = best_seg

        # Arrow lookup
        if h in PIN_ARROW:
            ah = PIN_ARROW[h]
            found = [a for a in mui_arrows if a[8] == ah]
            if found:
                arrow_for_hash[h] = found[0]
                continue

        # Find nearest same-orientation MUI_TEN arrow close to host segment (or < 35mm from orig pos)
        best_a = None; bad = 1e9
        for a in mui_arrows:
            if a[7] == 6 and h not in XFMR_220_110:
                continue  # skip pink MBA arrows for line hashes
            if a[9] != is_h:
                continue
            d_txt = math.hypot(a[4] - hx, a[5] - hy)
            d_seg = pt_seg_dist(a[4], a[5], best_seg[0], best_seg[1], best_seg[2], best_seg[3]) if best_seg else 0.0
            # Strongly prefer arrows ON or parallel (< 14mm) to host wire segment
            if best_seg and d_seg > 15.0:
                continue
            score_d = d_seg * 3.0 + d_txt
            if score_d < bad and d_txt < 45.0:
                bad = score_d; best_a = a
        if best_a is None:
            # Fallback closest same-orientation arrow within 40mm
            for a in mui_arrows:
                if a[7] == 6 or a[9] != is_h: continue
                d_txt = math.hypot(a[4] - hx, a[5] - hy)
                if d_txt < bad and d_txt < 40.0:
                    bad = d_txt; best_a = a
        arrow_for_hash[h] = best_a

    # Static obstacle lookup
    all_raw_segs = [s[:4] for s in wire_segs] + [s[0] for s in arrow_tails]

    def nearby_static(rx1, ry1, rx2, ry2):
        n_fb = [b for b in fixed_boxes if b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        n_bb = [b for b in busbar_boxes if b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        n_cb = [b[:4] for b in circle_boxes if b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        n_sb = [b[:4] for b in solid_boxes if b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        n_ws = [ws for ws in all_raw_segs if max(ws[0], ws[2]) >= rx1 and min(ws[0], ws[2]) <= rx2 and max(ws[1], ws[3]) >= ry1 and min(ws[1], ws[3]) <= ry2]
        return n_fb, n_bb, n_cb, n_sb, n_ws

    def active_placed(excl, env):
        rx1, ry1, rx2, ry2 = env
        po = [b for h, b in placed_opt.items() if h not in excl and b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        pr = [b for h, b in placed_raw.items() if h not in excl and b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]
        return po, pr

    def score_box(opt_box, raw_box, x0, y0, cx_box, cy_box, p_opt, p_raw, stat, pref=0.0):
        bx1, by1, bx2, by2 = opt_box
        s = pref
        if bx1 < 62 or bx2 > 1668 or by1 < 97 or by2 > 1188:
            s += 5000.0
        # HARD penalty on post-PY placed boxes
        for pb in p_opt:
            if bx2 >= pb[0] - 1.2 and bx1 <= pb[2] + 1.2 and by2 >= pb[1] - 1.2 and by1 <= pb[3] + 1.2:
                ov = box_area_overlap(opt_box, pb, pad=1.2)
                if ov > 0:
                    s += 450.0 * ov + 40.0
        # SOFT penalty on raw text overlap (keeps pre-PY readable too!)
        rx1, ry1, rx2, ry2 = raw_box
        for rb in p_raw:
            if rx2 >= rb[0] - 0.5 and rx1 <= rb[2] + 0.5 and ry2 >= rb[1] - 0.5 and ry1 <= rb[3] + 0.5:
                ov = box_area_overlap(raw_box, rb, pad=0.5)
                if ov > 0:
                    s += 8.0 * ov + 1.5

        n_fb, n_bb, n_cb, n_sb, n_ws = stat
        for fb in n_fb:
            ov = box_area_overlap(opt_box, fb, pad=1.0)
            if ov > 0: s += 400.0 * ov + 35.0
        for bb in n_bb:
            ov = box_area_overlap(opt_box, bb, pad=0.8)
            if ov > 0: s += 300.0 * ov + 40.0
        for cb in n_cb:
            ov = box_area_overlap(opt_box, cb, pad=0.8)
            if ov > 0: s += 220.0 * ov + 25.0
        for sb in n_sb:
            ov = box_area_overlap(opt_box, sb, pad=0.8)
            if ov > 0: s += 220.0 * ov + 25.0
        for ws in n_ws:
            cl = seg_box_cross_len(ws, opt_box)
            if cl > 0.2: s += 25.0 * cl + 5.0
        s += 0.1 * math.hypot(cx_box - x0, cy_box - y0)
        return s

    def solve_single(item, cands):
        env = (item["x0"] - 140, item["y0"] - 140, item["x0"] + 140, item["y0"] + 140)
        p_opt, p_raw = active_placed({item["h"]}, env)
        stat = nearby_static(*env)
        ow, oth = item["opt_size"]; rw, rth = item["raw_size"]
        best = None
        for cx, cy, ha, va, rot, pref in cands:
            obx = text_bbox(cx, cy, ow, oth, ha, va, rot)
            rbx = text_bbox(cx, cy, rw, rth, ha, va, rot)
            sc = score_box(obx, rbx, item["x0"], item["y0"], cx, cy, p_opt, p_raw, stat, pref=pref)
            if item["h"] == "1C75" and "1C6B" in texts:
                t1 = texts["1C6B"]; tw, tth = t1["opt_size"]; trw, trth = t1["raw_size"]
                obx1 = text_bbox(cx, cy + 8.0, tw, tth, 1, 2, 0.0)
                rbx1 = text_bbox(cx, cy + 8.0, trw, trth, 1, 2, 0.0)
                sc += score_box(obx1, rbx1, t1["x0"], t1["y0"], cx, cy + 8.0, p_opt, p_raw, stat, pref=0.0)
            if best is None or sc < best[0]:
                best = (sc, cx, cy, ha, va, rot, obx, rbx)
        _, nx, ny, nha, nva, nrot, nobx, nrbx = best
        item.update({"x": nx, "y": ny, "ha": nha, "va": nva, "rot": nrot})
        placed_opt[item["h"]] = nobx
        placed_raw[item["h"]] = nrbx

    # --- TIER 1: Fixed HUB_SUBS (h = 8.5) ---
    for hs_h in HUB_SUBS:
        if hs_h in texts:
            it = texts[hs_h]
            solve_single(it, [(it["x0"] + dx, it["y0"] + dy, 1, 2, 0.0, 0.05 * math.hypot(dx, dy))
                              for dx in (0, -8, 8, -18, 18, -32, 32)
                              for dy in (0, 6, -6, 12, -12, 20, -20)])

    # --- TIER 2: LOCK @ VOLTAGE LABELS AT RIGHT EDGE OF BUSBARS ("sat ben phai thanh cai") ---
    def at_cands(at):
        bb = bus_for_at.get(at["h"])
        if bb:
            _, x1, y1, x2, y2, cw, _ = bb
            byc = 0.5 * (y1 + y2)
            # STRICTLY on right side (x2 + 1.5, halign=0 ML), minimal vertical adjustment only if horizontal wire exits at (x2, byc)
            cands = [
                (x2 + 1.5, byc, 0, 2, 0.0, 0.0),
                (x2 + 1.5, byc + 3.0, 0, 2, 0.0, 2.5),
                (x2 + 1.5, byc - 3.0, 0, 2, 0.0, 2.5),
                (x2 + 4.0, byc, 0, 2, 0.0, 3.5),
                (x2 + 4.0, byc + 3.5, 0, 2, 0.0, 5.0),
                (x2 + 4.0, byc - 3.5, 0, 2, 0.0, 5.0),
            ]
            # For vertical busbars like DoLuong 220 (1AEA: y=508..591) & 110B, place right side of busbar at varied heights
            if abs(y2 - y1) > abs(x2 - x1):
                cands = [(x2 + 2.0, byc + dy, 0, 2, 0.0, 0.2 * abs(dy)) for dy in (0, -8, 8, -18, 18, -28, 28, -36, 36)]
            return cands
        else:
            # Border stubs 4B9 (HaTinhDen), 4C5 (DiHaTinh110), 4C7 (NghiXuan110) -> right side of their arrow!
            return [(at["x0"] + dx, at["y0"] + dy, 0, 2, 0.0, 0.2 * math.hypot(dx, dy))
                    for dx in (0, 6, -6, 14, -14, 24, -24) for dy in (0, 4, -4, 9, -9, 14, -14)]

    for at in at_list:
        solve_single(at, at_cands(at))

    # --- TIER 3: Coupled (~ / & + SUB110) Clusters (sized for POST-PY expanded width!) ---
    def solve_cluster(pg, sb, ar):
        pg_ow, pg_oth = pg["opt_size"]; pg_rw, pg_rth = pg["raw_size"]
        excl = {pg["h"]} | ({sb["h"]} if sb else set())
        if sb and sb["h"] == "1C75" and "1C6B" in texts:
            excl.add("1C6B")
        env = (pg["x0"] - 140, pg["y0"] - 140, pg["x0"] + 140, pg["y0"] + 140)
        p_opt, p_raw = active_placed(excl, env)
        stat = nearby_static(*env)
        ux, uy = (ar[2], ar[3]) if ar else (0.0, -1.0)
        ox, oy = (ar[0], ar[1]) if ar else (pg["x0"], pg["y0"] + 3.0)
        px, py = -uy, ux
        best = None
        for dpg in (4.5, 7.2, 11.0, 15.5, 21.0, 27.0):
            for lat in (0.0, -8.0, 8.0, -16.0, 16.0, -26.0, 26.0, -38.0, 38.0, -50.0, 50.0):
                pgx = ox + ux * dpg + px * lat
                pgy = oy + uy * dpg + py * lat
                pg_obx = text_bbox(pgx, pgy, pg_ow, pg_oth, 1, 2, 0.0)
                pg_rbx = text_bbox(pgx, pgy, pg_rw, pg_rth, 1, 2, 0.0)
                pg_sc = score_box(pg_obx, pg_rbx, pg["x0"], pg["y0"], pgx, pgy, p_opt, p_raw, stat, pref=abs(lat) * 0.25 + max(0, dpg - 5.0) * 0.4)
                if best and pg_sc >= best[0]:
                    continue
                if sb is None:
                    best = (pg_sc, pgx, pgy, pg_obx, pg_rbx, None)
                else:
                    sb_ow, sb_oth = sb["opt_size"]; sb_rw, sb_rth = sb["raw_size"]
                    op_o = p_opt + [pg_obx]; op_r = p_raw + [pg_rbx]
                    sub_cands = [
                        (pgx + ux * 7.0, pgy + uy * 7.0, 0.0),
                        (pgx + ux * 10.0, pgy + uy * 10.0, 1.0),
                        (pgx + ux * 14.0, pgy + uy * 14.0, 2.5),
                        (pgx + ux * 7.0 + px * 12.0, pgy + uy * 7.0 + py * 12.0, 3.0),
                        (pgx + ux * 7.0 - px * 12.0, pgy + uy * 7.0 - py * 12.0, 3.0),
                        (pgx + ux * 7.0 + px * 24.0, pgy + uy * 7.0 + py * 24.0, 5.0),
                        (pgx + ux * 7.0 - px * 24.0, pgy + uy * 7.0 - py * 24.0, 5.0),
                        (sb["x0"], sb["y0"], 4.0),
                        (sb["x0"] + 18, sb["y0"], 6.0),
                        (sb["x0"] - 18, sb["y0"], 6.0),
                        (sb["x0"], sb["y0"] - 8, 6.0),
                        (sb["x0"], sb["y0"] + 8, 6.0),
                    ]
                    for sbx, sby, spref in sub_cands:
                        sb_obx = text_bbox(sbx, sby, sb_ow, sb_oth, 1, 2, 0.0)
                        sb_rbx = text_bbox(sbx, sby, sb_rw, sb_rth, 1, 2, 0.0)
                        tot = pg_sc + score_box(sb_obx, sb_rbx, sb["x0"], sb["y0"], sbx, sby, op_o, op_r, stat, pref=spref)
                        if best is None or tot < best[0]:
                            best = (tot, pgx, pgy, pg_obx, pg_rbx, (sbx, sby, sb_obx, sb_rbx))
        _, pgx, pgy, pg_obx, pg_rbx, sb_res = best
        pg.update({"x": pgx, "y": pgy, "ha": 1, "va": 2, "rot": 0.0})
        placed_opt[pg["h"]] = pg_obx; placed_raw[pg["h"]] = pg_rbx
        if sb and sb_res:
            sb.update({"x": sb_res[0], "y": sb_res[1], "ha": 1, "va": 2, "rot": 0.0})
            placed_opt[sb["h"]] = sb_res[2]; placed_raw[sb["h"]] = sb_res[3]
            if sb["h"] == "1C75" and "1C6B" in texts:
                t1 = texts["1C6B"]
                tw, tth = t1["opt_size"]
                t1x, t1y = sb_res[0], sb_res[1] + 7.5
                t1.update({"x": t1x, "y": t1y, "ha": 1, "va": 2, "rot": 0.0})
                placed_opt["1C6B"] = text_bbox(t1x, t1y, tw, tth, 1, 2, 0.0)
                placed_raw["1C6B"] = text_bbox(t1x, t1y, *t1["raw_size"], 1, 2, 0.0)

    for pg, sb, ar in clusters:
        solve_cluster(pg, sb, ar)
    for sb in unpaired_subs:
        cands = [(sb["x0"] + dx, sb["y0"] + dy, 1, 2, 0.0, 0.1 * math.hypot(dx, dy))
                 for dx in (0, -8, 8, -16, 16, -28, 28, -40, 40) for dy in (0, 5, -5, 10, -10, 16, -16, -24, 24)]
        solve_single(sb, cands)
        if sb["h"] == "1C75" and "1C6B" in texts:
            t1 = texts["1C6B"]; tw, tth = t1["opt_size"]
            t1x, t1y = sb["x"], sb["y"] + 8.0
            t1.update({"x": t1x, "y": t1y, "ha": 1, "va": 2, "rot": 0.0})
            placed_opt["1C6B"] = text_bbox(t1x, t1y, tw, tth, 1, 2, 0.0)
            placed_raw["1C6B"] = text_bbox(t1x, t1y, *t1["raw_size"], 1, 2, 0.0)

    # --- TIER 4: # LF LABELS STRICTLY ANCHORED NEAR THEIR MUI_TEN ARROWHEAD ---
    def hash_cands(hs):
        h = hs["h"]
        arr = arrow_for_hash.get(h)
        seg = wire_for_hash.get(h)
        rot = hs["rot0"]

        if h in XFMR_220_110 and arr:
            ax, ay = arr[4], arr[5]
            # Vertical rotated 90 deg strictly near pink MBA arrow!
            return [(ax + dx, ay + dy, 1, 2, 90.0, 0.45 * abs(dx) + 0.15 * abs(dy))
                    for dx in (-4.5, 4.5, -9.0, 9.0, -14.0, 14.0, -22.0, 22.0)
                    for dy in (0, 3, -3, 7, -7, 12, -12)]

        if arr:
            ax, ay = arr[4], arr[5]
            is_h = arr[9]
            if is_h:
                cands = []
                for along in (0, 5, -5, 10, -10, 16, -16, 22, -22):
                    for perp in (3.6, -3.6, 6.2, -6.2, 9.5, -9.5, 13.0, -13.0):
                        cands.append((ax + along, ay + perp, 1, 2, 0.0, 0.55 * abs(along) + 0.45 * abs(perp)))
                return cands
            else:
                cands = []
                for along in (0, 5, -5, 10, -10, 16, -16, 22, -22):
                    for perp in (-3.6, 3.6, -6.2, 6.2, -9.5, 9.5, -13.0, 13.0):
                        cands.append((ax + perp, ay + along, 1, 2, 90.0, 0.55 * abs(along) + 0.45 * abs(perp)))
                return cands

        # Fallback if a newly user-added line doesn't have an arrow on it: stay cleanly on its wire!
        cands = []
        if seg:
            sx1, sy1, sx2, sy2, _ = seg
            mx, my = 0.5 * (sx1 + sx2), 0.5 * (sy1 + sy2)
            if abs(sy1 - sy2) < 0.8:
                for dx in (0, 6, -6, 14, -14, 24, -24):
                    for p in (3.6, -3.6, 6.2, -6.2, 9.5, -9.5):
                        cands.append((hs["x0"] + dx, sy1 + p, 1, 2, 0.0, 0.3 * abs(dx) + 0.4 * abs(p)))
            else:
                for dy in (0, 6, -6, 14, -14, 24, -24):
                    for p in (-3.6, 3.6, -6.2, 6.2, -9.5, 9.5):
                        cands.append((sx1 + p, hs["y0"] + dy, 1, 2, 90.0, 0.3 * abs(dy) + 0.4 * abs(p)))
        for dx in (0, -8, 8, -18, 18):
            for dy in (0, -5, 5, -11, 11):
                cands.append((hs["x0"] + dx, hs["y0"] + dy, 1, 2, rot, 12.0 + 0.25 * math.hypot(dx, dy)))
        return cands

    for hs in hash_list:
        solve_single(hs, hash_cands(hs))

    # --- TIER 5: DAY_DAN yellow labels ---
    dd_list = [v for v in texts.values() if v["cat"] == "DAY_DAN"]
    for dd in dd_list:
        solve_single(dd, [(dd["x0"] + dx, dd["y0"] + dy, 1, 2, dd["rot0"], 0.2 * math.hypot(dx, dy))
                          for dx in (0, -8, 8, -18, 18, -30, 30, -45, 45)
                          for dy in (0, -4, 4, -8, 8, -14, 14)])

    # --- 2 REFINEMENT PASSES (solving post-PY + right-edge @ + arrow-tied #) ---
    for _ in range(2):
        for at in at_list:
            solve_single(at, at_cands(at))
        for pg, sb, ar in clusters:
            solve_cluster(pg, sb, ar)
        for sb in unpaired_subs:
            cands = [(sb["x0"] + dx, sb["y0"] + dy, 1, 2, 0.0, 0.1 * math.hypot(dx, dy))
                     for dx in (0, -8, 8, -16, 16, -28, 28, -40, 40) for dy in (0, 5, -5, 10, -10, 16, -16, -24, 24)]
            solve_single(sb, cands)
            if sb["h"] == "1C75" and "1C6B" in texts:
                t1 = texts["1C6B"]; tw, tth = t1["opt_size"]
                t1x, t1y = sb["x"], sb["y"] + 8.0
                t1.update({"x": t1x, "y": t1y, "ha": 1, "va": 2, "rot": 0.0})
                placed_opt["1C6B"] = text_bbox(t1x, t1y, tw, tth, 1, 2, 0.0)
                placed_raw["1C6B"] = text_bbox(t1x, t1y, *t1["raw_size"], 1, 2, 0.0)
        for hs in hash_list:
            solve_single(hs, hash_cands(hs))
        for dd in dd_list:
            solve_single(dd, [(dd["x0"] + dx, dd["y0"] + dy, 1, 2, dd["rot0"], 0.2 * math.hypot(dx, dy))
                              for dx in (0, -8, 8, -18, 18, -30, 30, -45, 45)
                              for dy in (0, -4, 4, -8, 8, -14, 14)])

    # Audit Post-PY & Arrow distances
    all_items = list(texts.values())
    t_ov_post = []
    for i in range(len(all_items)):
        for j in range(i + 1, len(all_items)):
            ov = box_area_overlap(placed_opt[all_items[i]["h"]], placed_opt[all_items[j]["h"]], pad=0.1)
            if ov > 0.2:
                t_ov_post.append((all_items[i]["h"], all_items[i]["t"], all_items[j]["h"], all_items[j]["t"], round(ov, 1)))
    b_ov_post = [it["t"] for it in all_items if any(box_area_overlap(placed_opt[it["h"]], bb, pad=0.1) > 0.2 for bb in busbar_boxes)]

    far_hashes = []
    for hs in hash_list:
        arr = arrow_for_hash.get(hs["h"])
        if arr:
            d = math.hypot(hs["x"] - arr[4], hs["y"] - arr[5])
            if d > 25.0:
                far_hashes.append((hs["h"], hs["t"], round(d, 1)))

    print(f"POST-PY collisions: text-vs-text={len(t_ov_post)}, text-vs-busbar={len(b_ov_post)}")
    for ov in t_ov_post:
        print("  T-OV:", ov)
    if b_ov_post:
        print("  BUS-OV:", b_ov_post)
    print(f"Hashes >25mm from arrow: {len(far_hashes)} -> {far_hashes}")

    # Emit LISP updater
    lines = [
        '(defun _upd-text-p (h ha va rot x y / ent ed rad)',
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
        '(defun c:PREPARE_FOR_PY ( / old_os)',
        '  (setq old_os (getvar "OSMODE")) (setvar "OSMODE" 0)',
    ]
    for it in all_items:
        lines.append(f'  (_upd-text-p "{it["h"]}" {it["ha"]} {it["va"]} {it["rot"]:.1f} {it["x"]:.3f} {it["y"]:.3f})')
    lines += ['  (setvar "OSMODE" old_os)', '  (princ "\\nPREPARE_FOR_PY DONE\\n")', '  (princ))', '(c:PREPARE_FOR_PY)']
    LSP_OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {LSP_OUT} ({len(all_items)} text updates)")


if __name__ == "__main__":
    main()

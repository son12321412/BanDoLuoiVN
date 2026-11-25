import math
from pathlib import Path
from PIL import ImageFont
import ezdxf

DXF_PATH = r"C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf"
LSP_OUT = Path(r"c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\apply_bottom_right_polish.lsp")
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


def text_size(text, h, style, handle=None):
    if handle and handle in ACAD_BOXES:
        return ACAD_BOXES[handle]
    s = (style or "").upper()
    font = FONT_TIMES if "TIMES" in s else (FONT_BOLD if ("BOLD" in s or "VN_BOLD" in s) else FONT_REG)
    return max(font.getlength(text) * (h / 71.6), 0.5), h * 1.05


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
    if ix <= 0: return 0.0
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


def main():
    doc = ezdxf.readfile(DXF_PATH)
    msp = doc.modelspace()

    # Exact local drops into empty bottom-right corner:
    # - Group A (TD.NhanHac 37303 bus & arrow & gen & texts): dy = -140.0 (381.2 -> 241.2)
    # - Group B (horizontal trunks 349.72 & 338.99 + bridge arcs + 271/272 + texts): dy = -55.0 (349.7 -> 294.7, 339.0 -> 284.0)
    # - Group C (QuyHop110 37171 & TD.NamPong 37197): dy = -95.0 (509.6 -> 414.6)
    DY_NHANHAC = -140.0
    DY_TRUNK = -55.0
    DY_QUYHOP = -95.0

    # Custom transformed geometry collectors
    poly_updates = []
    line_updates = []
    solid_updates = []
    arc_updates = []
    text_shifts = {}

    # Identify point modifiers for connected polylines
    def shift_poly_pts(h, pts):
        npts = list(pts)
        if h in ("1B3F", "1B40"):
            return [(x, y + DY_QUYHOP) for x, y in npts]
        if h == "1B45":
            return [(x, y + DY_NHANHAC) for x, y in npts]
        if h in ("1A75", "1A77", "1AB9", "1ABA"):
            return [(x, y + DY_QUYHOP if abs(y - 509.6) < 0.8 else y) for x, y in npts]
        if h == "1A79":
            return [(x, y + DY_QUYHOP if abs(y - 509.5) < 0.8 else y) for x, y in npts]
        if h in ("1B79", "1B7A", "1B7C", "1B7D"):
            return [(x, y + DY_TRUNK if abs(y - 349.7) < 0.8 or abs(y - 339.0) < 0.8 else y) for x, y in npts]
        if h == "1B7B":
            out = []
            for x, y in npts:
                if abs(y - 349.7) < 0.8:
                    out.append((x, y + DY_TRUNK))
                elif abs(y - 381.2) < 0.8:
                    out.append((x, y + DY_NHANHAC))
                else:
                    out.append((x, y))
            return out
        if h == "1B7E":
            return [(x, y + DY_TRUNK if abs(y - 339.0) < 0.8 else y) for x, y in npts]
        if h == "1ADE":
            # 1ADE goes: (1437.8,509.5)->(1437.8,535.8)->(1583.3,535.8)->(1583.3,349.7)->(1555.2,349.7)->(1555.2,381.2)
            out = []
            for idx, (x, y) in enumerate(npts):
                if idx == 0 and abs(y - 509.5) < 0.8:
                    out.append((x, y + DY_QUYHOP))
                elif abs(y - 349.7) < 0.8:
                    out.append((x, y + DY_TRUNK))
                elif abs(y - 381.2) < 0.8:
                    out.append((x, y + DY_NHANHAC))
                else:
                    out.append((x, y))
            return out
        return None

    # Text initial shift mapping for bottom-right moved stations/trunks
    for th in ("4A1", "4A2", "3C8"):
        text_shifts[th] = (0.0, DY_NHANHAC)
    for th in ("3C2", "495", "496", "3C3", "497", "498"):
        text_shifts[th] = (0.0, DY_QUYHOP)
    for th in ("5AD", "5AE", "5AF", "5B0"):
        text_shifts[th] = (0.0, DY_TRUNK)
    for th in ("51F", "520", "525", "526", "5BB", "5BC"):
        text_shifts[th] = (0.0, 0.5 * DY_QUYHOP)

    # Scan DXF for geometry + collision obstacles after applying Stage 2
    busbar_boxes_only = []
    busbars_clean = []
    circle_boxes = []
    solid_boxes = []
    arrow_tails = []
    wire_segs = []

    for e in msp:
        tp = e.dxftype()
        lyr = e.dxf.layer
        h = e.dxf.handle

        if tp == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in e.get_points()]
            if not pts or max(p[0] for p in pts) > 1650:
                continue
            cw = float(getattr(e.dxf, "const_width", 0.0) or 0.0)
            col = int(e.dxf.color)
            new_pts = shift_poly_pts(h, pts)
            if new_pts is not None:
                poly_updates.append((h, lyr, col, cw, new_pts))
                pts = new_pts
            if lyr in ("LINE_110", "LINE_220", "TRAM_500"):
                if cw >= 0.4:
                    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                    box = (min(xs) - cw * 0.5, min(ys), max(xs) + cw * 0.5, max(ys)) if abs(xs[0] - xs[-1]) < abs(ys[0] - ys[-1]) else (min(xs), min(ys) - max(cw * 0.5, 0.5), max(xs), max(ys) + max(cw * 0.5, 0.5))
                    busbar_boxes_only.append(box)
                    busbars_clean.append((min(xs), min(ys), max(xs), max(ys), cw))
                else:
                    for i in range(len(pts) - 1):
                        wire_segs.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]))

        elif tp == "LINE":
            s, t = e.dxf.start, e.dxf.end
            if max(s.x, t.x) > 1650: continue
            p1, p2 = (float(s.x), float(s.y)), (float(t.x), float(t.y))
            if h == "34A":
                p1 = (p1[0], p1[1] + DY_NHANHAC); p2 = (p2[0], p2[1] + DY_NHANHAC)
                line_updates.append((h, p1, p2))
            elif h in ("33D", "340"):
                p1 = (p1[0], p1[1] + DY_QUYHOP); p2 = (p2[0], p2[1] + DY_QUYHOP)
                line_updates.append((h, p1, p2))
            if lyr in ("LINE_110", "LINE_220", "TRAM_500"):
                wire_segs.append((*p1, *p2))
            elif lyr in ("PHU_TAI", "NGUON_PHAT", "MUI_TEN"):
                arrow_tails.append(((*p1, *p2), lyr, h))

        elif tp == "CIRCLE":
            cx, cy, r = float(e.dxf.center.x), float(e.dxf.center.y), float(e.dxf.radius)
            if cx <= 1650:
                circle_boxes.append((cx - r, cy - r, cx + r, cy + r, cx, cy))

        elif tp == "SOLID":
            pts = [tuple(e.dxf.vtx0)[:2], tuple(e.dxf.vtx1)[:2], tuple(e.dxf.vtx2)[:2], tuple(e.dxf.vtx3)[:2]]
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            if max(xs) > 1650: continue
            dy = 0.0
            if h == "349": dy = DY_NHANHAC
            elif h in ("33E", "33F"): dy = DY_QUYHOP
            elif h in ("271", "272"): dy = DY_TRUNK
            if dy != 0.0:
                pts = [(px, py + dy) for px, py in pts]
                solid_updates.append((h, pts))
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            solid_boxes.append((min(xs), min(ys), max(xs), max(ys), sum(xs)/4.0, sum(ys)/4.0, lyr))

        elif tp == "ARC":
            if h in ("19FF", "1A00", "1A04", "1A05"):
                arc_updates.append((h, float(e.dxf.center.x), float(e.dxf.center.y) + DY_TRUNK))

    # Texts setup
    HUB_SUBS = {"3DE", "3E2", "3E4", "3EB", "3ED", "3EF", "3F1", "3F3", "3F5", "3F7"}
    XFMR_220_110 = {"4CD", "4CE", "4CF", "4D0", "4D2", "4D3"}

    texts = {}
    fixed_boxes = []
    for e in msp.query("TEXT"):
        x, y = anchor_point(e)
        if x > 1650: continue
        t = e.dxf.text.strip()
        if not t: continue
        h = e.dxf.handle; lyr = e.dxf.layer; style = e.dxf.style; ht = float(e.dxf.height)
        ha, va = int(e.dxf.halign), int(e.dxf.valign)
        rot = float(e.dxf.rotation) % 360.0
        if abs(rot - 270.0) < 5.0: rot = 90.0
        elif abs(rot - 360.0) < 5.0: rot = 0.0
        if lyr == "TIEU_DE":
            w, th = text_size(t, ht, style, h)
            fixed_boxes.append(text_bbox(x, y, w, th, ha, va, rot))
            continue
        cat = t[0] if t[0] in "~@&#" else ("HUB" if (lyr == "TEXT_SUBSTATION" and h in HUB_SUBS) else ("SUB110" if lyr == "TEXT_SUBSTATION" else ("DAY_DAN" if lyr == "DAY_DAN" else None)))
        if cat is None:
            w, th = text_size(t, ht, style, h)
            fixed_boxes.append(text_bbox(x, y, w, th, ha, va, rot))
            continue
        dx, dy = text_shifts.get(h, (0.0, 0.0))
        x0, y0 = x + dx, y + dy
        texts[h] = {"h": h, "lyr": lyr, "style": style, "t": t, "cat": cat, "new_ht": ht,
                    "x0": x0, "y0": y0, "ha0": ha, "va0": va, "rot0": rot,
                    "x": x0, "y": y0, "ha": ha, "va": va, "rot": rot}

    pg_arrows = []
    for sb in solid_boxes:
        if sb[6] in ("PHU_TAI", "NGUON_PHAT"):
            cx, cy = sb[4], sb[5]
            best_t = None; best_d = 1e9
            for (tx1, ty1, tx2, ty2), tlyr, _ in arrow_tails:
                if tlyr == sb[6]:
                    d = min(math.hypot(tx1 - cx, ty1 - cy), math.hypot(tx2 - cx, ty2 - cy))
                    if d < best_d and d < 6.0: best_d = d; best_t = (tx1, ty1, tx2, ty2)
            if best_t:
                tx1, ty1, tx2, ty2 = best_t
                base = (tx2, ty2) if math.hypot(tx1 - cx, ty1 - cy) < math.hypot(tx2 - cx, ty2 - cy) else (tx1, ty1)
                dx, dy = cx - base[0], cy - base[1]; L = math.hypot(dx, dy) or 1.0
                ux, uy, outer = (dx/L, dy/L, (cx, cy)) if sb[6] == "PHU_TAI" else (-dx/L, -dy/L, base)
                pg_arrows.append((outer[0], outer[1], ux, uy, sb[6]))

    sub110_list = [v for v in texts.values() if v["cat"] == "SUB110"]
    pg_list = [v for v in texts.values() if v["cat"] in ("~", "&")]
    paired_subs = set(); clusters = []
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
        ax, ay = at["x0"], at["y0"]; best_b = None; best_d = 28.0
        for bb in busbars_clean:
            bx1, by1, bx2, by2, cw = bb
            d = math.hypot(ax - max(bx1, min(ax, bx2)), ay - max(by1, min(ay, by2)))
            if d < best_d: best_d = d; best_b = bb
        bus_for_at[at["h"]] = best_b

    hash_list = [v for v in texts.values() if v["cat"] == "#"]
    wire_for_hash = {}
    for hs in hash_list:
        hx, hy = hs["x0"], hs["y0"]; best_seg = None; best_d = 28.0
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

    def score_box(box, x0, y0, cx_box, cy_box, placed_boxes, stat, pref=0.0):
        bx1, by1, bx2, by2 = box; s = pref
        if bx1 < 82 or bx2 > 1610 or by1 < 120 or by2 > 1178: s += 5000.0
        for pb in placed_boxes:
            if bx2 >= pb[0] - 1.0 and bx1 <= pb[2] + 1.0 and by2 >= pb[1] - 1.0 and by1 <= pb[3] + 1.0:
                ov = box_area_overlap(box, pb, pad=1.0)
                if ov > 0: s += 350.0 * ov + 30.0
        n_fb, n_bb, n_cb, n_sb, n_ws = stat
        for fb in n_fb:
            ov = box_area_overlap(box, fb, pad=0.8)
            if ov > 0: s += 300.0 * ov + 25.0
        for bb in n_bb:
            ov = box_area_overlap(box, bb, pad=0.6)
            if ov > 0: s += 260.0 * ov + 35.0
        for cb in n_cb:
            ov = box_area_overlap(box, cb, pad=0.8)
            if ov > 0: s += 200.0 * ov + 25.0
        for sb in n_sb:
            ov = box_area_overlap(box, sb, pad=0.8)
            if ov > 0: s += 200.0 * ov + 25.0
        for ws in n_ws:
            cl = seg_box_cross_len(ws, box)
            if cl > 0.2: s += 22.0 * cl + 5.0
        s += 0.12 * math.hypot(cx_box - x0, cy_box - y0)
        return s

    placed = {}
    def active_placed(excl, env):
        rx1, ry1, rx2, ry2 = env
        return [b for h, b in placed.items() if h not in excl and b[2] >= rx1 and b[0] <= rx2 and b[3] >= ry1 and b[1] <= ry2]

    def solve_single(item, cands):
        env = (item["x0"] - 140, item["y0"] - 140, item["x0"] + 140, item["y0"] + 140)
        others = active_placed({item["h"]}, env); stat = nearby_static(*env)
        w, th = text_size(item["t"], item["new_ht"], item["style"], item["h"])
        best = None
        for cx, cy, ha, va, rot, pref in cands:
            bx = text_bbox(cx, cy, w, th, ha, va, rot)
            sc = score_box(bx, item["x0"], item["y0"], cx, cy, others, stat, pref=pref)
            if best is None or sc < best[0]: best = (sc, cx, cy, ha, va, rot, bx)
        _, nx, ny, nha, nva, nrot, nbx = best
        item.update({"x": nx, "y": ny, "ha": nha, "va": nva, "rot": nrot})
        placed[item["h"]] = nbx

    for hs_h in HUB_SUBS:
        if hs_h in texts:
            it = texts[hs_h]
            solve_single(it, [(it["x0"]+dx, it["y0"]+dy, 1, 2, 0.0, 0.05*math.hypot(dx,dy)) for dx in (0,-8,8,-18,18,-32,32) for dy in (0,6,-6,12,-12,20,-20)])

    def solve_cluster(pg, sb, ar):
        pg_w, pg_th = text_size(pg["t"], pg["new_ht"], pg["style"], pg["h"])
        excl = {pg["h"]} | ({sb["h"]} if sb else set())
        env = (pg["x0"] - 130, pg["y0"] - 130, pg["x0"] + 130, pg["y0"] + 130)
        others = active_placed(excl, env); stat = nearby_static(*env)
        ux, uy = (ar[2], ar[3]) if ar else (0.0, -1.0)
        ox, oy = (ar[0], ar[1]) if ar else (pg["x0"], pg["y0"] + 3.0)
        px, py = -uy, ux; best = None
        for dpg in (4.5, 7.0, 10.5, 15.0, 21.0):
            for lat in (0.0, -8.0, 8.0, -16.0, 16.0, -26.0, 26.0, -36.0, 36.0):
                pgx = ox + ux*dpg + px*lat; pgy = oy + uy*dpg + py*lat
                pg_box = text_bbox(pgx, pgy, pg_w, pg_th, 1, 2, 0.0)
                pg_sc = score_box(pg_box, pg["x0"], pg["y0"], pgx, pgy, others, stat, pref=abs(lat)*0.25 + max(0, dpg-5.0)*0.4)
                if best and pg_sc >= best[0]: continue
                if sb is None:
                    best = (pg_sc, pgx, pgy, pg_box, None)
                else:
                    sb_w, sb_th = text_size(sb["t"], sb["new_ht"], sb["style"], sb["h"])
                    op = others + [pg_box]
                    for sbx, sby, spref in [(pgx+ux*6.5, pgy+uy*6.5, 0.0), (pgx+ux*9.5, pgy+uy*9.5, 1.0), (pgx+ux*13.0, pgy+uy*13.0, 2.5),
                                            (pgx+ux*6.5+px*10.0, pgy+uy*6.5+py*10.0, 3.0), (pgx+ux*6.5-px*10.0, pgy+uy*6.5-py*10.0, 3.0),
                                            (sb["x0"], sb["y0"], 4.0), (sb["x0"]+16, sb["y0"], 6.0), (sb["x0"]-16, sb["y0"], 6.0)]:
                        sb_box = text_bbox(sbx, sby, sb_w, sb_th, 1, 2, 0.0)
                        tot = pg_sc + score_box(sb_box, sb["x0"], sb["y0"], sbx, sby, op, stat, pref=spref)
                        if best is None or tot < best[0]: best = (tot, pgx, pgy, pg_box, (sbx, sby, sb_box))
        _, pgx, pgy, pg_box, sb_res = best
        pg.update({"x": pgx, "y": pgy, "ha": 1, "va": 2, "rot": 0.0}); placed[pg["h"]] = pg_box
        if sb and sb_res:
            sb.update({"x": sb_res[0], "y": sb_res[1], "ha": 1, "va": 2, "rot": 0.0}); placed[sb["h"]] = sb_res[2]

    for pg, sb, ar in clusters: solve_cluster(pg, sb, ar)
    for sb in unpaired_subs:
        solve_single(sb, [(sb["x0"]+dx, sb["y0"]+dy, 1, 2, 0.0, 0.1*math.hypot(dx,dy)) for dx in (0,-8,8,-16,16,-28,28) for dy in (0,5,-5,10,-10,16,-16)])

    def at_cands(at):
        bb = bus_for_at.get(at["h"]); cands = []
        if bb:
            bx1, by1, bx2, by2, cw = bb; bxc, byc = 0.5*(bx1+bx2), 0.5*(by1+by2)
            cands += [(bx2+1.2, byc, 0, 2, 0.0, 0.0), (bx2+1.2, byc+4.0, 0, 2, 0.0, 4.0), (bx2+1.2, byc-4.0, 0, 2, 0.0, 4.0),
                      (bx1-1.2, byc, 2, 2, 0.0, 5.0), (bx1-1.2, byc+4.0, 2, 2, 0.0, 8.0), (bx1-1.2, byc-4.0, 2, 2, 0.0, 8.0)]
            for dy in (4.8, -4.8, 9.0, -9.0):
                for dx in (0, -10, 10, -20, 20): cands.append((bxc+dx, byc+dy, 1, 2, 0.0, 7.0 + 0.15*(abs(dx)+abs(dy))))
        else:
            for dx in (0, 8, -8, 18, -18):
                for dy in (0, 5, -5, 10, -10): cands.append((at["x0"]+dx, at["y0"]+dy, at["ha0"], at["va0"], 0.0, 0.2*math.hypot(dx,dy)))
        return cands
    for at in at_list: solve_single(at, at_cands(at))

    def hash_cands(hs):
        h = hs["h"]
        if h in XFMR_220_110:
            # Allow shifting cleanly along XFMR gap OR just beside busbar end in open space so ZERO busbar touch!
            return [(hs["x0"]+dx, hs["y0"]+dy, 1, 2, 90.0, 0.18*math.hypot(dx,dy))
                    for dx in (0, 8, -8, 18, -18, 30, -30, 44, -44, 58, -58)
                    for dy in (0, 8, -8, 18, -18, 28, -28)]
        seg = wire_for_hash.get(h); rot = hs["rot0"]; cands = []
        if seg:
            sx1, sy1, sx2, sy2 = seg
            if abs(sy1 - sy2) < 0.8:
                xmin, xmax = min(sx1, sx2), max(sx1, sx2); hy = 0.5*(sy1+sy2)
                step = max(8.0, (xmax-xmin)/9.0)
                xs = [hs["x0"]] + [hs["x0"]+s*k*step for k in range(1,10) for s in (1,-1) if xmin+4 <= hs["x0"]+s*k*step <= xmax-4]
                for ax in xs[:14]:
                    for p in (3.2, -3.2, 5.8, -5.8, 9.0, -9.0): cands.append((ax, hy+p, 1, 2, 0.0, abs(p)*0.4 + 0.05*abs(ax-hs["x0"])))
            else:
                ymin, ymax = min(sy1, sy2), max(sy1, sy2); vx = 0.5*(sx1+sx2)
                step = max(8.0, (ymax-ymin)/9.0)
                ys = [hs["y0"]] + [hs["y0"]+s*k*step for k in range(1,10) for s in (1,-1) if ymin+4 <= hs["y0"]+s*k*step <= ymax-4]
                for ay in ys[:14]:
                    for p in (-3.2, 3.2, -5.8, 5.8, -9.0, 9.0): cands.append((vx+p, ay, 1, 2, 90.0, abs(p)*0.4 + 0.05*abs(ay-hs["y0"])))
        for dx in (0,-10,10,-22,22,-36,36):
            for dy in (0,-6,6,-12,12,-22,22): cands.append((hs["x0"]+dx, hs["y0"]+dy, 1, 2, rot, 12.0+0.25*math.hypot(dx,dy)))
        return cands
    for hs in hash_list: solve_single(hs, hash_cands(hs))

    dd_list = [v for v in texts.values() if v["cat"] == "DAY_DAN"]
    for dd in dd_list:
        solve_single(dd, [(dd["x0"]+dx, dd["y0"]+dy, 1, 2, dd["rot0"], 0.2*math.hypot(dx,dy)) for dx in (0,-8,8,-18,18,-30,30) for dy in (0,-4,4,-8,8,-12,12)])

    for _ in range(2):
        for pg, sb, ar in clusters: solve_cluster(pg, sb, ar)
        for at in at_list: solve_single(at, at_cands(at))
        for hs in hash_list: solve_single(hs, hash_cands(hs))
        for dd in dd_list:
            solve_single(dd, [(dd["x0"]+dx, dd["y0"]+dy, 1, 2, dd["rot0"], 0.2*math.hypot(dx,dy)) for dx in (0,-8,8,-18,18,-30,30) for dy in (0,-4,4,-8,8,-12,12)])

    all_items = list(texts.values())
    t_ov = sum(1 for i in range(len(all_items)) for j in range(i+1, len(all_items)) if box_area_overlap(placed[all_items[i]["h"]], placed[all_items[j]["h"]], pad=0.1) > 0.2)
    b_ov = sum(1 for it in all_items if any(box_area_overlap(placed[it["h"]], bb, pad=0.1) > 0.2 for bb in busbar_boxes_only))
    print(f"Final polish collisions: text-vs-text={t_ov}, text-vs-busbar={b_ov}")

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
        '(defun c:POLISH_BR ( / old_os)',
        '  (setq old_os (getvar "OSMODE")) (setvar "OSMODE" 0)',
    ]
    for h, ns, nt in line_updates:
        lines.append(f'  (_set-pt-ent "{h}" (list {ns[0]:.4f} {ns[1]:.4f} 0.0) (list {nt[0]:.4f} {nt[1]:.4f} 0.0))')
    for h, ncx, ncy in arc_updates:
        lines.append(f'  (_set-pt-ent "{h}" (list {ncx:.4f} {ncy:.4f} 0.0) nil)')
    for h, pts4 in solid_updates:
        ps = " ".join(f"(list {p[0]:.4f} {p[1]:.4f})" for p in pts4)
        lines.append(f'  (_upd-solid "{h}" {ps})')
    for h, lyr, col, cw, npts in poly_updates:
        ps = " ".join(f"(list {p[0]:.4f} {p[1]:.4f})" for p in npts)
        lines.append(f'  (_repl-poly "{h}" "{lyr}" {col} {cw:.4f} (list {ps}))')
    for it in all_items:
        lines.append(f'  (_upd-text "{it["h"]}" {it["ha"]} {it["va"]} {it["rot"]:.1f} {it["x"]:.3f} {it["y"]:.3f})')

    lines += ['  (setvar "OSMODE" old_os)', '  (princ "\\nPOLISH_BR DONE\\n")', '  (princ))', '(c:POLISH_BR)']
    LSP_OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {LSP_OUT} ({len(lines)} lines)")


if __name__ == "__main__":
    main()

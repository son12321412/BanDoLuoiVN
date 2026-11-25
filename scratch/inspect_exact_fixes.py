import ezdxf, math
from collections import defaultdict, deque

doc = ezdxf.readfile(r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf')
msp = doc.modelspace()

def get_pos(e):
    x, y = e.dxf.insert.x, e.dxf.insert.y
    if e.dxf.halign != 0 or e.dxf.valign != 0:
        ap = e.dxf.get('align_point', None)
        if ap and (ap.x != 0 or ap.y != 0):
            x, y = ap.x, ap.y
    return x, y

def solid_info(e):
    pts = [e.dxf.vtx0, e.dxf.vtx1, e.dxf.vtx2]
    cx, cy = sum(p.x for p in pts)/3.0, sum(p.y for p in pts)/3.0
    d01 = math.hypot(pts[0].x-pts[1].x, pts[0].y-pts[1].y)
    d12 = math.hypot(pts[1].x-pts[2].x, pts[1].y-pts[2].y)
    d02 = math.hypot(pts[0].x-pts[2].x, pts[0].y-pts[2].y)
    if d01 <= d12 and d01 <= d02: apex, b1, b2 = pts[2], pts[0], pts[1]
    elif d12 <= d01 and d12 <= d02: apex, b1, b2 = pts[0], pts[1], pts[2]
    else: apex, b1, b2 = pts[1], pts[0], pts[2]
    bx, by = (b1.x+b2.x)/2, (b1.y+b2.y)/2
    ori = 'H' if abs(apex.x-bx) >= abs(apex.y-by) else 'V'
    return cx, cy, ori, e.dxf.color

def pt_seg_d(px, py, x1, y1, x2, y2):
    vx, vy = x2-x1, y2-y1
    l2 = vx*vx+vy*vy
    if l2 == 0: return math.hypot(px-x1, py-y1)
    t = max(0.0, min(1.0, ((px-x1)*vx+(py-y1)*vy)/l2))
    return math.hypot(px-(x1+t*vx), py-(y1+t*vy))

# Build wire entities + busbars + arcs (for jumping over crossing wires)
wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
busbars = []  # (x1, y1, x2, y2, layer)
wire_ents = []  # (handle, layer, [(p1, p2), ...])
raw_segs = []
for e in msp:
    if e.dxf.layer not in wire_layers: continue
    if e.dxftype() == 'LWPOLYLINE':
        pts = [(p[0], p[1]) for p in e.get_points('xy')]
        if not pts or max(p[0] for p in pts) > 1750: continue
        if e.dxf.get('const_width', 0.0) >= 0.5 and len(pts) == 2:
            busbars.append((pts[0][0], pts[0][1], pts[1][0], pts[1][1], e.dxf.layer))
        else:
            segs = [(pts[i], pts[i+1]) for i in range(len(pts)-1)]
            wire_ents.append((e.dxf.handle, e.dxf.layer, segs))
            for p1, p2 in segs: raw_segs.append((p1[0], p1[1], p2[0], p2[1], e.dxf.layer))
    elif e.dxftype() == 'LINE':
        p1, p2 = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if max(p1[0], p2[0]) <= 1750:
            wire_ents.append((e.dxf.handle, e.dxf.layer, [(p1, p2)]))
            raw_segs.append((p1[0], p1[1], p2[0], p2[1], e.dxf.layer))
    elif e.dxftype() == 'ARC':
        cx, cy, r = e.dxf.center.x, e.dxf.center.y, e.dxf.radius
        if cx <= 1750:
            raw_segs.append((cx-r, cy, cx+r, cy, e.dxf.layer))

# Inspect ALL 197 arrows & see which have a nearby # vs which wires have # > 10mm away
arrows = []
for e in msp:
    if e.dxf.layer == 'MUI_TEN' and e.dxftype() == 'SOLID':
        cx, cy, ori, col = solid_info(e)
        if cx < 1750:
            arrows.append(dict(handle=e.dxf.handle, cx=cx, cy=cy, ori=ori, col=col))

# Also inspect ALL KQTT.dxf sheet entity mapping: does every left-side TEXT in SDNL match 6 TEXTs in KQTT by (layer, exact rel_pos)?
doc_kqtt = ezdxf.readfile(r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\KichBanCheDo_NA2030\KQTT.dxf')
kqtt_frames = []
for e in doc_kqtt.modelspace():
    if e.dxf.layer == 'TIEU_DE' and e.dxftype() == 'LWPOLYLINE':
        pts = list(e.get_points('xy'))
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if 1500 < max(xs)-min(xs) < 1620:
            kqtt_frames.append((min(xs), min(ys)))
kqtt_frames.sort(key=lambda t: (-t[1], t[0]))

sdnl_fx0, sdnl_fy0 = 60.0, 95.0
sdnl_texts = []
for e in msp:
    if e.dxftype() == 'TEXT' and get_pos(e)[0] < 1750 and e.dxf.layer in ('TEXT_INFO', 'TEXT_SUBSTATION', 'PHU_TAI', 'NGUON_PHAT', 'DAY_DAN'):
        x, y = get_pos(e)
        sdnl_texts.append((e.dxf.handle, e.dxf.layer, round(x - sdnl_fx0, 2), round(y - sdnl_fy0, 2), e.dxf.text))

kqtt_by_sheet = [[] for _ in range(6)]
for e in doc_kqtt.modelspace():
    if e.dxftype() == 'TEXT' and e.dxf.layer in ('TEXT_INFO', 'TEXT_SUBSTATION', 'PHU_TAI', 'NGUON_PHAT', 'DAY_DAN'):
        x, y = get_pos(e)
        # find containing frame
        for idx, (fx0, fy0) in enumerate(kqtt_frames):
            if fx0 - 100 <= x <= fx0 + 1650 and fy0 - 10 <= y <= fy0 + 1105:
                kqtt_by_sheet[idx].append((e.dxf.handle, e.dxf.layer, round(x - fx0, 2), round(y - fy0, 2), e.dxf.text))
                break

print("SDNL text count:", len(sdnl_texts))
for idx in range(6):
    # verify 1-to-1 match by (layer, rel_x, rel_y) within 0.15mm!
    k_map = {(lay, rx, ry): h for h, lay, rx, ry, txt in kqtt_by_sheet[idx]}
    matched = 0
    for h, lay, rx, ry, txt in sdnl_texts:
        if (lay, rx, ry) in k_map:
            matched += 1
    print(f"Sheet {idx+1}: {len(kqtt_by_sheet[idx])} texts, exact rel_pos match={matched}/{len(sdnl_texts)}")

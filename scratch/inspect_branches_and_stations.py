import ezdxf, math
from collections import defaultdict, deque

doc_sdnl = ezdxf.readfile(r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf')
msp = doc_sdnl.modelspace()

def get_text_pos(e):
    x, y = e.dxf.insert.x, e.dxf.insert.y
    if e.dxf.halign != 0 or e.dxf.valign != 0:
        ap = e.dxf.get('align_point', None)
        if ap and (ap.x != 0 or ap.y != 0):
            x, y = ap.x, ap.y
    return x, y

# 1. Inspect busbars & @bus texts on left grid (x < 1750)
wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
# Find thick LWPOLYLINEs (constant_width > 0) = busbars!
busbars = []
wires = []
for e in msp:
    if e.dxf.layer not in wire_layers:
        continue
    if e.dxftype() == 'LWPOLYLINE':
        pts = [(p[0], p[1]) for p in e.get_points('xy')]
        if not pts or max(p[0] for p in pts) > 1750:
            continue
        cw = e.dxf.get('const_width', 0.0)
        if cw >= 0.5 and len(pts) == 2:
            busbars.append((e.dxf.handle, e.dxf.layer, cw, pts[0], pts[1]))
        else:
            for i in range(len(pts)-1):
                wires.append((pts[i], pts[i+1], e.dxf.layer, e.dxf.handle))
    elif e.dxftype() == 'LINE':
        p1, p2 = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if max(p1[0], p2[0]) <= 1750:
            wires.append((p1, p2, e.dxf.layer, e.dxf.handle))

print(f"Thick busbars (cw>=0.5, 2pts): {len(busbars)}, wire segments: {len(wires)}")
# Also check EXT_LOAD / EXT_GEN buses (@...) that have no thick busbar
at_buses = []
for e in msp:
    if e.dxftype() == 'TEXT' and e.dxf.layer == 'TEXT_INFO' and e.dxf.text.startswith('@'):
        x, y = get_text_pos(e)
        if x < 1750:
            bid = int(e.dxf.text[1:].split('/')[0])
            at_buses.append((bid, e.dxf.text, x, y, e.dxf.handle))

print(f"@bus labels on left: {len(at_buses)}")

# Match each @bus to nearest busbar OR nearest EXT arrow
def pt_seg_dist(px, py, a, b):
    vx, vy = b[0]-a[0], b[1]-a[1]
    l2 = vx*vx + vy*vy
    if l2 == 0:
        return math.hypot(px-a[0], py-a[1]), a
    t = max(0.0, min(1.0, ((px-a[0])*vx + (py-a[1])*vy)/l2))
    proj = (a[0]+t*vx, a[1]+t*vy)
    return math.hypot(px-proj[0], py-proj[1]), proj

unmatched_bus = []
bus_geom = {}
for bid, txt, x, y, h in at_buses:
    best_d, best_b = 1e9, None
    for bh, blay, cw, p1, p2 in busbars:
        # check distance from @ label center/left to busbar endpoints
        d1, _ = pt_seg_dist(x, y, p1, p2)
        if d1 < best_d:
            best_d, best_b = d1, (bh, blay, p1, p2)
    if best_d < 30.0:
        bus_geom[bid] = ('BUSBAR', best_b)
    else:
        unmatched_bus.append((bid, txt, x, y, best_d))

print(f"Matched @buses to thick busbars: {len(bus_geom)}, unmatched (likely EXT boundary): {len(unmatched_bus)}")
for ub in unmatched_bus:
    print("  unmatched:", ub)

# Check station horizontal bands (for load & gen stations with vertical arrows)
arrows = {'PHU_TAI': [], 'NGUON_PHAT': []}
for e in msp:
    if e.dxftype() == 'SOLID' and e.dxf.layer in arrows:
        pts = [e.dxf.vtx0, e.dxf.vtx1, e.dxf.vtx2]
        cx, cy = sum(p.x for p in pts)/3.0, sum(p.y for p in pts)/3.0
        if cx > 1750: continue
        d01 = math.hypot(pts[0].x-pts[1].x, pts[0].y-pts[1].y)
        d12 = math.hypot(pts[1].x-pts[2].x, pts[1].y-pts[2].y)
        d02 = math.hypot(pts[0].x-pts[2].x, pts[0].y-pts[2].y)
        if d01 <= d12 and d01 <= d02: apex, b1, b2 = pts[2], pts[0], pts[1]
        elif d12 <= d01 and d12 <= d02: apex, b1, b2 = pts[0], pts[1], pts[2]
        else: apex, b1, b2 = pts[1], pts[0], pts[2]
        bx, by = (b1.x+b2.x)/2, (b1.y+b2.y)/2
        orient = 'H' if abs(apex.x-bx) >= abs(apex.y-by) else 'V'
        sign = (1 if apex.x>bx else -1) if orient=='H' else (1 if apex.y>by else -1)
        arrows[e.dxf.layer].append(dict(handle=e.dxf.handle, cx=cx, cy=cy, ax=apex.x, ay=apex.y, bx=bx, by=by, orient=orient, sign=sign))

# List all station clusters sorted by Y for alignment analysis
stations = []
sub_texts = [e for e in msp if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_SUBSTATION' and get_text_pos(e)[0]<1750]
pwr_texts = [e for e in msp if e.dxftype()=='TEXT' and e.dxf.layer in ('PHU_TAI','NGUON_PHAT') and get_text_pos(e)[0]<1750]
for pe in pwr_texts:
    px, py = get_text_pos(pe)
    lay = pe.dxf.layer
    arr = min(arrows[lay], key=lambda a: math.hypot(a['cx']-px, a['cy']-py))
    sub = min(sub_texts, key=lambda s: math.hypot(get_text_pos(s)[0]-px, get_text_pos(s)[1]-py))
    sx, sy = get_text_pos(sub)
    stations.append((round(arr['cy'],1), round(arr['cx'],1), arr['orient'], arr['sign'], lay, pe.dxf.text, round(px,1), round(py,1), sub.dxf.text.strip(), round(sx,1), round(sy,1), sub.dxf.height))

print("\n=== ALL STATIONS SORTED BY ARROW Y (to spot misaligned rows) ===")
for st in sorted(stations):
    acy, acx, ori, sgn, lay, ptxt, px, py, stxt, sx, sy, sh = st
    if sh == 5.5:
        print(f"  y_a={acy:6.1f} x_a={acx:6.1f} {ori}{sgn:+d} | pwr=({px:6.1f},{py:6.1f}) {ptxt:16s} | sub=({sx:6.1f},{sy:6.1f}) {stxt}")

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
    orient = 'H' if abs(apex.x-bx) >= abs(apex.y-by) else 'V'
    return cx, cy, orient, e.dxf.color

def pt_seg_d(px, py, x1, y1, x2, y2):
    vx, vy = x2-x1, y2-y1
    l2 = vx*vx+vy*vy
    if l2 == 0: return math.hypot(px-x1, py-y1)
    t = max(0.0, min(1.0, ((px-x1)*vx+(py-y1)*vy)/l2))
    return math.hypot(px-(x1+t*vx), py-(y1+t*vy))

# Collect wires & thick busbars & arrows
wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
busbars = []
polylines = []  # each wire entity (single branch chain or polyline)
arcs = []
for e in msp:
    if e.dxf.layer not in wire_layers:
        continue
    if e.dxftype() == 'LWPOLYLINE':
        pts = [(p[0], p[1]) for p in e.get_points('xy')]
        if not pts or max(p[0] for p in pts) > 1750: continue
        if e.dxf.get('const_width', 0.0) >= 0.5 and len(pts) == 2:
            busbars.append((pts[0][0], pts[0][1], pts[1][0], pts[1][1], e.dxf.layer, e.dxf.handle))
        else:
            segs = [(pts[i], pts[i+1]) for i in range(len(pts)-1)]
            polylines.append((e.dxf.handle, e.dxf.layer, segs))
    elif e.dxftype() == 'LINE':
        p1, p2 = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if max(p1[0], p2[0]) <= 1750:
            polylines.append((e.dxf.handle, e.dxf.layer, [(p1, p2)]))
    elif e.dxftype() == 'ARC':
        cx, cy, r = e.dxf.center.x, e.dxf.center.y, e.dxf.radius
        if cx <= 1750:
            arcs.append((cx, cy, r, e.dxf.layer))

print(f"Busbars={len(busbars)}, wire_entities={len(polylines)}, arcs={len(arcs)}")

# Map @bus labels to busbars
at_buses = {}
for e in msp:
    if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('@'):
        x, y = get_pos(e)
        if x < 1750:
            bid = int(e.dxf.text[1:].split('/')[0])
            at_buses[bid] = (x, y, e.dxf.text)

bus_bar = {}
bar_bus = {}
for bid, (tx, ty, _) in at_buses.items():
    best_i = min(range(len(busbars)), key=lambda i: pt_seg_d(tx, ty, busbars[i][0], busbars[i][1], busbars[i][2], busbars[i][3]))
    d = pt_seg_d(tx, ty, busbars[best_i][0], busbars[best_i][1], busbars[best_i][2], busbars[best_i][3])
    if d < 35.0:
        bus_bar[bid] = best_i
        bar_bus[best_i] = bid

print(f"Busbars mapped to @bus: {len(bus_bar)}/{len(busbars)}")
unmapped_bars = [i for i in range(len(busbars)) if i not in bar_bus]
for ui in unmapped_bars:
    print("  unmapped bar:", busbars[ui])

# Check arrows: map each MUI_TEN line arrow to nearest wire segment!
arrows = []
for e in msp:
    if e.dxf.layer == 'MUI_TEN' and e.dxftype() == 'SOLID':
        cx, cy, ori, col = solid_info(e)
        if cx < 1750:
            arrows.append(dict(handle=e.dxf.handle, cx=cx, cy=cy, ori=ori, col=col))

# Map each arrow to exact wire entity
arrow_to_poly = {}
for ai, a in enumerate(arrows):
    if a['col'] == 6: continue
    best = None
    for pi, (ph, play, segs) in enumerate(polylines):
        for p1, p2 in segs:
            d = pt_seg_d(a['cx'], a['cy'], p1[0], p1[1], p2[0], p2[1])
            if best is None or d < best[0]:
                best = (d, pi)
    if best and best[0] < 1.5:
        arrow_to_poly[ai] = best[1]

print(f"Non-MBA arrows: {sum(1 for a in arrows if a['col']!=6)}, mapped to wire entity: {len(arrow_to_poly)}")

# Also check: how many # hashes are transformer vs line?
hashes = []
for e in msp:
    if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('#'):
        x, y = get_pos(e)
        if x < 1750:
            hashes.append(dict(handle=e.dxf.handle, x=x, y=y, rot=e.dxf.rotation, txt=e.dxf.text))

print(f"Total # labels: {len(hashes)}")
# Check which # labels sit near a wire with NO arrow OR sit > 8mm from ANY same-orientation arrow!
# Wait: inspect why #37117-38102 had d=66.1 and #37114-38101 had d=37.4 earlier!
for h in hashes:
    if any(k in h['txt'] for k in ('37117-38102', '37114-38101', '37204-37203', '75211-37202', '37105-37166', '37105-37172', '37147-37148', '37107-37171', '37187-37184', '39501-37511')):
        near_a = sorted([(round(math.hypot(h['x']-a['cx'], h['y']-a['cy']),1), a['ori'], a['col'], round(a['cx'],1), round(a['cy'],1), a['handle']) for a in arrows])[:3]
        print(f"  INSPECT {h['txt']:28s} pos=({h['x']:6.1f},{h['y']:6.1f}) r={h['rot']:3.0f} -> top3 arrows: {near_a}")

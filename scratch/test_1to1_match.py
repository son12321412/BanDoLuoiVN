import ezdxf, math
from collections import defaultdict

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
    return dict(handle=e.dxf.handle, cx=cx, cy=cy, ori=ori, color=e.dxf.color)

def pt_seg_d(px, py, x1, y1, x2, y2):
    vx, vy = x2-x1, y2-y1
    l2 = vx*vx+vy*vy
    if l2 == 0: return math.hypot(px-x1, py-y1)
    t = max(0.0, min(1.0, ((px-x1)*vx+(py-y1)*vy)/l2))
    return math.hypot(px-(x1+t*vx), py-(y1+t*vy))

wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
wire_ents = []
for e in msp:
    if e.dxf.layer not in wire_layers: continue
    if e.dxftype() == 'LWPOLYLINE':
        pts = [(p[0], p[1]) for p in e.get_points('xy')]
        if not pts or max(p[0] for p in pts) > 1750: continue
        if e.dxf.get('const_width', 0.0) >= 0.5 and len(pts) == 2: continue
        segs = [(pts[i], pts[i+1]) for i in range(len(pts)-1)]
        wire_ents.append((e.dxf.handle, e.dxf.layer, segs))
    elif e.dxftype() == 'LINE':
        p1, p2 = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if max(p1[0], p2[0]) <= 1750:
            wire_ents.append((e.dxf.handle, e.dxf.layer, [(p1, p2)]))

def poly_dist(px, py, segs):
    return min(pt_seg_d(px, py, p1[0], p1[1], p2[0], p2[1]) for p1, p2 in segs)

arrows = []
for e in msp:
    if e.dxf.layer == 'MUI_TEN' and e.dxftype() == 'SOLID':
        a = solid_info(e)
        if a['cx'] < 1750 and a['color'] != 6:
            a['wi'] = min(range(len(wire_ents)), key=lambda i: poly_dist(a['cx'], a['cy'], wire_ents[i][2]))
            a['wlayer'] = wire_ents[a['wi']][1]
            arrows.append(a)

hashes = []
for e in msp:
    if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('#'):
        x, y = get_pos(e)
        if x < 1750:
            parts = e.dxf.text[1:].split('/')
            if '.' in parts[2]: continue
            u, v = int(parts[0].split('-')[0]), int(parts[0].split('-')[1])
            hashes.append(dict(handle=e.dxf.handle, x=x, y=y, rot=e.dxf.rotation, txt=e.dxf.text, u=u, v=v))

def bus_tier(b):
    d3 = (abs(b) // 100) % 10
    if d3 in (5, 6): return 500
    if d3 in (2, 4): return 220
    return 110

def arrow_tier(a):
    if a['color'] == 3 or '500' in a['wlayer']: return 500
    if a['color'] == 1 or '220' in a['wlayer']: return 220
    return 110

# Build candidate (cost, hi, ai) pairs where arrow matches same voltage tier + same orientation + on close/same wire!
pairs = []
for hi, h in enumerate(hashes):
    ori = 'H' if abs(h['rot']) < 45 else 'V'
    ht = bus_tier(h['u'])
    # wires touching within 10mm of #
    near_ws = {i: poly_dist(h['x'], h['y'], wire_ents[i][2]) for i in range(len(wire_ents))}
    for ai, a in enumerate(arrows):
        if a['ori'] != ori: continue
        if arrow_tier(a) != ht: continue
        d = math.hypot(a['cx'] - h['x'], a['cy'] - h['y'])
        if d > 55.0: continue
        dw = near_ws[a['wi']]
        # huge preference if arrow sits on the exact wire adjacent to # (dw < 9mm)
        cost = d + (0 if dw < 9.0 else 40.0 + dw)
        pairs.append((cost, hi, ai, d, dw))

pairs.sort()
used_h = set()
used_a = set()
assign = {}
for cost, hi, ai, d, dw in pairs:
    if hi in used_h or ai in used_a:
        continue
    used_h.add(hi)
    used_a.add(ai)
    assign[hi] = (ai, d, dw)

print(f"Line # labels: {len(hashes)}, 1-to-1 matched: {len(assign)}, unmatched (EXT without MUI_TEN): {len(hashes)-len(assign)}")
for hi, h in enumerate(hashes):
    if hi not in assign:
        print("  UNMATCHED:", h['txt'], round(h['x'],1), round(h['y'],1))
print("\nMatches with d > 12mm:")
for hi, (ai, d, dw) in sorted(assign.items(), key=lambda kv: -kv[1][1]):
    if d > 12.0:
        h = hashes[hi]; a = arrows[ai]
        print(f"  d={d:5.1f} dw={dw:4.1f} {a['ori']} {h['txt']:26s} #({h['x']:6.1f},{h['y']:6.1f}) -> arrow({a['cx']:6.1f},{a['cy']:6.1f})")

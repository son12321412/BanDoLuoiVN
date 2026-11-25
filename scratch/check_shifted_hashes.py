import ezdxf, math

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

# Wires (excluding thick busbars)
wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
wire_segs = []
for e in msp:
    if e.dxf.layer not in wire_layers: continue
    if e.dxftype() == 'LWPOLYLINE':
        pts = [(p[0], p[1]) for p in e.get_points('xy')]
        if not pts or max(p[0] for p in pts) > 1750: continue
        if e.dxf.get('const_width', 0.0) >= 0.5 and len(pts) == 2: continue
        for i in range(len(pts)-1):
            wire_segs.append((e.dxf.handle, e.dxf.layer, pts[i], pts[i+1]))
    elif e.dxftype() == 'LINE':
        p1, p2 = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if max(p1[0], p2[0]) <= 1750:
            wire_segs.append((e.dxf.handle, e.dxf.layer, p1, p2))

arrows = []
for e in msp:
    if e.dxf.layer == 'MUI_TEN' and e.dxftype() == 'SOLID':
        cx, cy, ori, col = solid_info(e)
        if cx < 1750:
            # Find which wire segment this arrow sits on
            best_s = None
            if col != 6:
                best_s = min(wire_segs, key=lambda s: pt_seg_d(cx, cy, s[2][0], s[2][1], s[3][0], s[3][1]))
            arrows.append(dict(handle=e.dxf.handle, cx=cx, cy=cy, ori=ori, col=col, seg=best_s))

# Find nearest arrow(s) for all # texts that are NOT transformer arrows
hashes = []
for e in msp:
    if e.dxftype() == 'TEXT' and e.dxf.layer == 'TEXT_INFO' and e.dxf.text.startswith('#'):
        x, y = get_pos(e)
        if x < 1750:
            hashes.append((e.dxf.handle, x, y, e.dxf.rotation, e.dxf.text))

print("=== NON-MBA # LABELS WHERE d > 8.0 FROM NEAREST SAME-ORIENTATION LINE ARROW ===")
non_mba_far = []
mba_cnt = 0
for h, x, y, rot, txt in hashes:
    ori = 'H' if abs(rot) < 45 else 'V'
    # Check if close to an MBA arrow
    mba_cands = [a for a in arrows if a['col'] == 6]
    near_mba = min(mba_cands, key=lambda a: math.hypot(x-a['cx'], y-a['cy']))
    if math.hypot(x-near_mba['cx'], y-near_mba['cy']) < 12.0 or (len(txt[1:].split('/'))>=3 and '.' in txt[1:].split('/')[2]):
        mba_cnt += 1
        continue
    cands = [a for a in arrows if a['col'] != 6 and a['ori'] == ori]
    best = min(cands, key=lambda a: math.hypot(x-a['cx'], y-a['cy']))
    d = math.hypot(x-best['cx'], y-best['cy'])
    if d > 8.0 or (ori == 'H' and abs(x - best['cx']) > 3.5):
        non_mba_far.append((d, ori, x, y, best['cx'], best['cy'], best['handle'], txt))

print(f"MBA # count ~ {mba_cnt}; non-MBA off-center/far count: {len(non_mba_far)}")
for d, ori, x, y, ax, ay, ah, txt in sorted(non_mba_far, reverse=True):
    print(f"  {ori} d={d:5.1f} dx={x-ax:+5.1f} dy={y-ay:+5.1f} text=({x:6.1f},{y:6.1f}) arrow=({ax:6.1f},{ay:6.1f}) {txt}")

# Check ALL arrows that currently have NO # text within 8mm!
unused = []
for a in arrows:
    if a['col'] == 6: continue
    near_h = min(hashes, key=lambda h: math.hypot(h[1]-a['cx'], h[2]-a['cy']))
    d = math.hypot(near_h[1]-a['cx'], near_h[2]-a['cy'])
    if d > 10.0:
        unused.append((d, a['ori'], a['col'], a['cx'], a['cy'], near_h[4]))
print(f"\nNon-MBA arrows with no # within 10mm: {len(unused)}")
for item in sorted(unused, reverse=True):
    print(" ", item)

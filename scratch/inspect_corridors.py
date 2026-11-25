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

# Check EVERY wire segment carrying an arrow, and find # labels near that wire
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
        cx, cy, ori, col = solid_info(e)
        if cx < 1750 and col != 6:
            wi = min(range(len(wire_ents)), key=lambda i: poly_dist(cx, cy, wire_ents[i][2]))
            arrows.append(dict(handle=e.dxf.handle, cx=cx, cy=cy, ori=ori, col=col, wi=wi))

hashes = []
for e in msp:
    if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('#'):
        x, y = get_pos(e)
        if x < 1750:
            parts = e.dxf.text[1:].split('/')
            if '.' in parts[2]: continue
            # Also find closest wire_ent of matching color?
            hashes.append(dict(handle=e.dxf.handle, x=x, y=y, rot=e.dxf.rotation, txt=e.dxf.text))

# For each # text, find candidate arrows ON THE SAME wire_ent (`wire_ents[wi]` within 8mm of `#`) vs overall closest same-ori arrow!
print("=== # TEXTS WHERE SAME-WIRE ARROW DIFFERS FROM NEAREST ARROW OR > 8mm ===")
for h in hashes:
    ori = 'H' if abs(h['rot']) < 45 else 'V'
    # find wire_ents within 9mm of text
    near_ws = [i for i, (_, _, segs) in enumerate(wire_ents) if poly_dist(h['x'], h['y'], segs) < 9.0]
    same_wire_arrows = [a for a in arrows if a['wi'] in near_ws and a['ori'] == ori]
    any_ori_arrows = [a for a in arrows if a['ori'] == ori]
    best_all = min(any_ori_arrows, key=lambda a: math.hypot(a['cx']-h['x'], a['cy']-h['y']))
    best_same = min(same_wire_arrows, key=lambda a: math.hypot(a['cx']-h['x'], a['cy']-h['y'])) if same_wire_arrows else None
    d_all = math.hypot(best_all['cx']-h['x'], best_all['cy']-h['y'])
    if best_same:
        d_same = math.hypot(best_same['cx']-h['x'], best_same['cy']-h['y'])
        if d_same > 9.0 or best_same['handle'] != best_all['handle']:
            print(f"  {ori} {h['txt']:26s} #({h['x']:6.1f},{h['y']:6.1f}) | same_wire_a=({best_same['cx']:6.1f},{best_same['cy']:6.1f}) d={d_same:4.1f} | near_a=({best_all['cx']:6.1f},{best_all['cy']:6.1f}) d={d_all:4.1f}")
    else:
        print(f"  {ori} {h['txt']:26s} #({h['x']:6.1f},{h['y']:6.1f}) | NO_SAME_WIRE_ARROW | near_a=({best_all['cx']:6.1f},{best_all['cy']:6.1f}) d={d_all:4.1f}")

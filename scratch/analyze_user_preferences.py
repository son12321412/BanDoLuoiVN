import ezdxf, json, math
from pathlib import Path

user_dxf = r'C:\Users\haunt\.gemini\antigravity\brain\abd86bd7-0a48-491c-ab3c-fccb7a37309a\.user_uploaded\media_1795416172891_28332cf8.dxf'
du = ezdxf.readfile(user_dxf)
msp = du.modelspace()

def get_pos(e):
    x, y = e.dxf.insert.x, e.dxf.insert.y
    if e.dxf.halign != 0 or e.dxf.valign != 0:
        ap = e.dxf.get('align_point', None)
        if ap and (ap.x != 0 or ap.y != 0):
            x, y = ap.x, ap.y
    return x, y

def pt_seg_d(px, py, p1, p2):
    vx, vy = p2[0]-p1[0], p2[1]-p1[1]
    l2 = vx*vx+vy*vy
    if l2==0: return math.hypot(px-p1[0], py-p1[1])
    t = max(0.0, min(1.0, ((px-p1[0])*vx+(py-p1[1])*vy)/l2))
    return math.hypot(px-(p1[0]+t*vx), py-(p1[1]+t*vy))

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
    return dict(handle=e.dxf.handle, cx=cx, cy=cy, ori=ori, color=e.dxf.color, layer=e.dxf.layer)

# Gather busbars, wires, arrows
wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
busbars, wires = [], []
arrows_mui = []
for e in msp:
    if e.dxftype() == 'LWPOLYLINE' and e.dxf.layer in wire_layers:
        pts = [(p[0], p[1]) for p in e.get_points('xy')]
        if not pts or max(p[0] for p in pts) > 1750: continue
        if e.dxf.get('const_width', 0.0) >= 0.5 and len(pts) == 2:
            busbars.append((e.dxf.handle, e.dxf.layer, pts[0], pts[1]))
        else:
            for i in range(len(pts)-1): wires.append((pts[i], pts[i+1], e.dxf.layer))
    elif e.dxftype() == 'LINE' and e.dxf.layer in wire_layers:
        p1, p2 = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if max(p1[0], p2[0]) <= 1750: wires.append((p1, p2, e.dxf.layer))
    elif e.dxftype() == 'SOLID' and e.dxf.layer == 'MUI_TEN':
        a = solid_info(e)
        if a['cx'] < 1750: arrows_mui.append(a)

# 1. Exact offsets of @bus voltage labels relative to their busbar!
print("=== @BUS VOLTAGE EXACT GEOMETRY VS BUSBAR ===")
offsets_hr, offsets_hl, offsets_v = [], [], []
for e in msp:
    if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('@'):
        x, y = get_pos(e)
        if x > 1750: continue
        bb = min(busbars, key=lambda b: pt_seg_d(x, y, b[2], b[3]))
        d = pt_seg_d(x, y, bb[2], bb[3])
        p1, p2 = bb[2], bb[3]
        if abs(p1[1]-p2[1]) < 0.5:  # horizontal busbar
            lx, rx, by = min(p1[0], p2[0]), max(p1[0], p2[0]), p1[1]
            if abs(x - rx) <= abs(x - lx):
                offsets_hr.append((round(x-rx,1), round(y-by,1), e.dxf.halign, e.dxf.valign, round(e.dxf.rotation,1), e.dxf.text))
            else:
                offsets_hl.append((round(x-lx,1), round(y-by,1), e.dxf.halign, e.dxf.valign, round(e.dxf.rotation,1), e.dxf.text))
        else:
            tx, ty, by = p1[0], max(p1[1], p2[1]), min(p1[1], p2[1])
            offsets_v.append((round(x-tx,1), round(y-ty,1), round(y-by,1), e.dxf.halign, e.dxf.valign, round(e.dxf.rotation,1), e.dxf.text))

print(f"H-busbar Right-side ({len(offsets_hr)}): dx range=[{min(o[0] for o in offsets_hr)}, {max(o[0] for o in offsets_hr)}], dy range=[{min(o[1] for o in offsets_hr)}, {max(o[1] for o in offsets_hr)}]")
print("  dy != 0 examples:", [o for o in offsets_hr if abs(o[1]) > 0.5 or o[0] > 5.0][:15])
print(f"H-busbar Left-side ({len(offsets_hl)}):", offsets_hl)
print(f"V-busbar ({len(offsets_v)}):", offsets_v)

# 2. Look closely at # branch placements and DAY_DAN placements that the user manually moved!
rel = json.loads(Path(r'c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\polish_edits_rel.json').read_text(encoding='utf-8'))
rel_by_h = {r['sdnl_handle']: r for r in rel}

print("\n=== USER MOVED # BRANCHES: CHECK RELATION TO NEAREST WIRE & ARROW ===")
for e in msp:
    if e.dxftype()!='TEXT': continue
    h = e.dxf.handle
    if h not in rel_by_h: continue
    x, y = get_pos(e)
    r = rel_by_h[h]
    px, py = 60.0 + r['new_rx'], 95.0 + r['new_ry']
    d = math.hypot(x-px, y-py)
    if d > 1.0 and e.dxf.layer == 'TEXT_INFO' and e.dxf.text.startswith('#'):
        near_a = min(arrows_mui, key=lambda a: math.hypot(a['cx']-x, a['cy']-y))
        near_w = min(wires, key=lambda w: pt_seg_d(x, y, w[0], w[1]))
        dw = pt_seg_d(x, y, near_w[0], near_w[1])
        da = math.hypot(x-near_a['cx'], y-near_a['cy'])
        print(f"  {e.dxf.text:28s} prev=({px:6.1f},{py:6.1f},r={r['rot']:.0f}) -> user=({x:6.1f},{y:6.1f},r={e.dxf.rotation:.0f}) | near_a=({near_a['cx']:6.1f},{near_a['cy']:6.1f},da={da:4.1f},dx={x-near_a['cx']:+5.1f},dy={y-near_a['cy']:+5.1f}) | dw={dw:4.1f}")

print("\n=== USER MOVED DAY_DAN: CHECK RELATION TO WIRE & # TEXT ===")
# collect all final # texts
user_hashes = []
for e in msp:
    if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('#') and get_pos(e)[0]<1750:
        hx, hy = get_pos(e)
        user_hashes.append((hx, hy, e.dxf.text, e.dxf.rotation))

for e in msp:
    if e.dxftype()!='TEXT' or e.dxf.layer != 'DAY_DAN': continue
    h = e.dxf.handle
    if h not in rel_by_h: continue
    x, y = get_pos(e)
    r = rel_by_h[h]
    px, py = 60.0 + r['new_rx'], 95.0 + r['new_ry']
    d = math.hypot(x-px, y-py)
    if d > 1.0:
        near_h = min(user_hashes, key=lambda ht: math.hypot(ht[0]-x, ht[1]-y))
        near_w = min(wires, key=lambda w: pt_seg_d(x, y, w[0], w[1]))
        dw = pt_seg_d(x, y, near_w[0], near_w[1])
        print(f"  {e.dxf.text:24s} prev=({px:6.1f},{py:6.1f},r={r['rot']:.0f}) -> user=({x:6.1f},{y:6.1f},r={e.dxf.rotation:.0f}) | dy_to_wire={dw:4.1f} | near#({near_h[0]:6.1f},{near_h[1]:6.1f},dx={x-near_h[0]:+5.1f},dy={y-near_h[1]:+5.1f})")

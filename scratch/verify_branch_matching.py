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

wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
busbars = []
segs = []
for e in msp:
    if e.dxf.layer not in wire_layers: continue
    if e.dxftype() == 'LWPOLYLINE':
        pts = [(p[0], p[1]) for p in e.get_points('xy')]
        if not pts or max(p[0] for p in pts) > 1750: continue
        if e.dxf.get('const_width', 0.0) >= 0.5 and len(pts) == 2:
            busbars.append((pts[0][0], pts[0][1], pts[1][0], pts[1][1], e.dxf.layer))
        else:
            for i in range(len(pts)-1):
                segs.append((pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], e.dxf.layer))
    elif e.dxftype() == 'LINE':
        x1,y1,x2,y2 = e.dxf.start.x, e.dxf.start.y, e.dxf.end.x, e.dxf.end.y
        if max(x1,x2) <= 1750:
            segs.append((x1,y1,x2,y2,e.dxf.layer))
    elif e.dxftype() == 'ARC':
        cx, cy, r = e.dxf.center.x, e.dxf.center.y, e.dxf.radius
        if cx <= 1750:
            segs.append((cx-r, cy, cx+r, cy, e.dxf.layer))

# Map @bus -> busbar index
at_buses = {}
for e in msp:
    if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('@'):
        x, y = get_pos(e)
        if x < 1750:
            bid = int(e.dxf.text[1:].split('/')[0])
            at_buses[bid] = (x, y)

bar_bus = {}
for bid, (tx, ty) in at_buses.items():
    best_i = min(range(len(busbars)), key=lambda i: pt_seg_d(tx, ty, busbars[i][0], busbars[i][1], busbars[i][2], busbars[i][3]))
    if pt_seg_d(tx, ty, busbars[best_i][0], busbars[best_i][1], busbars[best_i][2], busbars[best_i][3]) < 35.0:
        bar_bus[best_i] = bid

# Collect EXT nodes (~ / & whose bus_id is NOT in bar_bus.values())
local_bids = set(bar_bus.values())
for e in msp:
    if e.dxftype()=='TEXT' and e.dxf.layer in ('PHU_TAI','NGUON_PHAT'):
        x, y = get_pos(e)
        if x < 1750 and (e.dxf.text.startswith('~') or e.dxf.text.startswith('&')):
            bid = int(e.dxf.text[1:].split('/')[0])
            if bid not in local_bids:
                # find nearest wire endpoint within 60mm
                best_p, best_d = None, 1e9
                for x1,y1,x2,y2,lay in segs:
                    for px, py in ((x1,y1),(x2,y2)):
                        d = math.hypot(px-x, py-y)
                        if d < best_d: best_d, best_p = d, (px, py, lay)
                if best_p and best_d < 80.0:
                    idx = len(busbars)
                    busbars.append((best_p[0]-1, best_p[1]-1, best_p[0]+1, best_p[1]+1, best_p[2]))
                    bar_bus[idx] = bid
                    local_bids.add(bid)

# Split segments at endpoints on same layer
def tier(lay):
    if '500' in lay: return 500
    if '220' in lay: return 220
    return 110

eps_by_t = defaultdict(list)
for x1,y1,x2,y2,lay in segs:
    eps_by_t[tier(lay)].append((x1,y1))
    eps_by_t[tier(lay)].append((x2,y2))

def pt_on_seg(px, py, x1, y1, x2, y2, tol=0.6):
    return pt_seg_d(px, py, x1, y1, x2, y2) < tol

subsegs = []
for x1,y1,x2,y2,lay in segs:
    L2 = (x2-x1)**2 + (y2-y1)**2
    if L2 < 1e-4: continue
    t = tier(lay)
    pts = [(x1,y1), (x2,y2)]
    for px,py in eps_by_t[t]:
        if pt_on_seg(px, py, x1, y1, x2, y2, tol=0.5):
            pts.append((px,py))
    dx, dy = x2-x1, y2-y1
    pts.sort(key=lambda p: ((p[0]-x1)*dx + (p[1]-y1)*dy)/L2)
    dedup = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0]-dedup[-1][0], p[1]-dedup[-1][1]) > 0.4:
            dedup.append(p)
    for j in range(len(dedup)-1):
        subsegs.append((dedup[j][0], dedup[j][1], dedup[j+1][0], dedup[j+1][1], t))

# Cluster endpoints within 0.8mm into graph nodes
nodes = []
def get_node(x, y):
    for i, (nx, ny) in enumerate(nodes):
        if math.hypot(x-nx, y-ny) < 0.8:
            return i
    nodes.append((x, y))
    return len(nodes)-1

adj = defaultdict(list)
for si, (x1,y1,x2,y2,t) in enumerate(subsegs):
    u = get_node(x1,y1)
    v = get_node(x2,y2)
    if u != v:
        adj[u].append((v, si))
        adj[v].append((u, si))

node_bus = defaultdict(set)
for ni, (nx, ny) in enumerate(nodes):
    for bi, (bx1,by1,bx2,by2,blay) in enumerate(busbars):
        if pt_seg_d(nx, ny, bx1, by1, bx2, by2) < 1.2:
            if bi in bar_bus:
                node_bus[ni].add(bar_bus[bi])

# Map arrows to subsegs
arrows = []
for e in msp:
    if e.dxf.layer == 'MUI_TEN' and e.dxftype() == 'SOLID':
        cx, cy, ori, col = solid_info(e)
        if cx < 1750:
            arrows.append(dict(handle=e.dxf.handle, cx=cx, cy=cy, ori=ori, col=col))

seg_arrows = defaultdict(list)
for ai, a in enumerate(arrows):
    if a['col'] == 6: continue
    best_si = min(range(len(subsegs)), key=lambda si: pt_seg_d(a['cx'], a['cy'], subsegs[si][0], subsegs[si][1], subsegs[si][2], subsegs[si][3]))
    if pt_seg_d(a['cx'], a['cy'], subsegs[best_si][0], subsegs[best_si][1], subsegs[best_si][2], subsegs[best_si][3]) < 1.2:
        seg_arrows[best_si].append(ai)

# For each # text, find path between u and v
hashes = [e for e in msp if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('#') and get_pos(e)[0]<1750]
issues = []
all_matched = []
for e in hashes:
    txt = e.dxf.text
    hx, hy = get_pos(e)
    parts = txt[1:].split('/')
    u, v = map(int, parts[0].split('-'))
    if '.' in parts[2]:
        continue  # MBA
    us = [ni for ni, bs in node_bus.items() if u in bs]
    vs = set(ni for ni, bs in node_bus.items() if v in bs)
    if not us or not vs:
        issues.append((txt, f"EXT/missing node u={len(us)} v={len(vs)}"))
        continue
    # Find ALL arrows reachable strictly between u and v without traversing any intermediate bus
    q = deque(us)
    seen = set(us)
    valid_arrows = set()
    # Wait: a 3-way T-junction goes to 2 different buses; so find edge-disjoint or shortest paths between u and v!
    # Run BFS from EACH start node u_i separately (since separate parallel wires leave different points of busbar u!)
    for u_i in us:
        q = deque([u_i])
        prev = {u_i: None}
        found = None
        while q and found is None:
            cur = q.popleft()
            for nbr, si in adj[cur]:
                if nbr in prev: continue
                bs = node_bus.get(nbr, set())
                if bs and u not in bs and v not in bs: continue
                prev[nbr] = (cur, si)
                if v in bs:
                    found = nbr
                    break
                q.append(nbr)
        if found is not None:
            cur = found
            while prev[cur] is not None:
                p, si = prev[cur]
                for ai in seg_arrows.get(si, []):
                    valid_arrows.add(ai)
                cur = p
    if not valid_arrows:
        issues.append((txt, "path ok or none, 0 arrows"))
    else:
        # Pick the arrow closest to (hx, hy) ONLY AMONG valid_arrows of (u, v)!
        best_ai = min(valid_arrows, key=lambda ai: math.hypot(arrows[ai]['cx']-hx, arrows[ai]['cy']-hy))
        a = arrows[best_ai]
        d = math.hypot(a['cx']-hx, a['cy']-hy)
        all_matched.append((d, txt, hx, hy, e.dxf.rotation, a))

print(f"Issues remaining: {len(issues)}")
for it in issues:
    print(" ", it)
print(f"Successfully graph-matched to true (u,v) wire arrows: {len(all_matched)}")
need_fix = [(d, txt, hx, hy, rot, a) for d, txt, hx, hy, rot, a in all_matched if (a['ori']=='H' and (hy - a['cy'] <= 0 or abs(hx - a['cx']) > 3.0 or d > 9.0)) or (a['ori']=='V' and (abs(hy - a['cy']) > 3.0 or d > 9.0))]
print(f"Of those, need repositioning (below H-arrow OR off-center/far): {len(need_fix)}")
for d, txt, hx, hy, rot, a in sorted(need_fix, reverse=True):
    print(f"  {a['ori']} d={d:5.1f} dx={hx-a['cx']:+5.1f} dy={hy-a['cy']:+5.1f} #({hx:6.1f},{hy:6.1f}) -> arrow({a['cx']:6.1f},{a['cy']:6.1f}) {txt}")

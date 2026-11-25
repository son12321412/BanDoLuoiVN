import ezdxf, math
from collections import defaultdict, deque

doc = ezdxf.readfile(r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf')
msp = doc.modelspace()

def get_text_pos(e):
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
    return cx, cy, orient, (apex.x, apex.y), (bx, by)

# 1. Inspect the 25+ farthest # texts & their wires around them!
# Collect all wire segments, arcs, circles, busbars, MUI_TEN arrows
wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
busbars = []  # (x1, y1, x2, y2, layer)
segs = []     # (x1, y1, x2, y2, layer)
arcs = []     # (cx, cy, r)
for e in msp:
    if e.dxf.layer not in wire_layers:
        continue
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
            # jumper arc breaks horizontal line [cx-r, cx+r] at y=cy -> add bridge edge
            segs.append((cx-r, cy, cx+r, cy, e.dxf.layer))

# Also map the 3 EXT boundary arrows to virtual nodes
ext_arrows = {}
for e in msp:
    if e.dxftype() == 'SOLID' and e.dxf.layer in ('PHU_TAI', 'NGUON_PHAT'):
        cx, cy, ori, ap, bp = solid_info(e)
        if cx < 1750 and (cx < 140 or (abs(cx-555.4)<5 and abs(cy-867.5)<5)):
            pass

# Build topological graph: snap coordinates to 0.05mm, split any segment if another segment endpoint/T-junction lies on it!
# Wait: T-junctions connect onto busbars AND onto wire midpoints (e.g. T-taps!).
# Let's snap points at 0.1mm resolution and split wire segments at any endpoint of another wire on the SAME voltage layer, NOT across different jumper intersections!
# Wait: at a normal crossing '+', neither segment has an endpoint there! Only T-junctions have an endpoint touching another segment!
def pt_on_seg(px, py, x1, y1, x2, y2, tol=0.25):
    if abs(x1 - x2) < tol:  # vertical seg
        return abs(px - x1) < tol and min(y1, y2) - tol <= py <= max(y1, y2) + tol
    if abs(y1 - y2) < tol:  # horizontal seg
        return abs(py - y1) < tol and min(x1, x2) - tol <= px <= max(x1, x2) + tol
    return False

# Map each @bus to its busbar index
at_texts = [e for e in msp if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('@') and get_text_pos(e)[0]<1750]
bus_to_bar = {}
bar_to_bus = {}
def pt_seg_d(px, py, x1, y1, x2, y2):
    vx, vy = x2-x1, y2-y1
    l2 = vx*vx+vy*vy
    if l2 == 0: return math.hypot(px-x1, py-y1)
    t = max(0.0, min(1.0, ((px-x1)*vx+(py-y1)*vy)/l2))
    return math.hypot(px-(x1+t*vx), py-(y1+t*vy))

for te in at_texts:
    bid = int(te.dxf.text[1:].split('/')[0])
    tx, ty = get_text_pos(te)
    best = min(range(len(busbars)), key=lambda i: pt_seg_d(tx, ty, busbars[i][0], busbars[i][1], busbars[i][2], busbars[i][3]))
    d = pt_seg_d(tx, ty, busbars[best][0], busbars[best][1], busbars[best][2], busbars[best][3])
    if d < 30.0:
        bus_to_bar[bid] = best
        bar_to_bus[best] = bid

# Also map the 3 EXT buses (38201, 38101, 38102) by finding nearest wire endpoint to their label/arrow
for bid, (tx, ty) in [(38201, (101.0, 910.0)), (38101, (101.0, 678.0)), (38102, (555.4, 867.5))]:
    # find wire endpoints near them
    pts_all = [(s[0],s[1]) for s in segs] + [(s[2],s[3]) for s in segs]
    best_p = min(pts_all, key=lambda p: math.hypot(p[0]-tx, p[1]-ty))
    busbars.append((best_p[0]-0.5, best_p[1]-0.5, best_p[0]+0.5, best_p[1]+0.5, 'EXT'))
    idx = len(busbars) - 1
    bus_to_bar[bid] = idx
    bar_to_bus[idx] = bid

# Build connected wire components stopping AT busbars!
# Collect all vertices on non-busbar wires
# Split each segment by any endpoint on it AND stop traversal when hitting a busbar
endpoints = set()
for x1,y1,x2,y2,lay in segs:
    endpoints.add((round(x1,2), round(y1,2), lay))
    endpoints.add((round(x2,2), round(y2,2), lay))

# Also collect MUI_TEN arrows
arrows = []
for e in msp:
    if e.dxf.layer == 'MUI_TEN' and e.dxftype() == 'SOLID':
        cx, cy, ori, ap, bp = solid_info(e)
        if cx < 1750:
            arrows.append(dict(handle=e.dxf.handle, cx=cx, cy=cy, ori=ori, color=e.dxf.color, ap=ap, bp=bp))

# Group segments into subsegments broken at T-junction endpoints (of same layer)
def split_all_segs():
    out = []
    # group endpoints by layer
    eps_by_lay = defaultdict(list)
    for x,y,lay in endpoints:
        eps_by_lay[lay].append((x,y))
    for i, (x1,y1,x2,y2,lay) in enumerate(segs):
        if math.hypot(x2-x1, y2-y1) < 1e-4:
            continue
        pts_on = [(x1,y1), (x2,y2)]
        for px,py in eps_by_lay[lay]:
            if pt_on_seg(px, py, x1, y1, x2, y2, tol=0.15):
                pts_on.append((px,py))
        # deduplicate & sort along line
        dx, dy = x2-x1, y2-y1
        L2 = dx*dx + dy*dy
        pts_on.sort(key=lambda p: ((p[0]-x1)*dx + (p[1]-y1)*dy)/L2)
        dedup = [pts_on[0]]
        for p in pts_on[1:]:
            if math.hypot(p[0]-dedup[-1][0], p[1]-dedup[-1][1]) > 0.15:
                dedup.append(p)
        for j in range(len(dedup)-1):
            out.append((dedup[j][0], dedup[j][1], dedup[j+1][0], dedup[j+1][1], lay))
    return out

subsegs = split_all_segs()

# Build adjacency graph over snapped nodes (round to 0.2mm -> int key)
def node_key(x, y):
    return (int(round(x*5)), int(round(y*5)))

# Node -> set of touching busbars
# A node touches busbar b if it lies on busbars[b]
adj = defaultdict(list)  # node -> list of (nbr_node, seg_idx)
for idx, (x1,y1,x2,y2,lay) in enumerate(subsegs):
    u = node_key(x1,y1)
    v = node_key(x2,y2)
    if u != v:
        adj[u].append((v, idx))
        adj[v].append((u, idx))

node_bus = defaultdict(set)
for n in adj:
    nx, ny = n[0]/5.0, n[1]/5.0
    for bidx, (bx1,by1,bx2,by2,blay) in enumerate(busbars):
        if pt_seg_d(nx, ny, bx1, by1, bx2, by2) < 0.6:
            node_bus[n].add(bar_to_bus[bidx])

# Map each arrow to its subsegment(s)
arrow_on_seg = {}
for ai, a in enumerate(arrows):
    if a['color'] == 6: continue
    best_si = min(range(len(subsegs)), key=lambda si: pt_seg_d(a['cx'], a['cy'], subsegs[si][0], subsegs[si][1], subsegs[si][2], subsegs[si][3]))
    d = pt_seg_d(a['cx'], a['cy'], subsegs[best_si][0], subsegs[best_si][1], subsegs[best_si][2], subsegs[best_si][3])
    if d < 1.0:
        arrow_on_seg[best_si] = arrow_on_seg.get(best_si, []) + [ai]

# For every non-transformer #u-v/... trace shortest path(s) from any node touching bus u to any node touching bus v WITHOUT passing through other buses!
hashes = [e for e in msp if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('#') and get_text_pos(e)[0]<1750]
unmatched_path = []
multi_arrow = []
single_arrow_diff = []

for e in hashes:
    txt = e.dxf.text
    hx, hy = get_text_pos(e)
    parts = txt[1:].split('/')
    u, v = map(int, parts[0].split('-'))
    # skip transformers (different kV or MVA tap like 0.5/0.48)
    if '.' in parts[2] if len(parts)>2 else False:
        continue
    # check voltage tier of u and v
    u_starts = [n for n, bs in node_bus.items() if u in bs]
    v_goals = set(n for n, bs in node_bus.items() if v in bs)
    if not u_starts or not v_goals:
        unmatched_path.append((txt, f"missing endpoints u={len(u_starts)} v={len(v_goals)}"))
        continue
    # BFS stopping at other buses
    q = deque()
    parent = {}
    for s in u_starts:
        q.append(s)
        parent[s] = (None, None)
    found_edges = []
    # Find ALL simple paths? No, find all arrows reachable from u_starts to v_goals through connected wire components (blocking passing through intermediate buses)
    visited = set(u_starts)
    comp_segs = set()
    # Actually BFS stopping BEFORE entering any node belonging to a DIFFERENT bus (not u and not v)
    q2 = deque(u_starts)
    seen = set(u_starts)
    while q2:
        cur = q2.popleft()
        for nbr, si in adj[cur]:
            comp_segs.add(si)
            if nbr in seen: continue
            bs = node_bus.get(nbr, set())
            if v in bs:
                seen.add(nbr)
                continue # reached v!
            if bs and u not in bs:
                continue # another bus blocks
            seen.add(nbr)
            q2.append(nbr)
    # Wait: component may include T-taps to other buses if 3-way T! Instead find path only from u_starts to v_goals
    # Find shortest paths from u_starts to v_goals
    q = deque(u_starts)
    prev = {s: None for s in u_starts}
    reached = None
    while q and reached is None:
        cur = q.popleft()
        for nbr, si in adj[cur]:
            if nbr in prev: continue
            bs = node_bus.get(nbr, set())
            if bs and u not in bs and v not in bs:
                continue
            prev[nbr] = (cur, si)
            if v in bs:
                reached = nbr
                break
            q.append(nbr)
    if reached is None:
        # could be trafo? Check bus base kV difference
        unmatched_path.append((txt, "no path (maybe trafo or jumper?)"))
        continue
    path_segs = []
    cur = reached
    while prev[cur] is not None:
        p, si = prev[cur]
        path_segs.append(si)
        cur = p
    # Wait: if parallel circuit, multiple paths might exist; check arrows on ALL segments of shortest/near-shortest paths or path closest to (hx, hy)
    path_arrows = []
    for si in path_segs:
        for ai in arrow_on_seg.get(si, []):
            path_arrows.append(arrows[ai])
    if not path_arrows:
        unmatched_path.append((txt, f"path found ({len(path_segs)} segs) but 0 arrows on path"))
    else:
        a = min(path_arrows, key=lambda ar: math.hypot(ar['cx']-hx, ar['cy']-hy))
        d = math.hypot(a['cx']-hx, a['cy']-hy)
        if d > 12.0:
            single_arrow_diff.append((d, txt, (hx, hy), (a['cx'], a['cy'], a['ori'])))

print(f"Unmatched / issues: {len(unmatched_path)}")
for item in unmatched_path:
    print(" ", item)
print(f"\nMatched path arrows where # is > 12mm away from its OWN path arrow: {len(single_arrow_diff)}")
for d, txt, hp, ap in sorted(single_arrow_diff, reverse=True):
    print(f"  d={d:5.1f} #pos=({hp[0]:6.1f},{hp[1]:6.1f}) arrow=({ap[0]:6.1f},{ap[1]:6.1f},{ap[2]}) {txt}")

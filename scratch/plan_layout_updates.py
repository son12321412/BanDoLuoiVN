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
    dx, dy = apex.x - bx, apex.y - by
    ori = 'H' if abs(dx) >= abs(dy) else 'V'
    sgn = (1 if dx > 0 else -1) if ori == 'H' else (1 if dy > 0 else -1)
    return dict(handle=e.dxf.handle, layer=e.dxf.layer, color=e.dxf.color, cx=cx, cy=cy, ax=apex.x, ay=apex.y, bx=bx, by=by, ori=ori, sgn=sgn)

def approx_text_wh(text, height, style):
    # Bold slightly wider (~0.72 * h * len), Normal (~0.64 * h * len)
    factor = 0.72 if 'BOLD' in style else 0.64
    w = max(height * 0.8, len(text.strip()) * height * factor)
    return w, height

def rect_for_text(x, y, w, h, rot=0.0, ha=1, va=2):
    # Returns (x1, y1, x2, y2) axis-aligned bounding box
    if abs(rot) < 45:
        rw, rh = w, h
    else:
        rw, rh = h, w
    # ha: 0=left, 1=center, 2=right (for rot=90: ha=1 centered along text length -> y centered)
    if abs(rot) < 45:
        if ha == 0: x1, x2 = x, x + rw
        elif ha == 2: x1, x2 = x - rw, x
        else: x1, x2 = x - rw/2, x + rw/2
        if va == 2: y1, y2 = y - rh/2, y + rh/2
        elif va == 3: y1, y2 = y - rh, y
        else: y1, y2 = y, y + rh
    else:
        # rot == 90
        if ha == 0: y1, y2 = y, y + rh
        elif ha == 2: y1, y2 = y - rh, y
        else: y1, y2 = y - rh/2, y + rh/2
        if va == 2: x1, x2 = x - rw/2, x + rw/2
        else: x1, x2 = x - rw, x
    return (x1, y1, x2, y2)

def rects_overlap(r1, r2, pad=0.4):
    return not (r1[2] + pad <= r2[0] or r2[2] + pad <= r1[0] or r1[3] + pad <= r2[1] or r2[3] + pad <= r1[1])

def seg_hits_rect(x1, y1, x2, y2, r, pad=0.6):
    rx1, ry1, rx2, ry2 = r[0]-pad, r[1]-pad, r[2]+pad, r[3]+pad
    if max(x1, x2) < rx1 or min(x1, x2) > rx2 or max(y1, y2) < ry1 or min(y1, y2) > ry2:
        return False
    # orthogonal segment check
    if abs(x1 - x2) < 0.2:
        return rx1 <= x1 <= rx2 and not (max(y1, y2) < ry1 or min(y1, y2) > ry2)
    if abs(y1 - y2) < 0.2:
        return ry1 <= y1 <= ry2 and not (max(x1, x2) < rx1 or min(x1, x2) > rx2)
    return True

# Collect static wire/busbar/circle obstacles (x < 1750)
wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
obs_segs = []
obs_rects = []
busbars = []
wire_ents = []
for e in msp:
    lay = e.dxf.layer
    if lay in wire_layers or lay in ('PHU_TAI', 'NGUON_PHAT', 'MUI_TEN'):
        if e.dxftype() == 'LWPOLYLINE':
            pts = [(p[0], p[1]) for p in e.get_points('xy')]
            if not pts or max(p[0] for p in pts) > 1750: continue
            cw = e.dxf.get('const_width', 0.0)
            segs = [(pts[i], pts[i+1]) for i in range(len(pts)-1)]
            for p1, p2 in segs:
                obs_segs.append((p1[0], p1[1], p2[0], p2[1], lay, cw))
            if lay in wire_layers:
                if cw >= 0.5 and len(pts) == 2:
                    busbars.append((pts[0][0], pts[0][1], pts[1][0], pts[1][1], lay))
                else:
                    wire_ents.append((e.dxf.handle, lay, segs))
        elif e.dxftype() == 'LINE':
            p1, p2 = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
            if max(p1[0], p2[0]) <= 1750:
                obs_segs.append((p1[0], p1[1], p2[0], p2[1], lay, 0.0))
                if lay in wire_layers:
                    wire_ents.append((e.dxf.handle, lay, [(p1, p2)]))
        elif e.dxftype() == 'CIRCLE':
            cx, cy, r = e.dxf.center.x, e.dxf.center.y, e.dxf.radius
            if cx <= 1750:
                obs_rects.append((cx-r, cy-r, cx+r, cy+r))

mui_arrows = []
load_arrows = []
gen_arrows = []
for e in msp:
    if e.dxftype() == 'SOLID':
        pts = [e.dxf.vtx0, e.dxf.vtx1, e.dxf.vtx2]
        if sum(p.x for p in pts)/3.0 > 1750: continue
        info = solid_info(e)
        obs_rects.append((info['cx']-1.8, info['cy']-1.8, info['cx']+1.8, info['cy']+1.8))
        if info['layer'] == 'MUI_TEN':
            mui_arrows.append(info)
        elif info['layer'] == 'PHU_TAI':
            load_arrows.append(info)
        elif info['layer'] == 'NGUON_PHAT':
            gen_arrows.append(info)

# Fixed @bus and TIEU_DE text rects
for e in msp:
    if e.dxftype() == 'TEXT':
        x, y = get_pos(e)
        if x > 1750: continue
        if e.dxf.layer == 'TIEU_DE' or (e.dxf.layer == 'TEXT_INFO' and e.dxf.text.startswith('@')):
            w, h = approx_text_wh(e.dxf.text, e.dxf.height, e.dxf.style)
            obs_rects.append(rect_for_text(x, y, w, h, e.dxf.rotation, e.dxf.halign, e.dxf.valign))

def pt_seg_d(px, py, x1, y1, x2, y2):
    vx, vy = x2-x1, y2-y1
    l2 = vx*vx+vy*vy
    if l2 == 0: return math.hypot(px-x1, py-y1)
    t = max(0.0, min(1.0, ((px-x1)*vx+(py-y1)*vy)/l2))
    return math.hypot(px-(x1+t*vx), py-(y1+t*vy))

def poly_dist(px, py, segs):
    return min(pt_seg_d(px, py, p1[0], p1[1], p2[0], p2[1]) for p1, p2 in segs)

# Map each arrow to wire_ent
for a in mui_arrows:
    if a['color'] != 6:
        a['wi'] = min(range(len(wire_ents)), key=lambda i: poly_dist(a['cx'], a['cy'], wire_ents[i][2]))
    else:
        a['wi'] = -1

# Inspect all non-MBA # texts: match to same-wire arrow OR check closest same-ori arrow
hashes = [e for e in msp if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('#') and get_pos(e)[0]<1750]
line_arrows = [a for a in mui_arrows if a['color'] != 6]

def collision_score(r, placed_rects, allow_seg=None):
    score = 0
    for pr in obs_rects:
        if rects_overlap(r, pr, pad=0.5):
            score += 100
    for pr in placed_rects:
        if rects_overlap(r, pr, pad=0.6):
            score += 100
    for x1, y1, x2, y2, lay, cw in obs_segs:
        if seg_hits_rect(x1, y1, x2, y2, r, pad=0.4):
            score += 30
    return score

# Test placing H-line # ABOVE its arrow vs collision score
placed_hash = []
above_ok = 0
fallback_needed = []
for e in hashes:
    hx, hy = get_pos(e)
    txt = e.dxf.text
    parts = txt[1:].split('/')
    if '.' in parts[2]: continue  # MBA
    ori = 'H' if abs(e.dxf.rotation) < 45 else 'V'
    # check if wire near # has arrow
    near_ws = [i for i, (_, _, segs) in enumerate(wire_ents) if poly_dist(hx, hy, segs) < 9.0]
    cands = [a for a in line_arrows if a['wi'] in near_ws and a['ori'] == ori]
    if not cands:
        # fallback only if within 16mm of same-ori arrow (e.g. disconnected segment)
        near_a = min([a for a in line_arrows if a['ori'] == ori], key=lambda a: math.hypot(a['cx']-hx, a['cy']-hy))
        if math.hypot(near_a['cx']-hx, near_a['cy']-hy) > 16.0:
            # external tie without MUI_TEN arrow
            continue
        cands = [near_a]
    # Prefer arrow closest to current # position, OR wait: check if ANY candidate is within 45mm (parallel branch)
    a = min(cands, key=lambda ar: math.hypot(ar['cx']-hx, ar['cy']-hy))
    if ori == 'H':
        # Try dy = +5.2 above arrow centered on ax!
        w, h = approx_text_wh(txt, 4.0, 'VN_BOLD')
        r_above = rect_for_text(a['cx'], a['cy'] + 5.2, w, h, 0.0, 1, 2)
        sc = collision_score(r_above, placed_hash)
        if sc == 0:
            above_ok += 1
            placed_hash.append(r_above)
        else:
            # Try slightly tighter/higher y above arrow (+4.4, +5.8, +6.5, or dx shift +-10)
            best = (sc, a['cx'], a['cy']+5.2, r_above)
            for dy_try in (5.2, 4.5, 5.8, 6.4):
                for dx_try in (0.0, -8.0, 8.0, -14.0, 14.0):
                    r_t = rect_for_text(a['cx']+dx_try, a['cy']+dy_try, w, h, 0.0, 1, 2)
                    sc_t = collision_score(r_t, placed_hash) + (abs(dx_try)*0.5)
                    if sc_t < best[0]:
                        best = (sc_t, a['cx']+dx_try, a['cy']+dy_try, r_t)
            placed_hash.append(best[3])
            fallback_needed.append((txt, best[0], round(a['cx'],1), round(a['cy'],1), round(best[1],1), round(best[2],1)))

print(f"H-line # clean directly above (dy=+5.2, score=0): {above_ok}, with wire/neighbor near (fallback searched): {len(fallback_needed)}")
for item in fallback_needed[:25]:
    print(" ", item)

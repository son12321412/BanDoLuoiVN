import ezdxf, math, json
from collections import defaultdict

doc_sdnl = ezdxf.readfile(r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf')
msp = doc_sdnl.modelspace()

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

def approx_wh(text, h, style='VN_BOLD'):
    t = text.strip()
    is_upper = (t == t.upper() and any(c.isalpha() for c in t))
    if 'BOLD' in style:
        factor = 0.84 if is_upper else 0.72
    else:
        factor = 0.64
    return max(h * 0.8, len(t) * h * factor), h

def make_rect(x, y, w, h, rot=0.0, ha=1, va=2):
    if abs(rot) < 45:
        rw, rh = w, h
        if ha == 0: x1, x2 = x, x + rw
        elif ha == 2: x1, x2 = x - rw, x
        else: x1, x2 = x - rw/2, x + rw/2
        if va == 2: y1, y2 = y - rh/2, y + rh/2
        elif va == 3: y1, y2 = y - rh, y
        else: y1, y2 = y, y + rh
    else:
        rw, rh = h, w
        if ha == 0: y1, y2 = y, y + rh
        elif ha == 2: y1, y2 = y - rh, y
        else: y1, y2 = y - rh/2, y + rh/2
        if va == 2: x1, x2 = x - rw/2, x + rw/2
        else: x1, x2 = x - rw, x
    return (x1, y1, x2, y2)

def overlap(r1, r2, pad=0.4):
    return not (r1[2] + pad <= r2[0] or r2[2] + pad <= r1[0] or r1[3] + pad <= r2[1] or r2[3] + pad <= r1[1])

def seg_hits_rect(x1, y1, x2, y2, r, pad=0.4):
    rx1, ry1, rx2, ry2 = r[0]-pad, r[1]-pad, r[2]+pad, r[3]+pad
    if max(x1, x2) < rx1 or min(x1, x2) > rx2 or max(y1, y2) < ry1 or min(y1, y2) > ry2:
        return False
    if abs(x1 - x2) < 0.25:
        return rx1 <= x1 <= rx2 and not (max(y1, y2) < ry1 or min(y1, y2) > ry2)
    if abs(y1 - y2) < 0.25:
        return ry1 <= y1 <= ry2 and not (max(x1, x2) < rx1 or min(x1, x2) > rx2)
    return True

def pt_seg_d(px, py, x1, y1, x2, y2):
    vx, vy = x2-x1, y2-y1
    l2 = vx*vx+vy*vy
    if l2 == 0: return math.hypot(px-x1, py-y1)
    t = max(0.0, min(1.0, ((px-x1)*vx+(py-y1)*vy)/l2))
    return math.hypot(px-(x1+t*vx), py-(y1+t*vy))

def poly_dist(px, py, segs):
    return min(pt_seg_d(px, py, p1[0], p1[1], p2[0], p2[1]) for p1, p2 in segs)

# 1. Static geometry
wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
obs_segs = []
obs_fixed = []
wire_ents = []
arrows_mui, arrows_load, arrows_gen = [], [], []

for e in msp:
    lay = e.dxf.layer
    if e.dxftype() == 'LWPOLYLINE' and (lay in wire_layers or lay in ('PHU_TAI', 'NGUON_PHAT', 'MUI_TEN')):
        pts = [(p[0], p[1]) for p in e.get_points('xy')]
        if not pts or max(p[0] for p in pts) > 1750: continue
        cw = e.dxf.get('const_width', 0.0)
        segs = [(pts[i], pts[i+1]) for i in range(len(pts)-1)]
        for p1, p2 in segs:
            obs_segs.append((p1[0], p1[1], p2[0], p2[1], lay, cw))
        if lay in wire_layers and not (cw >= 0.5 and len(pts) == 2):
            wire_ents.append((e.dxf.handle, lay, segs))
    elif e.dxftype() == 'LINE' and (lay in wire_layers or lay in ('PHU_TAI', 'NGUON_PHAT', 'MUI_TEN')):
        p1, p2 = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if max(p1[0], p2[0]) <= 1750:
            obs_segs.append((p1[0], p1[1], p2[0], p2[1], lay, 0.0))
            if lay in wire_layers:
                wire_ents.append((e.dxf.handle, lay, [(p1, p2)]))
    elif e.dxftype() == 'ARC' and lay in wire_layers:
        cx, cy, r = e.dxf.center.x, e.dxf.center.y, e.dxf.radius
        if cx <= 1750:
            obs_fixed.append((cx-r, cy, cx+r, cy+r))
    elif e.dxftype() == 'CIRCLE':
        cx, cy, r = e.dxf.center.x, e.dxf.center.y, e.dxf.radius
        if cx <= 1750:
            obs_fixed.append((cx-r, cy-r, cx+r, cy+r))
    elif e.dxftype() == 'SOLID':
        pts = [e.dxf.vtx0, e.dxf.vtx1, e.dxf.vtx2]
        if sum(p.x for p in pts)/3.0 > 1750: continue
        a = solid_info(e)
        obs_fixed.append((a['cx']-1.8, a['cy']-1.8, a['cx']+1.8, a['cy']+1.8))
        if lay == 'MUI_TEN': arrows_mui.append(a)
        elif lay == 'PHU_TAI': arrows_load.append(a)
        elif lay == 'NGUON_PHAT': arrows_gen.append(a)

for a in arrows_mui:
    if a['color'] != 6:
        a['wi'] = min(range(len(wire_ents)), key=lambda i: poly_dist(a['cx'], a['cy'], wire_ents[i][2]))
        a['wlayer'] = wire_ents[a['wi']][1]

all_texts = []
for e in msp:
    if e.dxftype() != 'TEXT': continue
    x, y = get_pos(e)
    if x > 1750: continue
    lay = e.dxf.layer
    if lay == 'TIEU_DE' or (lay == 'TEXT_INFO' and e.dxf.text.startswith('@')):
        w, h = approx_wh(e.dxf.text, e.dxf.height, e.dxf.style)
        # Notice: in KQTT.dxf, @ labels are replaced by concise numbers like 109.2 (~12mm wide)!
        if lay == 'TEXT_INFO':
            w_eff, h_eff = approx_wh('109.2', 4.0, 'VN_BOLD')
        else:
            w_eff, h_eff = w, h
        obs_fixed.append(make_rect(x, y, w_eff, h_eff, e.dxf.rotation, e.dxf.halign, e.dxf.valign))
        continue
    all_texts.append(dict(
        handle=e.dxf.handle, lay=lay, x=x, y=y, h=e.dxf.height,
        rot=e.dxf.rotation, style=e.dxf.style, ha=e.dxf.halign, va=e.dxf.valign,
        txt=e.dxf.text
    ))

def score_rect(r, dynamic_rects, pad_wire=0.35, pad_text=0.5):
    sc = 0.0
    for pr in obs_fixed:
        if overlap(r, pr, pad=pad_text): sc += 100.0
    for pr in dynamic_rects:
        if overlap(r, pr, pad=pad_text): sc += 100.0
    for x1, y1, x2, y2, lay, cw in obs_segs:
        pw = pad_wire + (cw * 0.5)
        if seg_hits_rect(x1, y1, x2, y2, r, pad=pw): sc += 35.0
    return sc

# ================= STEP A: STATIONS =================
sub_texts = [t for t in all_texts if t['lay'] == 'TEXT_SUBSTATION']
pwr_texts = [t for t in all_texts if t['lay'] in ('PHU_TAI', 'NGUON_PHAT')]

station_pairs = []
used_subs = set()
pwr_cands = []
for pi, p in enumerate(pwr_texts):
    arrs = arrows_load if p['lay'] == 'PHU_TAI' else arrows_gen
    best_a = min(arrs, key=lambda a: math.hypot(a['cx']-p['x'], a['cy']-p['y']))
    pwr_cands.append((math.hypot(best_a['cx']-p['x'], best_a['cy']-p['y']), pi, best_a))

for d, pi, a in sorted(pwr_cands):
    p = pwr_texts[pi]
    if d > 45.0: continue
    cands_s = [(math.hypot(s['x']-p['x'], s['y']-p['y']), si) for si, s in enumerate(sub_texts) if si not in used_subs]
    ds, best_si = min(cands_s)
    if ds < 40.0:
        used_subs.add(best_si)
        station_pairs.append((p, a, sub_texts[best_si]))

v_stations = [st for st in station_pairs if st[1]['ori'] == 'V' and st[2]['h'] == 5.5]
rows = []
for st in sorted(v_stations, key=lambda s: (s[1]['sgn'], s[1]['cy'])):
    p, a, s = st
    placed_in_row = False
    for r in rows:
        if r[0][1]['sgn'] == a['sgn'] and abs(r[0][1]['cy'] - a['cy']) <= 3.5:
            r.append(st); placed_in_row = True; break
    if not placed_in_row:
        rows.append([st])

edits = {}
placed_station_rects = []

for r in rows:
    if len(r) >= 2:
        med_yp = sorted([st[0]['y'] for st in r])[len(r)//2]
        out_dir = 1 if med_yp > r[0][1]['cy'] else -1
        med_ys = med_yp + out_dir * 7.2
        # Check horizontal spacing between adjacent station names in the same row
        r_sorted = sorted(r, key=lambda st: st[1]['cx'])
        adj_dx = {st[2]['handle']: 0.0 for st in r_sorted}
        for k in range(len(r_sorted) - 1):
            st1, st2 = r_sorted[k], r_sorted[k+1]
            w1, _ = approx_wh(st1[2]['txt'], st1[2]['h'], 'VN_BOLD')
            w2, _ = approx_wh(st2[2]['txt'], st2[2]['h'], 'VN_BOLD')
            gap = (st2[1]['cx'] + adj_dx[st2[2]['handle']]) - (st1[1]['cx'] + adj_dx[st1[2]['handle']])
            need = (w1 + w2) / 2.0 + 3.5
            if gap < need:
                shift = (need - gap) / 2.0
                adj_dx[st1[2]['handle']] -= shift
                adj_dx[st2[2]['handle']] += shift
        for p, a, s in r:
            p['row_yp'] = med_yp
            p['row_ys'] = med_ys
            p['row_dx'] = adj_dx[s['handle']]

for si, s in enumerate(sub_texts):
    clean_s = s['txt'].strip()
    if clean_s != s['txt']:
        edits[s['handle']] = dict(style=s['style'], h=s['h'], txt=clean_s, x=s['x'], y=s['y'], rot=s['rot'], ha=s['ha'], va=s['va'])
    if si not in used_subs:
        sw, sh = approx_wh(clean_s, s['h'], s['style'])
        placed_station_rects.append(make_rect(s['x'], s['y'], sw, sh, s['rot'], s['ha'], s['va']))

for p, a, s in station_pairs:
    clean_s = s['txt'].strip()
    pw, ph = approx_wh('42.7 + j14.0', 4.0, 'VN_BOLD')
    sw, sh = approx_wh(clean_s, s['h'], 'VN_BOLD')
    if a['ori'] == 'V' and s['h'] == 5.5:
        out_dir = 1 if p['y'] > a['cy'] else -1
        tgt_yp = p.get('row_yp', p['y'])
        tgt_ys = p.get('row_ys', tgt_yp + out_dir * 7.2)
        tgt_x = a['cx'] + p.get('row_dx', 0.0)
        cands = [
            (0.0, tgt_x, tgt_yp, tgt_x, tgt_ys),
            (1.0, a['cx'], tgt_yp, a['cx'], tgt_ys),
            (2.0, tgt_x, p['y'], tgt_x, p['y'] + out_dir * 7.2),
            (4.0, p['x'], tgt_yp, p['x'], tgt_ys),
            (6.0, p['x'], p['y'], p['x'], p['y'] + out_dir * 7.2),
            (8.0, p['x'], p['y'], s['x'], s['y']),
        ]
        best = None
        for pen, px_t, py_t, sx_t, sy_t in cands:
            rp = make_rect(px_t, py_t, pw, ph, 0.0, 1, 2)
            rs = make_rect(sx_t, sy_t, sw, sh, 0.0, 1, 2)
            sc = score_rect(rp, placed_station_rects) + score_rect(rs, placed_station_rects) + pen
            if best is None or sc < best[0]:
                best = (sc, px_t, py_t, sx_t, sy_t, rp, rs)
        _, fx_p, fy_p, fx_s, fy_s, rp, rs = best
        placed_station_rects.extend([rp, rs])
        edits[p['handle']] = dict(style='VN_BOLD', h=4.0, txt=p['txt'], x=fx_p, y=fy_p, rot=0.0, ha=1, va=2)
        edits[s['handle']] = dict(style='VN_BOLD', h=s['h'], txt=clean_s, x=fx_s, y=fy_s, rot=0.0, ha=1, va=2)
    else:
        rp = make_rect(p['x'], p['y'], pw, ph, p['rot'], p['ha'], p['va'])
        rs = make_rect(s['x'], s['y'], sw, sh, s['rot'], s['ha'], s['va'])
        placed_station_rects.extend([rp, rs])
        edits[p['handle']] = dict(style='VN_BOLD', h=4.0, txt=p['txt'], x=p['x'], y=p['y'], rot=p['rot'], ha=p['ha'], va=p['va'])

for p in pwr_texts:
    if p['handle'] not in edits:
        edits[p['handle']] = dict(style='VN_BOLD', h=4.0, txt=p['txt'], x=p['x'], y=p['y'], rot=p['rot'], ha=p['ha'], va=p['va'])

# ================= STEP B: BRANCH TLCS (#...) =================
hashes = [t for t in all_texts if t['lay'] == 'TEXT_INFO' and t['txt'].startswith('#')]
line_hashes, mba_hashes = [], []
for h in hashes:
    parts = h['txt'][1:].split('/')
    if '.' in parts[2]: mba_hashes.append(h)
    else:
        u, v = int(parts[0].split('-')[0]), int(parts[0].split('-')[1])
        h['u'], h['v'] = u, v
        line_hashes.append(h)

for h in mba_hashes:
    edits[h['handle']] = dict(style='VN_BOLD', h=4.0, txt=h['txt'], x=h['x'], y=h['y'], rot=h['rot'], ha=h['ha'], va=h['va'])
    w, hh = approx_wh('24.0 + j18.0', 4.0, 'VN_BOLD')
    placed_station_rects.append(make_rect(h['x'], h['y'], w, hh, h['rot'], h['ha'], h['va']))

def bus_tier(b):
    d3 = (abs(b) // 100) % 10
    if d3 in (5, 6): return 500
    if d3 in (2, 4): return 220
    return 110

def arrow_tier(a):
    if a['color'] == 3 or '500' in a['wlayer']: return 500
    if a['color'] == 1 or '220' in a['wlayer']: return 220
    return 110

line_arrows = [a for a in arrows_mui if a['color'] != 6]
cands = []
for hi, h in enumerate(line_hashes):
    ori = 'H' if abs(h['rot']) < 45 else 'V'
    ht = bus_tier(h['u'])
    for ai, a in enumerate(line_arrows):
        if a['ori'] != ori or arrow_tier(a) != ht: continue
        d = math.hypot(a['cx'] - h['x'], a['cy'] - h['y'])
        if d > 48.0: continue
        dw = poly_dist(h['x'], h['y'], wire_ents[a['wi']][2])
        cands.append((d + (0.0 if dw < 8.5 else 35.0 + dw), hi, ai))

cands.sort()
used_h, used_a, h_to_a = set(), set(), {}
cost_map = {(hi, ai): c for c, hi, ai in cands}
for c, hi, ai in cands:
    if hi not in used_h and ai not in used_a:
        used_h.add(hi); used_a.add(ai); h_to_a[hi] = ai
for _ in range(3):
    for h1 in list(h_to_a):
        a1 = h_to_a[h1]
        for h2 in list(h_to_a):
            if h2 <= h1: continue
            a2 = h_to_a[h2]
            if (h1, a2) in cost_map and (h2, a1) in cost_map:
                if cost_map[(h1, a2)] + cost_map[(h2, a1)] + 1e-6 < cost_map[(h1, a1)] + cost_map[(h2, a2)]:
                    h_to_a[h1], h_to_a[h2] = a2, a1

placed_hash_rects = list(placed_station_rects)
for hi, h in enumerate(line_hashes):
    w_lf, hh = approx_wh('42.7 + j14.0', 4.0, 'VN_BOLD')
    ori = 'H' if abs(h['rot']) < 45 else 'V'
    if hi not in h_to_a:
        edits[h['handle']] = dict(style='VN_BOLD', h=4.0, txt=h['txt'], x=h['x'], y=h['y'], rot=h['rot'], ha=h['ha'], va=h['va'])
        placed_hash_rects.append(make_rect(h['x'], h['y'], w_lf, hh, h['rot'], h['ha'], h['va']))
        continue
    a = line_arrows[h_to_a[hi]]
    if ori == 'H':
        tries = [
            (0.0, a['cx'], a['cy'] + 5.2),
            (1.0, a['cx'], a['cy'] + 4.4),
            (4.0, a['cx'] - 8.0, a['cy'] + 5.2),
            (4.0, a['cx'] + 8.0, a['cy'] + 5.2),
            (8.0, a['cx'] - 15.0, a['cy'] + 5.2),
            (8.0, a['cx'] + 15.0, a['cy'] + 5.2),
            (12.0, a['cx'] - 22.0, a['cy'] + 5.2),
            (12.0, a['cx'] + 22.0, a['cy'] + 5.2),
            (18.0, h['x'], h['y']) if h['y'] > a['cy'] else (45.0, h['x'], h['y']),
            (38.0, a['cx'], a['cy'] - 5.4),
        ]
        best = None
        for pen, xt, yt in tries:
            r_t = make_rect(xt, yt, w_lf, hh, 0.0, 1, 2)
            sc = score_rect(r_t, placed_hash_rects, pad_wire=0.25, pad_text=0.4) + pen
            if best is None or sc < best[0]:
                best = (sc, xt, yt, r_t)
        _, fx, fy, r_best = best
        placed_hash_rects.append(r_best)
        edits[h['handle']] = dict(style='VN_BOLD', h=4.0, txt=h['txt'], x=fx, y=fy, rot=0.0, ha=1, va=2)
    else:
        cur_side = -1 if h['x'] < a['cx'] else 1
        # Keep staggered y if it sits cleanly > 14mm from arrow y (dense bus risers), else center on arrow y!
        if abs(h['y'] - a['cy']) > 14.0:
            tries = [
                (0.0, h['x'], h['y']),
                (2.0, a['cx'] + cur_side * 4.8, h['y']),
                (4.0, a['cx'] + cur_side * 4.8, a['cy']),
            ]
        else:
            tries = [
                (0.0, a['cx'] + cur_side * 4.8, a['cy']),
                (1.0, a['cx'] - cur_side * 4.8, a['cy']),
                (3.0, h['x'], h['y']),
                (5.0, a['cx'] + cur_side * 4.8, h['y']),
            ]
        best = None
        for pen, xt, yt in tries:
            r_t = make_rect(xt, yt, w_lf, hh, 90.0, 1, 2)
            sc = score_rect(r_t, placed_hash_rects, pad_wire=0.25, pad_text=0.4) + pen
            if best is None or sc < best[0]:
                best = (sc, xt, yt, r_t)
        _, fx, fy, r_best = best
        placed_hash_rects.append(r_best)
        edits[h['handle']] = dict(style='VN_BOLD', h=4.0, txt=h['txt'], x=fx, y=fy, rot=90.0, ha=1, va=2)

# ================= STEP C: DAY_DAN h=2.6 =================
dd_texts = [t for t in all_texts if t['lay'] == 'DAY_DAN']
placed_dd = list(placed_hash_rects)
dd_after_col = 0
for d in dd_texts:
    w_dd, h_dd = approx_wh(d['txt'], 2.6, 'VN_STYLE')
    r_cur = make_rect(d['x'], d['y'], w_dd, h_dd, d['rot'], 1, 2)
    sc0 = score_rect(r_cur, placed_dd, pad_wire=0.2, pad_text=0.35)
    best = (sc0, d['x'], d['y'], d['rot'], r_cur)
    if sc0 > 0:
        near_a = min(line_arrows, key=lambda a: math.hypot(a['cx']-d['x'], a['cy']-d['y']))
        cands_dd = [(0.0, d['x'], d['y'], d['rot'])]
        for dy in (-3.8, -5.0, -7.5, -10.0, -13.0, 3.8, 5.0, 8.5, 11.5, 14.0):
            for dx in (0.0, -8.0, 8.0, -16.0, 16.0, -24.0, 24.0, -34.0, 34.0):
                cands_dd.append((abs(dx)*0.15 + abs(dy)*0.15, d['x']+dx, d['y']+dy, 0.0))
                cands_dd.append((abs(dx)*0.15 + abs(dy)*0.15 + 0.5, near_a['cx']+dx, near_a['cy']+dy, 0.0))
        for dx in (-3.6, 3.6, -5.0, 5.0):
            for dy in (0.0, -10.0, 10.0, -20.0, 20.0):
                cands_dd.append((abs(dx)*0.2 + abs(dy)*0.1 + 1.0, d['x']+dx, d['y']+dy, 90.0))
        for pen, xt, yt, rt in cands_dd:
            r_t = make_rect(xt, yt, w_dd, h_dd, rt, 1, 2)
            sc = score_rect(r_t, placed_dd, pad_wire=0.2, pad_text=0.35) + pen
            if sc < best[0]:
                best = (sc, xt, yt, rt, r_t)
    _, fx, fy, frot, r_best = best
    if score_rect(r_best, placed_dd, pad_wire=0.2, pad_text=0.35) > 0:
        dd_after_col += 1
        print("  REMAINING DD:", d['txt'], round(fx,1), round(fy,1))
    placed_dd.append(r_best)
    edits[d['handle']] = dict(style='VN_STYLE', h=2.6, txt=d['txt'], x=fx, y=fy, rot=frot, ha=1, va=2)

# Audit final collisions on hashes
hash_text_col = 0
tmp_h = list(placed_station_rects)
for hi, h in enumerate(line_hashes):
    ed = edits[h['handle']]
    w, hh = approx_wh('42.7 + j14.0', 4.0, 'VN_BOLD')
    r = make_rect(ed['x'], ed['y'], w, hh, ed['rot'], ed['ha'], ed['va'])
    sc = score_rect(r, tmp_h, pad_wire=0.25, pad_text=0.4)
    if sc >= 100:
        hash_text_col += 1
        print("  HASH TEXT OVERLAP:", h['txt'], round(ed['x'],1), round(ed['y'],1), sc)
    tmp_h.append(r)

print(f"FINAL CHECK: edits={len(edits)}, hash_text_overlaps={hash_text_col}, dd_overlaps={dd_after_col}")

# Export JSON of relative edits (relative to SDNL inner frame 60.0, 95.0)!
rel_edits = []
for t in all_texts:
    hnd = t['handle']
    if hnd in edits:
        ed = edits[hnd]
        rel_edits.append(dict(
            sdnl_handle=hnd,
            layer=t['lay'],
            old_rx=round(t['x'] - 60.0, 4),
            old_ry=round(t['y'] - 95.0, 4),
            new_rx=round(ed['x'] - 60.0, 4),
            new_ry=round(ed['y'] - 95.0, 4),
            style=ed['style'],
            h=ed['h'],
            rot=ed['rot'],
            ha=ed['ha'],
            va=ed['va'],
            new_txt=ed['txt'] if t['lay'] == 'TEXT_SUBSTATION' else None,
        ))

open(r'c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\polish_edits_rel.json', 'w', encoding='utf-8').write(
    json.dumps(rel_edits, ensure_ascii=False, indent=2)
)
print("Saved scratch/polish_edits_rel.json:", len(rel_edits), "entries")

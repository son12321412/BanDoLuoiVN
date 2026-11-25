import ezdxf, math
from collections import defaultdict

doc = ezdxf.readfile(r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf')
msp = doc.modelspace()

def get_text_pos(e):
    x, y = e.dxf.insert.x, e.dxf.insert.y
    if e.dxf.halign != 0 or e.dxf.valign != 0:
        ap = e.dxf.get('align_point', None)
        if ap and (ap.x != 0 or ap.y != 0):
            x, y = ap.x, ap.y
    return x, y

# 1. Collect arrows (MUI_TEN SOLID, PHU_TAI SOLID, NGUON_PHAT SOLID) on left grid (x < 1750)
mui_ten_arrows = []
load_arrows = []
gen_arrows = []

def solid_pts(e):
    pts = [e.dxf.vtx0, e.dxf.vtx1, e.dxf.vtx2]
    v3 = e.dxf.vtx3
    if v3 != e.dxf.vtx2:
        pts.append(v3)
    return pts

for e in msp:
    if e.dxftype() == 'SOLID':
        pts = solid_pts(e)
        cx = sum(p.x for p in pts) / len(pts)
        cy = sum(p.y for p in pts) / len(pts)
        if cx > 1750:
            continue
        # orientation: apex is farthest from base midpoint
        # for 3-pt triangle: find two vertices closest (base), third is apex
        d01 = math.hypot(pts[0].x-pts[1].x, pts[0].y-pts[1].y)
        d12 = math.hypot(pts[1].x-pts[2].x, pts[1].y-pts[2].y)
        d02 = math.hypot(pts[0].x-pts[2].x, pts[0].y-pts[2].y)
        if d01 <= d12 and d01 <= d02:
            apex, b1, b2 = pts[2], pts[0], pts[1]
        elif d12 <= d01 and d12 <= d02:
            apex, b1, b2 = pts[0], pts[1], pts[2]
        else:
            apex, b1, b2 = pts[1], pts[0], pts[2]
        bx, by = (b1.x+b2.x)/2, (b1.y+b2.y)/2
        dx, dy = apex.x - bx, apex.y - by
        orient = 'H' if abs(dx) >= abs(dy) else 'V'
        dir_sign = (1 if dx > 0 else -1) if orient == 'H' else (1 if dy > 0 else -1)
        info = dict(handle=e.dxf.handle, cx=cx, cy=cy, ax=apex.x, ay=apex.y, bx=bx, by=by, orient=orient, sign=dir_sign, color=e.dxf.color)
        if e.dxf.layer == 'MUI_TEN':
            mui_ten_arrows.append(info)
        elif e.dxf.layer == 'PHU_TAI':
            load_arrows.append(info)
        elif e.dxf.layer == 'NGUON_PHAT':
            gen_arrows.append(info)

print(f"Arrows: MUI_TEN={len(mui_ten_arrows)}, PHU_TAI={len(load_arrows)}, NGUON_PHAT={len(gen_arrows)}")

# 2. Check all TEXT_SUBSTATION, PHU_TAI, NGUON_PHAT, TEXT_INFO (@ and #) alignments
sub_texts = []
load_texts = []
gen_texts = []
volt_texts = []
hash_texts = []
dd_texts = []

for e in msp:
    if e.dxftype() != 'TEXT':
        continue
    x, y = get_text_pos(e)
    if x > 1750:
        continue
    lay = e.dxf.layer
    txt = e.dxf.text
    info = dict(handle=e.dxf.handle, x=x, y=y, h=e.dxf.height, rot=e.dxf.rotation, style=e.dxf.style, ha=e.dxf.halign, va=e.dxf.valign, txt=txt)
    if lay == 'TEXT_SUBSTATION':
        sub_texts.append(info)
    elif lay == 'PHU_TAI':
        load_texts.append(info)
    elif lay == 'NGUON_PHAT':
        gen_texts.append(info)
    elif lay == 'DAY_DAN':
        dd_texts.append(info)
    elif lay == 'TEXT_INFO':
        if txt.startswith('@'):
            volt_texts.append(info)
        elif txt.startswith('#'):
            hash_texts.append(info)
        else:
            print("OTHER TEXT_INFO:", info)

print(f"Texts: sub={len(sub_texts)}, load={len(load_texts)}, gen={len(gen_texts)}, volt={len(volt_texts)}, hash={len(hash_texts)}, dd={len(dd_texts)}")

# Check leading/trailing spaces
spaced = [t for t in sub_texts + load_texts + gen_texts + volt_texts + hash_texts if t['txt'] != t['txt'].strip()]
print(f"Texts with leading/trailing spaces ({len(spaced)}):")
for t in spaced[:20]:
    print(f"  {t['handle']} {t['txt']!r}")

# Check horizontal alignment between PHU_TAI/NGUON_PHAT and nearest TEXT_SUBSTATION and arrow
print("\n=== STATION CLUSTERS WITH X/Y OFFSETS > 0.3mm ===")
for lt in load_texts + gen_texts:
    arrs = load_arrows if lt['txt'].startswith('~') else gen_arrows
    best_a = min(arrs, key=lambda a: math.hypot(a['cx']-lt['x'], a['cy']-lt['y']))
    best_s = min(sub_texts, key=lambda s: math.hypot(s['x']-lt['x'], s['y']-lt['y']))
    dx_la = lt['x'] - best_a['cx']
    dx_sl = best_s['x'] - lt['x']
    dy_sl = best_s['y'] - lt['y']
    if best_a['orient'] == 'V' and (abs(dx_la) > 0.5 or abs(dx_sl) > 0.5):
        print(f"  V-station: arrow=({best_a['cx']:.1f},{best_a['cy']:.1f},s={best_a['sign']:+d}) | pwr=({lt['x']:.1f},{lt['y']:.1f}) {lt['txt']} | sub=({best_s['x']:.1f},{best_s['y']:.1f}) {best_s['txt']!r} | dx_la={dx_la:+.1f} dx_sl={dx_sl:+.1f} dy_sl={dy_sl:+.1f}")
    elif best_a['orient'] == 'H':
        print(f"  H-station: arrow=({best_a['cx']:.1f},{best_a['cy']:.1f},s={best_a['sign']:+d}) | pwr=({lt['x']:.1f},{lt['y']:.1f}) {lt['txt']} | sub=({best_s['x']:.1f},{best_s['y']:.1f}) {best_s['txt']!r}")

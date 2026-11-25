import ezdxf, math

p = r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf'
doc = ezdxf.readfile(p)
msp = doc.modelspace()

# Analyze all left-side entities (x < 1750)
by_layer_type = {}
texts_left = []
arrows = []

for e in msp:
    lay = e.dxf.layer
    if e.dxftype() == 'TEXT':
        x, y = e.dxf.insert.x, e.dxf.insert.y
        if e.dxf.halign != 0 or e.dxf.valign != 0:
            ap = e.dxf.get('align_point', None)
            if ap and (ap.x != 0 or ap.y != 0):
                x, y = ap.x, ap.y
        if x < 1750:
            k = (lay, e.dxf.style, round(e.dxf.height, 2))
            by_layer_type[k] = by_layer_type.get(k, 0) + 1
            texts_left.append((e.dxf.handle, lay, e.dxf.style, round(e.dxf.height,2), round(x,1), round(y,1), round(e.dxf.rotation,1), e.dxf.halign, e.dxf.valign, e.dxf.text))
    elif lay == 'MUI_TEN' and e.dxftype() == 'SOLID':
        pts = [e.dxf.vtx0, e.dxf.vtx1, e.dxf.vtx2]
        cx = sum(pt.x for pt in pts)/3.0
        cy = sum(pt.y for pt in pts)/3.0
        if cx < 1750:
            arrows.append((e.dxf.handle, e.dxf.color, round(cx,1), round(cy,1), [(round(pt.x,1), round(pt.y,1)) for pt in pts]))

print("=== LEFT-SIDE TEXT GROUPS (layer, style, height) ===")
for k, cnt in sorted(by_layer_type.items()):
    print(f"  {k}: {cnt}")

print(f"\n=== MUI_TEN SOLID ARROWS (x < 1750): {len(arrows)} ===")

# Check sample branch labels (#...) and distance to nearest arrow
branch_hashes = [t for t in texts_left if t[1] == 'TEXT_INFO' and t[9].startswith('#')]
print(f"\n=== BRANCH/TRAFO # TEXTS: {len(branch_hashes)} ===")
dists = []
for t in branch_hashes:
    h, lay, st, th, x, y, rot, ha, va, txt = t
    best = None
    for a in arrows:
        d = math.hypot(x - a[2], y - a[3])
        if best is None or d < best[0]:
            best = (d, a[2], a[3], a[1], x - a[2], y - a[3])
    dists.append((best[0], txt, x, y, rot, best[4], best[5], best[3]))

dists.sort(reverse=True)
print("Top 25 farthest # from nearest arrow:")
for d, txt, x, y, rot, dx, dy, acol in dists[:25]:
    print(f"  d={d:5.1f} dx={dx:+6.1f} dy={dy:+6.1f} rot={rot:4.0f} a_col={acol} pos=({x:6.1f},{y:6.1f}) {txt}")

print("\nClosest 15 # to nearest arrow (to see convention):")
for d, txt, x, y, rot, dx, dy, acol in sorted(dists)[:15]:
    print(f"  d={d:5.1f} dx={dx:+6.1f} dy={dy:+6.1f} rot={rot:4.0f} a_col={acol} pos=({x:6.1f},{y:6.1f}) {txt}")

# Inspect bottom-left area shown in user image: DO LUONG, DO LUONG 2, XM SONG LAM 2, KCN TRI LE, ANH SON, CON CUONG (y < 400, x < 900)
print("\n=== SAMPLE REGION FROM USER IMAGE (x < 900, y < 400) ===")
for t in sorted([t for t in texts_left if t[4] < 900 and t[5] < 400], key=lambda t: (-t[5], t[4])):
    print(f"  {t[1]:15s} {t[2]:13s} h={t[3]:4.2f} pos=({t[4]:5.1f},{t[5]:5.1f}) r={t[6]:3.0f} hv=({t[7]},{t[8]}) {t[9]}")

import ezdxf, json, math
from pathlib import Path

user_dxf = r'C:\Users\haunt\.gemini\antigravity\brain\abd86bd7-0a48-491c-ab3c-fccb7a37309a\.user_uploaded\media_1795416172891_28332cf8.dxf'
du = ezdxf.readfile(user_dxf)

def get_pos(e):
    x, y = e.dxf.insert.x, e.dxf.insert.y
    if e.dxf.halign != 0 or e.dxf.valign != 0:
        ap = e.dxf.get('align_point', None)
        if ap and (ap.x != 0 or ap.y != 0):
            x, y = ap.x, ap.y
    return x, y

# 1. Diff against our 11/20 polish_edits_rel.json (note fx0=60, fy0=95)!
rel = json.loads(Path(r'c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\polish_edits_rel.json').read_text(encoding='utf-8'))
rel_by_h = {r['sdnl_handle']: r for r in rel}

print("=== CHANGES USER MADE SINCE 11/20 (vs polish_edits_rel.json) ===")
moved_by_user = []
for e in du.modelspace():
    if e.dxftype() != 'TEXT': continue
    h = e.dxf.handle
    x, y = get_pos(e)
    if h in rel_by_h:
        r = rel_by_h[h]
        px, py = 60.0 + r['new_rx'], 95.0 + r['new_ry']
        d = math.hypot(x - px, y - py)
        if d > 0.6 or round(e.dxf.height, 2) != round(r['h'], 2) or e.dxf.style != r['style'] or abs(e.dxf.rotation - r['rot']) > 1:
            moved_by_user.append((d, e.dxf.layer, e.dxf.text, (round(px,1), round(py,1), r['rot'], r['h']), (round(x,1), round(y,1), round(e.dxf.rotation,1), round(e.dxf.height,2), e.dxf.halign, e.dxf.valign)))

print(f"Texts edited/moved by user among the 422 polish handles: {len(moved_by_user)}")
for item in sorted(moved_by_user, reverse=True):
    d, lay, txt, oldp, newp = item
    print(f"  d={d:5.1f} {lay:15s} {txt:30s} | {oldp} -> {newp}")

# 2. Also check ALL @bus voltage positions & alignments relative to their busbar, and check TIEU_DE, wires, MTEXTs, etc.!
print("\n=== INSPECT @BUS VOLTAGES ALIGNMENT & OFFSETS ===")
wire_layers = {'LINE_110', 'LINE_220', 'TRAM_500', '110', '220', '500'}
busbars = []
for e in du.modelspace():
    if e.dxftype() == 'LWPOLYLINE' and e.dxf.layer in wire_layers:
        pts = list(e.get_points('xy'))
        if pts and max(p[0] for p in pts) < 1750 and e.dxf.get('const_width', 0.0) >= 0.5 and len(pts) == 2:
            busbars.append((e.dxf.handle, e.dxf.layer, pts[0], pts[1]))

def pt_seg_d(px, py, p1, p2):
    vx, vy = p2[0]-p1[0], p2[1]-p1[1]
    l2 = vx*vx+vy*vy
    if l2==0: return math.hypot(px-p1[0], py-p1[1])
    t = max(0.0, min(1.0, ((px-p1[0])*vx+(py-p1[1])*vy)/l2))
    return math.hypot(px-(p1[0]+t*vx), py-(p1[1]+t*vy))

at_patterns = {}
for e in du.modelspace():
    if e.dxftype() == 'TEXT' and e.dxf.layer == 'TEXT_INFO' and e.dxf.text.startswith('@'):
        x, y = get_pos(e)
        if x > 1750: continue
        bb = min(busbars, key=lambda b: pt_seg_d(x, y, b[2], b[3]))
        p1, p2 = bb[2], bb[3]
        hori = abs(p1[1]-p2[1]) < 0.5
        if hori:
            rx = max(p1[0], p2[0]); lx = min(p1[0], p2[0]); by = p1[1]
            dx_r = round(x - rx, 1); dy_b = round(y - by, 1)
            side = 'R' if abs(x - rx) <= abs(x - lx) else 'L'
            at_patterns[('H', side, e.dxf.halign, e.dxf.valign)] = at_patterns.get(('H', side, e.dxf.halign, e.dxf.valign), 0) + 1
        else:
            ty = max(p1[1], p2[1]); by = min(p1[1], p2[1]); bx = p1[0]
            at_patterns[('V', 'TOP' if abs(y-ty)<=abs(y-by) else 'BOT', e.dxf.halign, e.dxf.valign)] = at_patterns.get(('V', 'TOP' if abs(y-ty)<=abs(y-by) else 'BOT', e.dxf.halign, e.dxf.valign), 0) + 1

print("@bus placement distribution:", at_patterns)

# 3. Also compare @bus positions vs 11/19 SDNL_Nghe_An_2030_PE_v2.dxf (or check if @bus moved too!)
old_v2 = Path(r'c:\Users\haunt\Desktop\IE\Gemini CLI\SDNL_Nghe_An_2030_PE_v2.dxf')
if old_v2.exists():
    dv2 = ezdxf.readfile(str(old_v2))
    at_old = {}
    for e in dv2.modelspace():
        if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('@'):
            x, y = get_pos(e)
            if x < 1750: at_old[e.dxf.text.split('/')[0]] = (x, y)
    print("\n=== @BUS MOVED SINCE 11/19 v2 ===")
    at_diffs = []
    for e in du.modelspace():
        if e.dxftype()=='TEXT' and e.dxf.layer=='TEXT_INFO' and e.dxf.text.startswith('@'):
            x, y = get_pos(e)
            if x < 1750:
                k = e.dxf.text.split('/')[0]
                if k in at_old:
                    ox, oy = at_old[k]
                    d = math.hypot(x-ox, y-oy)
                    if d > 1.0:
                        at_diffs.append((d, e.dxf.text, round(ox,1), round(oy,1), round(x,1), round(y,1), e.dxf.halign, e.dxf.valign, round(e.dxf.rotation,1)))
    print(f"@bus moved > 1mm vs v2: {len(at_diffs)}")
    for item in sorted(at_diffs, reverse=True)[:25]:
        print(" ", item)

# 4. Also inspect MTEXT / new wires / TIEU_DE in user DXF
print("\n=== CHECK ENTITIES IN TIEU_DE & OTHER SPECIAL LAYERS ===")
for e in du.modelspace():
    if e.dxf.layer == 'TIEU_DE':
        if e.dxftype() == 'TEXT':
            x, y = get_pos(e)
            print(f"  TIEU_DE TEXT ({e.dxf.style}, h={e.dxf.height}, hv={e.dxf.halign},{e.dxf.valign}) ({x:.1f},{y:.1f}): {e.dxf.text!r}")
        elif e.dxftype() == 'LWPOLYLINE':
            pts = [(round(p[0],1), round(p[1],1)) for p in e.get_points('xy')]
            print(f"  TIEU_DE POLY cw={e.dxf.get('const_width',0):.2f} pts={pts}")
        elif e.dxftype() == 'LINE':
            print(f"  TIEU_DE LINE ({e.dxf.start.x:.1f},{e.dxf.start.y:.1f})->({e.dxf.end.x:.1f},{e.dxf.end.y:.1f})")

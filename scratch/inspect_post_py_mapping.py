import math
import ezdxf

DXF_PATH = r"C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf"
doc = ezdxf.readfile(DXF_PATH)
msp = doc.modelspace()

# Collect Left MUI_TEN arrows (cx, cy, color, horiz, handle)
mui_arrows = []
for e in msp.query("SOLID"):
    if e.dxf.layer == "MUI_TEN":
        pts = [tuple(e.dxf.vtx0)[:2], tuple(e.dxf.vtx1)[:2], tuple(e.dxf.vtx2)[:2], tuple(e.dxf.vtx3)[:2]]
        cx = sum(q[0] for q in pts) / 4.0
        cy = sum(q[1] for q in pts) / 4.0
        if cx <= 1670:
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
            horiz = (max(xs) - min(xs)) >= (max(ys) - min(ys))
            mui_arrows.append((e.dxf.handle, cx, cy, int(e.dxf.color), horiz))

# Check PINK arrows (color=6) for MBA
pink = [a for a in mui_arrows if a[3] == 6]
print(f"Total Left MUI_TEN: {len(mui_arrows)}, Pink MBA arrows: {len(pink)}")
for a in pink:
    print("  PINK:", a[0], round(a[1],1), round(a[2],1), "H" if a[4] else "V")

# Check newly added or far hashes
for h in ["4CB", "4CC", "4D4", "4F6", "50B", "50C", "571", "58D", "1C62"]:
    e = doc.entitydb.get(h)
    if e:
        x, y = (e.dxf.align_point.x, e.dxf.align_point.y) if (e.dxf.halign or e.dxf.valign) else (e.dxf.insert.x, e.dxf.insert.y)
        near_a = sorted([(round(math.hypot(a[1]-x, a[2]-y), 1), a) for a in mui_arrows])[:3]
        print(f"HASH {h:4s} ({x:6.1f},{y:6.1f}) rot={e.dxf.rotation:4.0f} {e.dxf.text:28s} near_arrows={near_a}")

# Check ALL @ labels vs nearest busbar right edge
busbars = []
for e in msp.query("LWPOLYLINE"):
    pts = [(float(p[0]), float(p[1])) for p in e.get_points()]
    cw = float(getattr(e.dxf, "const_width", 0.0) or 0.0)
    if pts and max(p[0] for p in pts) <= 1670 and e.dxf.layer in ("LINE_110", "LINE_220", "TRAM_500") and cw >= 0.4:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        busbars.append((e.dxf.handle, min(xs), min(ys), max(xs), max(ys)))

print("\n--- Checking Left @ labels currently NOT near right edge of busbar ---")
not_right = []
no_bus = []
for e in msp.query("TEXT"):
    if e.dxf.insert.x <= 1670 and e.dxf.text.strip().startswith("@"):
        x, y = (e.dxf.align_point.x, e.dxf.align_point.y) if (e.dxf.halign or e.dxf.valign) else (e.dxf.insert.x, e.dxf.insert.y)
        best_b = None; bd = 1e9
        for bh, x1, y1, x2, y2 in busbars:
            d = math.hypot(x - max(x1, min(x, x2)), y - max(y1, min(y, y2)))
            if d < bd: bd = d; best_b = (bh, x1, y1, x2, y2)
        if bd > 18.0:
            no_bus.append((e.dxf.handle, round(x,1), round(y,1), e.dxf.text.strip(), round(bd,1)))
        elif abs(x - best_b[3]) > 5.0 or abs(y - 0.5*(best_b[2]+best_b[4])) > 5.0 or e.dxf.halign != 0:
            not_right.append((e.dxf.handle, round(x,1), round(y,1), e.dxf.halign, e.dxf.text.strip(), best_b[0], round(best_b[3],1), round(0.5*(best_b[2]+best_b[4]),1)))

print(f"No busbar (border stubs 'ĐI...'): {len(no_bus)}")
for nb in no_bus:
    print(" ", nb)
print(f"Attached to busbar but NOT at ML right edge: {len(not_right)}")
for nr in not_right[:20]:
    print(" ", nr)

import zlib, re, ezdxf

# 1. Inspect gcad.ctb plot settings
raw = open(r'C:\Users\haunt\AppData\Roaming\Autodesk\AutoCAD 2027\R26.0\enu\plotters\Plot Styles\gcad.ctb', 'rb').read()
dec = zlib.decompress(raw[60:]).decode('latin1', errors='replace')
blocks = re.findall(r'\d+\{\s*name="(Color_\d+)"(.*?)\n\s*\}', dec, re.S)
print("=== GCAD.CTB COLORS 1..15 ===")
by_cid = {}
for name, body in blocks:
    cid = int(name.split('_')[1])
    m_col = re.search(r'color=(-?\d+)', body)
    m_lw = re.search(r'lineweight=(\d+)', body)
    m_mc = re.search(r'mode_color=(-?\d+)', body)
    col = int(m_col.group(1)) if m_col else None
    lw = int(m_lw.group(1)) if m_lw else None
    mc = int(m_mc.group(1)) if m_mc else None
    by_cid[cid] = (col, lw, mc)
    if cid <= 15:
        print(f"  ACI {cid:3d}: color={col} mode_color={mc} lw={lw}")

# Show sample colors that map cleanly (or use Object Color)
print("Sample CTB colors != -16777216 (black):")
for cid in sorted(by_cid):
    col, lw, mc = by_cid[cid]
    if cid > 15 and cid in (20, 22, 30, 32, 34, 40, 42, 44, 52, 54, 80, 94, 130, 140, 150, 200, 210, 240, 250, 251, 252, 253, 254):
        print(f"  ACI {cid:3d}: color={col} mode_color={mc} lw={lw}")

# 2. Inspect both DXFs
for p in [
    r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf',
    r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\KichBanCheDo_NA2030\KQTT.dxf',
]:
    doc = ezdxf.readfile(p)
    print("\n=== DXF:", p)
    print("Layers:")
    for lay in doc.layers:
        print(f"  {lay.dxf.name:20s} color={lay.color:4d} plot={lay.dxf.plot}")
    msp = doc.modelspace()
    c2 = {}
    tieu_de_types = {}
    for e in msp:
        ec = e.dxf.get('color', 256)
        lc = doc.layers.get(e.dxf.layer).color if e.dxf.layer in doc.layers else None
        if ec == 2 or (ec == 256 and lc == 2):
            key = (e.dxftype(), e.dxf.layer, ec, lc)
            c2[key] = c2.get(key, 0) + 1
        if e.dxf.layer == 'TIEU_DE':
            tieu_de_types[e.dxftype()] = tieu_de_types.get(e.dxftype(), 0) + 1
    print("Yellow (ACI 2) entities:", c2)
    print("TIEU_DE entity counts:", tieu_de_types)

    # Sample TIEU_DE entities (texts & lines/lwpolylines)
    td_texts = []
    td_boxes = []
    for e in msp:
        if e.dxf.layer == 'TIEU_DE':
            if e.dxftype() in ('TEXT', 'MTEXT'):
                ins = e.dxf.insert
                txt = e.dxf.text if e.dxftype() == 'TEXT' else e.text
                h = e.dxf.get('height', getattr(e.dxf, 'char_height', 0))
                st = e.dxf.get('style', '')
                td_texts.append((round(ins.x,1), round(ins.y,1), round(h,2), st, txt[:50]))
            elif e.dxftype() in ('LWPOLYLINE', 'LINE'):
                if e.dxftype() == 'LWPOLYLINE':
                    pts = list(e.get_points('xy'))
                    xs = [pt[0] for pt in pts]
                    ys = [pt[1] for pt in pts]
                    td_boxes.append(('LWPOLY', e.dxf.handle, len(pts), round(min(xs),1), round(min(ys),1), round(max(xs)-min(xs),1), round(max(ys)-min(ys),1)))
                else:
                    s, en = e.dxf.start, e.dxf.end
                    td_boxes.append(('LINE', e.dxf.handle, 2, round(s.x,1), round(s.y,1), round(en.x-s.x,1), round(en.y-s.y,1)))
    print(f"TIEU_DE texts ({len(td_texts)}):", td_texts[:15])
    print(f"TIEU_DE boxes/lines ({len(td_boxes)}):", td_boxes[:20])

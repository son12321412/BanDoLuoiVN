import zlib, re, ezdxf

raw = open(r'C:\Users\haunt\AppData\Roaming\Autodesk\AutoCAD 2027\R26.0\enu\plotters\Plot Styles\gcad.ctb', 'rb').read()
dec = zlib.decompress(raw[60:]).decode('latin1', errors='replace')
pat = re.compile(r'name="(Color_\d+)"(.*?)\n\s*\}', re.S)
for m in pat.finditer(dec):
    cid = int(m.group(1).split('_')[1])
    b = m.group(2)
    if cid <= 15 or cid in (20,24,30,32,34,40,42,44,80,94,130,134,140,144,150,160,170,180,200,204,210,214,220,230,240,250,251,252,253,254):
        kvs = {k:v for k,v in re.findall(r'(\w+)=([^\r\n]+)', b) if k in ('color','mode_color','color_policy','lineweight','screening')}
        print(f'ACI {cid:3d}:', kvs)

for p in [r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf', r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\KichBanCheDo_NA2030\KQTT.dxf']:
    doc = ezdxf.readfile(p)
    print('\n=== DETAILED TIEU_DE:', p)
    for e in doc.modelspace():
        if e.dxf.layer == 'TIEU_DE' and e.dxftype() == 'TEXT':
            print(f'  handle={e.dxf.handle} ins=({e.dxf.insert.x:.1f},{e.dxf.insert.y:.1f}) align_pt={e.dxf.get("align_point")} h={e.dxf.height} halign={e.dxf.halign} valign={e.dxf.valign} style={e.dxf.style} color={e.dxf.color} text={e.dxf.text!r}')
        elif e.dxf.layer == 'TIEU_DE' and e.dxftype() == 'LWPOLYLINE':
            pts = [(round(x,1), round(y,1)) for x,y in e.get_points('xy')]
            print(f'  handle={e.dxf.handle} lwpoly color={e.dxf.color} closed={e.closed} pts={pts}')

import zlib, re, ezdxf
from ezdxf.colors import aci2rgb

# 1. Check ALL CTB entries that deviate from default
raw = open(r'C:\Users\haunt\AppData\Roaming\Autodesk\AutoCAD 2027\R26.0\enu\plotters\Plot Styles\gcad.ctb', 'rb').read()
dec = zlib.decompress(raw[60:]).decode('latin1', errors='replace')
pat = re.compile(r'name="(Color_\d+)"(.*?)\n\s*\}', re.S)
non_def = []
for m in pat.finditer(dec):
    cid = int(m.group(1).split('_')[1])
    b = m.group(2)
    kvs = dict(re.findall(r'(\w+)=([^\r\n]+)', b))
    if kvs.get('color') != '-1006632961' or kvs.get('lineweight', '0') != '0':
        non_def.append((cid, kvs.get('color'), kvs.get('lineweight')))
print("CTB non-default entries:", non_def[:30], f"(total {len(non_def)})")

# 2. Contrast ratio calculator
def rel_lum(rgb):
    def ch(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])

def contrast(c1, c2):
    l1, l2 = rel_lum(c1), rel_lum(c2)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)

WHITE = (255, 255, 255)
ACAD_BG = (33, 40, 48)
print("\nCandidate ACI colors:")
for cid in [2, 8, 9, 30, 32, 34, 42, 44, 132, 134, 142, 152, 200, 212, 242, 251, 252]:
    rgb = aci2rgb(cid)
    print(f"  ACI {cid:3d} RGB={rgb} | vs White={contrast(rgb, WHITE):.2f}:1 | vs Dark={contrast(rgb, ACAD_BG):.2f}:1")

# 3. Check ALL layers & colors in both DXFs
for p in [r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\SDNL Nghe An.dxf', r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\KichBanCheDo_NA2030\KQTT.dxf']:
    doc = ezdxf.readfile(p)
    colors_used = set()
    for lay in doc.layers:
        colors_used.add(('LAYER', lay.dxf.name, lay.color))
    ent_colors = {}
    for e in doc.modelspace():
        c = e.dxf.get('color', 256)
        lc = doc.layers.get(e.dxf.layer).color if e.dxf.layer in doc.layers else None
        eff = lc if c == 256 else c
        if eff == 2 or e.dxf.layer == 'DAY_DAN':
            k = (e.dxftype(), e.dxf.layer, c, lc)
            ent_colors[k] = ent_colors.get(k, 0) + 1
    print(f"\n=== {p} ===")
    print("  Yellow / DAY_DAN summary:", ent_colors)
    # Check if any text in DAY_DAN has explicit color != 256
    distinct_eff = set()
    for e in doc.modelspace():
        c = e.dxf.get('color', 256)
        lc = doc.layers.get(e.dxf.layer).color if e.dxf.layer in doc.layers else None
        distinct_eff.add(lc if c == 256 else c)
    print("  All effective ACI colors in modelspace:", sorted(distinct_eff))

import json, math, ezdxf
from pathlib import Path

rel_edits = json.loads(Path(r'c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\polish_edits_rel.json').read_text(encoding='utf-8'))
doc_kqtt = ezdxf.readfile(r'C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\KichBanCheDo_NA2030\KQTT.dxf')

def get_pos(e):
    x, y = e.dxf.insert.x, e.dxf.insert.y
    if e.dxf.halign != 0 or e.dxf.valign != 0:
        ap = e.dxf.get('align_point', None)
        if ap and (ap.x != 0 or ap.y != 0):
            x, y = ap.x, ap.y
    return x, y

ALIGN_MAP = {
    (0,0):0, (1,0):1, (2,0):2, (0,3):6, (1,3):7, (2,3):8,
    (0,2):9, (1,2):10, (2,2):11, (0,1):12, (1,1):13, (2,1):14,
}

# Find 6 inner frames in KQTT
kqtt_frames = []
for e in doc_kqtt.modelspace():
    if e.dxf.layer == 'TIEU_DE' and e.dxftype() == 'LWPOLYLINE':
        pts = list(e.get_points('xy'))
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if 1500 < max(xs)-min(xs) < 1620:
            kqtt_frames.append((min(xs), min(ys)))
kqtt_frames.sort(key=lambda t: (-t[1], t[0]))
assert len(kqtt_frames) == 6

# Bucket KQTT texts per sheet
sheet_texts = [[] for _ in range(6)]
for e in doc_kqtt.modelspace():
    if e.dxftype() != 'TEXT': continue
    x, y = get_pos(e)
    lay = e.dxf.layer
    if lay not in ('NGUON_PHAT', 'PHU_TAI', 'TEXT_SUBSTATION', 'TEXT_INFO', 'DAY_DAN'):
        continue
    for si, (fx0, fy0) in enumerate(kqtt_frames):
        if fx0 - 120 <= x <= fx0 + 1650 and fy0 - 10 <= y <= fy0 + 1105:
            sheet_texts[si].append((e.dxf.handle, lay, x - fx0, y - fy0, e.dxf.text))
            break

kqtt_calls = []
used_kqtt_handles = set()
for si, (fx0, fy0) in enumerate(kqtt_frames):
    pool = sheet_texts[si]
    matched = 0
    for ed in rel_edits:
        lay = ed['layer']
        orx, ory = ed['old_rx'], ed['old_ry']
        # find closest unused text of same layer
        best = None
        for idx, (h, tlay, rx, ry, txt) in enumerate(pool):
            if tlay != lay or h in used_kqtt_handles:
                continue
            d = math.hypot(rx - orx, ry - ory)
            if best is None or d < best[0]:
                best = (d, h, txt)
        if best is None or best[0] > 1.5:
            print(f"  [Skip sheet {si+1} missing/far]: {ed['sdnl_handle']} {lay} ({orx},{ory}) best={best}")
            continue
        used_kqtt_handles.add(best[1])
        matched += 1
        al = ALIGN_MAP[(ed['ha'], ed['va'])]
        rot_rad = math.radians(ed['rot'])
        trim_f = 1 if ed['new_txt'] is not None else 0
        nx, ny = fx0 + ed['new_rx'], fy0 + ed['new_ry']
        kqtt_calls.append(f'(_upd doc "{best[1]}" "{ed["style"]}" {ed["h"]:.2f} {nx:.3f} {ny:.3f} {rot_rad:.6f} {al} {trim_f})')
    print(f"KQTT Sheet {si+1}: matched {matched}/{len(rel_edits)}")

sdnl_calls = []
for ed in rel_edits:
    al = ALIGN_MAP[(ed['ha'], ed['va'])]
    rot_rad = math.radians(ed['rot'])
    trim_f = 1 if ed['new_txt'] is not None else 0
    nx, ny = 60.0 + ed['new_rx'], 95.0 + ed['new_ry']
    sdnl_calls.append(f'(_upd doc "{ed["sdnl_handle"]}" "{ed["style"]}" {ed["h"]:.2f} {nx:.3f} {ny:.3f} {rot_rad:.6f} {al} {trim_f})')

LSP_HEADER = r"""(vl-load-com)
(defun _upd (doc h st ht x y rot al trm / obj cur)
  (setq obj (vl-catch-all-apply 'vla-HandleToObject (list doc h)))
  (if (not (vl-catch-all-error-p obj))
    (progn
      (if (= trm 1)
        (vla-put-TextString obj (vl-string-trim " " (vla-get-TextString obj)))
      )
      (vla-put-StyleName obj st)
      (vla-put-Height obj ht)
      (vla-put-Rotation obj rot)
      (if (= al 0)
        (progn
          (vla-put-Alignment obj 0)
          (vla-put-InsertionPoint obj (vlax-3d-point x y 0.0))
        )
        (progn
          (vla-put-Alignment obj al)
          (vla-put-TextAlignmentPoint obj (vlax-3d-point x y 0.0))
        )
      )
    )
  )
)
"""

def write_lsp(path: Path, fn_name: str, calls: list[str]):
    body = [LSP_HEADER, f"(defun c:{fn_name} (/ doc)", "  (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)))"]
    body.extend("  " + c for c in calls)
    body.append("  (vla-Regen doc acActiveViewport)")
    body.append(f'  (princ "\\n{fn_name}: {len(calls)} DONE\\n")')
    body.append("  (princ)")
    body.append(")")
    src = "\n".join(body) + "\n"
    assert src.count("(") == src.count(")"), f"Unbalanced parens in {path}"
    path.write_text(src, encoding="ascii")
    print(f"Wrote {path} ({len(calls)} updates, paren balance OK)")

write_lsp(Path(r"c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\apply_polish_sdnl.lsp"), "POLISH_SDNL", sdnl_calls)
write_lsp(Path(r"c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\apply_polish_kqtt.lsp"), "POLISH_KQTT", kqtt_calls)

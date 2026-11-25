"""Merge multiple single-page AutoCAD PDFs (classic xref PDF-1.7) into one multi-page PDF.

Uses only the Python standard library (zero third-party dependencies), preserving
full vector fidelity, embedded fonts, optional content groups (CAD layers),
and exact binary flate-compressed streams.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path


def parse_classic_pdf(data: bytes) -> tuple[dict[int, bytes], int, int | None]:
    """Parse indirect objects, root catalog ID, and optional info ID via classic xref."""
    m_start = re.search(rb"startxref\s+(\d+)\s+%%EOF", data)
    if not m_start:
        raise ValueError("Missing classic startxref/EOF marker")
    xref_pos = int(m_start.group(1))
    tail = data[xref_pos:]
    m_tr = re.search(rb"trailer\s*<<(.*?)>>", tail, re.S)
    if not m_tr:
        raise ValueError("Missing PDF trailer dictionary")
    trailer_dict = m_tr.group(1)
    m_root = re.search(rb"/Root\s+(\d+)\s+0\s+R", trailer_dict)
    if not m_root:
        raise ValueError("Missing /Root in trailer")
    m_info = re.search(rb"/Info\s+(\d+)\s+0\s+R", trailer_dict)
    root_id = int(m_root.group(1))
    info_id = int(m_info.group(1)) if m_info else None

    xref_text = tail[: m_tr.start()].decode("latin1")
    lines = [ln.strip() for ln in xref_text.splitlines() if ln.strip()]
    offsets: dict[int, int] = {}
    idx = 1
    while idx < len(lines):
        hdr = lines[idx].split()
        if len(hdr) == 2 and hdr[0].isdigit() and hdr[1].isdigit():
            start_id, count = int(hdr[0]), int(hdr[1])
            idx += 1
            for k in range(count):
                entry = lines[idx + k].split()
                if len(entry) >= 3 and entry[2] == "n":
                    offsets[start_id + k] = int(entry[0])
            idx += count
        else:
            idx += 1

    sorted_items = sorted(offsets.items(), key=lambda kv: kv[1])
    objects: dict[int, bytes] = {}
    for pos_idx, (oid, start_off) in enumerate(sorted_items):
        end_bound = (
            sorted_items[pos_idx + 1][1]
            if pos_idx + 1 < len(sorted_items)
            else xref_pos
        )
        raw = data[start_off:end_bound]
        m_hdr = re.match(rb"^\s*" + str(oid).encode("ascii") + rb"\s+0\s+obj\b\s*", raw)
        if not m_hdr:
            raise ValueError(f"Malformed object header for object {oid}")
        inner = raw[m_hdr.end() :]
        m_end = re.search(rb"\s*endobj\s*$", inner)
        if not m_end:
            raise ValueError(f"Missing endobj for object {oid}")
        objects[oid] = inner[: m_end.start()]

    return objects, root_id, info_id


def rewrite_refs_outside_stream(body: bytes, remap: dict[int, int]) -> bytes:
    """Remap indirect references outside any binary `stream ... endstream` section."""
    def _sub(chunk: bytes) -> bytes:
        return re.sub(
            rb"\b(\d+)\s+0\s+R\b",
            lambda m: f"{remap.get(int(m.group(1)), int(m.group(1)))} 0 R".encode("ascii"),
            chunk,
        )

    m_st = re.search(rb"\bstream\r?\n", body)
    if not m_st:
        return _sub(body)
    es_idx = body.rfind(b"endstream")
    if es_idx == -1 or es_idx < m_st.end():
        raise ValueError("Malformed stream/endstream bounds")
    head = body[: m_st.start()]
    stream_mid = body[m_st.start() : es_idx + len(b"endstream")]
    tail = body[es_idx + len(b"endstream") :]
    return _sub(head) + stream_mid + _sub(tail)


def merge_pdfs(input_paths: list[Path], out_path: Path) -> None:
    """Combine classic-xref PDFs in order into a single multi-page PDF at `out_path`."""
    next_id = 3  # 1 = unified /Pages, 2 = unified /Catalog
    merged_objects: dict[int, bytes] = {}
    page_ids: list[int] = []
    ocg_ids: list[int] = []
    info_new_id: int | None = None

    for file_idx, pdf_path in enumerate(input_paths):
        objs, root_id, info_id = parse_classic_pdf(pdf_path.read_bytes())
        cat_body = objs[root_id]
        m_pages = re.search(rb"/Pages\s+(\d+)\s+0\s+R", cat_body)
        if not m_pages:
            raise ValueError(f"Missing /Pages reference in {pdf_path}")
        pages_id = int(m_pages.group(1))

        skip_ids = {root_id, pages_id}
        for oid, body in objs.items():
            if b"stream" not in body and (
                re.search(rb"/Type\s*/Outlines\b", body)
                or re.search(rb"/Dest\s*\[", body)
                or re.search(rb"/Title\s*<feff0053", body)
            ):
                skip_ids.add(oid)
            if file_idx > 0 and oid == info_id:
                skip_ids.add(oid)

        remap: dict[int, int] = {}
        for oid in sorted(objs):
            if oid not in skip_ids:
                remap[oid] = next_id
                next_id += 1
        remap[pages_id] = 1

        if file_idx == 0 and info_id in remap:
            info_new_id = remap[info_id]

        for oid, body in objs.items():
            if oid in skip_ids:
                continue
            new_oid = remap[oid]
            rw_body = rewrite_refs_outside_stream(body, remap)
            if b"stream" not in rw_body:
                if re.search(rb"/Type\s*/Page\b", rw_body):
                    page_ids.append(new_oid)
                if re.search(rb"/Type\s*/OCG\b", rw_body):
                    ocg_ids.append(new_oid)
            merged_objects[new_oid] = rw_body

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    merged_objects[1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")

    if ocg_ids:
        ocgs_str = " ".join(f"{oid} 0 R" for oid in ocg_ids)
        cat_str = (
            f"<< /Type /Catalog /Pages 1 0 R /PageLayout /SinglePage "
            f"/OCProperties << /OCGs [{ocgs_str}] /D << /Order [{ocgs_str}] /OFF [] >> >> >>"
        )
    else:
        cat_str = "<< /Type /Catalog /Pages 1 0 R /PageLayout /SinglePage >>"
    merged_objects[2] = cat_str.encode("ascii")

    buf = bytearray(b"%PDF-1.7\n%\xde\xad\xbe\xef\n")
    offsets: dict[int, int] = {}
    max_id = max(merged_objects)
    for oid in range(1, max_id + 1):
        offsets[oid] = len(buf)
        buf.extend(f"{oid} 0 obj\n".encode("ascii"))
        buf.extend(merged_objects[oid].strip())
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {max_id + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for oid in range(1, max_id + 1):
        buf.extend(f"{offsets[oid]:010d} 00000 n \n".encode("ascii"))

    info_part = f" /Info {info_new_id} 0 R" if info_new_id else ""
    buf.extend(
        f"trailer\n<< /Size {max_id + 1} /Root 2 0 R{info_part} >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(buf))
    print(f"Merged {len(page_ids)} pages ({max_id} objects, {len(buf)} bytes) -> {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge AutoCAD plotted single-page PDFs into one PDF.")
    parser.add_argument("inputs", nargs="+", type=Path, help="Ordered list of input PDF paths.")
    parser.add_argument("-o", "--output", required=True, type=Path, help="Output merged PDF path.")
    args = parser.parse_args()
    merge_pdfs(args.inputs, args.output)


if __name__ == "__main__":
    main()

import re
from pathlib import Path

INPUT_FILES = [
    Path(rf"c:\Users\haunt\Desktop\IE\Gemini CLI\scratch\kqtt_v2_p{i}.pdf")
    for i in range(1, 7)
]
OUTPUT_PDF = Path(r"C:\Users\haunt\Desktop\IE\PSSE\4. PSSE\KichBanCheDo_NA2030\KQTT.pdf")


def parse_classic_pdf(data: bytes):
    """Parse all indirect objects and trailer root from a classic xref AutoCAD PDF."""
    m_start = re.search(rb"startxref\s+(\d+)\s+%%EOF", data)
    if not m_start:
        raise ValueError("Missing startxref")
    xref_pos = int(m_start.group(1))
    tail = data[xref_pos:]
    m_tr = re.search(rb"trailer\s*<<(.*?)>>", tail, re.S)
    if not m_tr:
        raise ValueError("Missing trailer")
    trailer_dict = m_tr.group(1)
    m_root = re.search(rb"/Root\s+(\d+)\s+0\s+R", trailer_dict)
    m_info = re.search(rb"/Info\s+(\d+)\s+0\s+R", trailer_dict)
    root_id = int(m_root.group(1))
    info_id = int(m_info.group(1)) if m_info else None

    # Parse xref entries (0..size-1)
    xref_text = tail[: m_tr.start()].decode("latin1")
    lines = [ln.strip() for ln in xref_text.splitlines() if ln.strip()]
    offsets = {}
    idx = 1  # skip "xref"
    while idx < len(lines):
        hdr = lines[idx].split()
        if len(hdr) == 2 and hdr[0].isdigit() and hdr[1].isdigit():
            start_id, count = int(hdr[0]), int(hdr[1])
            idx += 1
            for k in range(count):
                entry = lines[idx + k].split()
                off, gen, flag = int(entry[0]), int(entry[1]), entry[2]
                if flag == "n":
                    offsets[start_id + k] = off
            idx += count
        else:
            idx += 1

    # Extract each object bounded by next file offset
    sorted_items = sorted(offsets.items(), key=lambda kv: kv[1])
    objects = {}
    for pos_idx, (oid, start_off) in enumerate(sorted_items):
        end_bound = (
            sorted_items[pos_idx + 1][1]
            if pos_idx + 1 < len(sorted_items)
            else xref_pos
        )
        raw = data[start_off:end_bound]
        m_hdr = re.match(rb"^\s*" + str(oid).encode("ascii") + rb"\s+0\s+obj\b\s*", raw)
        if not m_hdr:
            raise ValueError(f"Bad object header at {oid}")
        inner = raw[m_hdr.end() :]
        m_end = re.search(rb"\s*endobj\s*$", inner)
        if not m_end:
            raise ValueError(f"Missing endobj for {oid}")
        body = inner[: m_end.start()]
        objects[oid] = body

    return objects, root_id, info_id


def rewrite_refs_outside_stream(body: bytes, remap: dict[int, int]) -> bytes:
    """Split body around optional `stream...endstream` and remap `(\d+) 0 R` outside binary stream."""
    m_st = re.search(rb"\bstream\r?\n", body)
    if not m_st:
        return re.sub(
            rb"\b(\d+)\s+0\s+R\b",
            lambda m: f"{remap.get(int(m.group(1)), int(m.group(1)))} 0 R".encode("ascii"),
            body,
        )
    # Find endstream from the right (stream body may contain arbitrary bytes)
    es_idx = body.rfind(b"endstream")
    if es_idx == -1 or es_idx < m_st.end():
        raise ValueError("Malformed stream/endstream")
    head = body[: m_st.start()]
    stream_mid = body[m_st.start() : es_idx + len(b"endstream")]
    tail = body[es_idx + len(b"endstream") :]

    head_rw = re.sub(
        rb"\b(\d+)\s+0\s+R\b",
        lambda m: f"{remap.get(int(m.group(1)), int(m.group(1)))} 0 R".encode("ascii"),
        head,
    )
    tail_rw = re.sub(
        rb"\b(\d+)\s+0\s+R\b",
        lambda m: f"{remap.get(int(m.group(1)), int(m.group(1)))} 0 R".encode("ascii"),
        tail,
    )
    return head_rw + stream_mid + tail_rw


def merge_pdfs(input_paths: list[Path], out_path: Path):
    # Reserve 1 = /Pages, 2 = /Catalog
    next_id = 3
    merged_objects: dict[int, bytes] = {}
    page_ids: list[int] = []
    ocg_ids: list[int] = []
    info_new_id: int | None = None

    for file_idx, pdf_path in enumerate(input_paths):
        raw = pdf_path.read_bytes()
        objs, root_id, info_id = parse_classic_pdf(raw)

        # Find Pages / Outlines / Catalog / Page to exclude structural root wrappers
        cat_body = objs[root_id]
        m_pages = re.search(rb"/Pages\s+(\d+)\s+0\s+R", cat_body)
        pages_id = int(m_pages.group(1))

        skip_ids = {root_id, pages_id}
        for oid, body in objs.items():
            if b"stream" not in body:
                if (
                    re.search(rb"/Type\s*/Outlines\b", body)
                    or re.search(rb"/Dest\s*\[", body)
                    or re.search(rb"/Title\s*<feff0053", body)
                ):
                    skip_ids.add(oid)
            if file_idx > 0 and oid == info_id:
                skip_ids.add(oid)

        # Assign new object IDs
        remap: dict[int, int] = {}
        for oid in sorted(objs.keys()):
            if oid in skip_ids:
                continue
            remap[oid] = next_id
            next_id += 1
        remap[pages_id] = 1  # every Page points to unified /Pages (1 0 obj)

        if file_idx == 0 and info_id in remap:
            info_new_id = remap[info_id]

        # Collect page & OCG IDs and store rewritten object bodies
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

    # Build unified /Pages (1) and /Catalog (2)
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

    # Serialize PDF + classic xref
    buf = bytearray(b"%PDF-1.7\n%\xde\xad\xbe\xef\n")
    offsets: dict[int, int] = {}
    max_id = max(merged_objects.keys())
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

    out_path.write_bytes(bytes(buf))
    print(f"Merged {len(page_ids)} pages ({max_id} objects, {len(buf)} bytes) -> {out_path}")


if __name__ == "__main__":
    merge_pdfs(INPUT_FILES, OUTPUT_PDF)

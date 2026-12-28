/* AutoCAD DXF A3 Landscape Exporter (UTM 48N + World_Topo_Map PNG) */

// Export current filtered grid (or custom cropped rectangle) to AutoCAD DXF (UTM 48N A3 Landscape)
async function exportDxfRegion(cropBounds = null) {
  const isCropped = Boolean(cropBounds);
  const slug = state.selectedProvince;
  const isolate = !isCropped && slug !== "all" && state.isolateProvince;
  const kvOn = (kv) => (kv >= 500 ? state.show500 : kv >= 220 ? state.show220 : state.show110);

  const cleanText = (s) => String(s || "").replace(/\s+/g, " ").trim();
  const dxfUnicode = (s) =>
    String(s || "").replace(/[^\x20-\x7E]/g, (ch) =>
      "\\U+" + ch.codePointAt(0).toString(16).toUpperCase().padStart(4, "0")
    );
  const shortName = (raw, kv, isPlant, ptype) => {
    let s = cleanText(raw)
      .replace(/^trạm biến áp\s*(\(tba\))?\s*/i, "")
      .replace(/^tram bien ap\s*(\(tba\))?\s*/i, "")
      .replace(/^tba\s*/i, "")
      .replace(/^trạm\s+(cắt\s+)?/i, "")
      .replace(/^sân phân phối\s*/i, "")
      .replace(/^nhà máy\s+/i, "")
      .replace(/^thủy điện\s+/i, "")
      .replace(/^nhiệt điện\s+/i, "")
      .replace(/^điện mặt trời\s+/i, "")
      .replace(/^điện gió\s+/i, "")
      .replace(/^\d{3}\s*(\/\s*\d{2,3})*\s*kv\s*/i, "")
      .trim();
    if (!s) s = cleanText(raw);
    if (s.length > 26) s = s.slice(0, 25).trim() + ".";
    if (isPlant) {
      const pre = { solar: "MT", hydro: "TĐ", wind: "ĐG", thermal: "NĐ", biomass: "SK" }[ptype] || "NM";
      return `${pre} ${s}`;
    }
    return s;
  };

  // Exact province polygon rings for spatial clipping (guarantees exact match with Vietnam map)
  const getPolyRings = (feat) => {
    const g = feat?.geometry;
    if (!g) return [];
    if (g.type === "Polygon") return [g.coordinates[0]];
    if (g.type === "MultiPolygon") return g.coordinates.map((p) => p[0]);
    return [];
  };
  const ptInRing = (lon, lat, ring) => {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1];
      if ((yi > lat) !== (yj > lat) && lon < ((xj - xi) * (lat - yi)) / ((yj - yi) || 1e-12) + xi) inside = !inside;
    }
    return inside;
  };

  const allProvFeats = state.provincesGeo?.features || [];
  const targetProvFeat = isolate ? allProvFeats.find((f) => f.properties.slug === slug) : null;
  const targetRings = targetProvFeat ? getPolyRings(targetProvFeat) : [];
  const targetBbox = targetRings.length
    ? targetRings.flat().reduce((b, [lo, la]) => [Math.min(b[0], lo), Math.min(b[1], la), Math.max(b[2], lo), Math.max(b[3], la)], [Infinity, Infinity, -Infinity, -Infinity])
    : null;

  const ptInTargetProv = (lon, lat) => {
    if (!isolate || !targetRings.length) return true;
    if (lon < targetBbox[0] || lon > targetBbox[2] || lat < targetBbox[1] || lat > targetBbox[3]) return false;
    return targetRings.some((r) => ptInRing(lon, lat, r));
  };

  // Clip a line to contiguous runs that touch/lie inside the selected province polygon
  const clipLineToProv = (coords) => {
    if (!isolate || !targetRings.length) return [coords];
    const inside = coords.map(([lo, la]) => ptInTargetProv(lo, la));
    const runs = [];
    let cur = [];
    for (let i = 0; i < coords.length - 1; i++) {
      if (inside[i] || inside[i + 1]) {
        if (!cur.length) cur.push(coords[i]);
        cur.push(coords[i + 1]);
      } else if (cur.length) {
        runs.push(cur);
        cur = [];
      }
    }
    if (cur.length) runs.push(cur);
    return runs;
  };

  const matchPoint = (f) => {
    const [lo, la] = f.geometry.coordinates;
    if (isCropped) {
      return lo >= cropBounds.minLon && lo <= cropBounds.maxLon && la >= cropBounds.minLat && la <= cropBounds.maxLat;
    }
    if (!isolate) return true;
    return ptInTargetProv(lo, la) || f.properties.province_slug === slug;
  };

  // Collect features using exact spatial match with Vietnam boundaries
  const provFeats = state.showProvinces
    ? (isolate ? (targetProvFeat ? [targetProvFeat] : []) : allProvFeats)
    : [];
  const lineRuns = [];
  if (state.showLines) {
    (state.linesGeo?.features || []).forEach((f) => {
      const kv = Number(f.properties.voltage_kv) || 220;
      if (!kvOn(kv)) return;
      clipLineToProv(f.geometry.coordinates).forEach((run) => lineRuns.push({ coords: run, kv, planned: false }));
    });
    if (state.showPlanned) {
      getAllPlannedLines().forEach((f) => {
        const kv = Number(f.properties.voltage_kv) || 220;
        if (!kvOn(kv)) return;
        clipLineToProv(f.geometry.coordinates).forEach((run) => lineRuns.push({ coords: run, kv, planned: true }));
      });
    }
  }
  const subFeats = state.showSubstations
    ? getAllSubstations().filter((f) => {
        const p = f.properties;
        if (p.feature_kind === "plant") return false;
        const kv = Number(p.voltage_kv) || 220;
        if (!matchPoint(f)) return false;
        if (p.status === "planned") return state.showPlanned && kvOn(kv);
        return kvOn(kv);
      })
    : [];
  const plantTypeOn = {
    solar: state.showPlantSolar,
    hydro: state.showPlantHydro,
    wind: state.showPlantWind,
    thermal: state.showPlantThermal,
    biomass: state.showPlantBiomass,
  };
  const plannedPlants = state.showPlanned
    ? state.plannedFeatures.filter((f) => f.properties.feature_kind === "plant" && matchPoint(f) && plantTypeOn[f.properties.plant_type])
    : [];
  const plantFeats = [
    ...(state.plantsGeo?.features || []).filter((f) => matchPoint(f) && plantTypeOn[f.properties.plant_type]),
    ...plannedPlants,
  ];

  // Compute exact UTM 48N extents (from cropped rectangle if cropping, else selected province / Vietnam)
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  const expand = (x, y) => {
    if (x < minX) minX = x;
    if (y < minY) minY = y;
    if (x > maxX) maxX = x;
    if (y > maxY) maxY = y;
  };
  if (isCropped) {
    const [cx0, cy0] = wgs84ToUtm48n(cropBounds.minLon, cropBounds.minLat);
    const [cx1, cy1] = wgs84ToUtm48n(cropBounds.maxLon, cropBounds.maxLat);
    expand(cx0, cy0);
    expand(cx1, cy1);
  } else {
    const scanCoords = (coords) => coords.forEach(([lo, la]) => { const [x, y] = wgs84ToUtm48n(lo, la); expand(x, y); });
    provFeats.forEach((f) => getPolyRings(f).forEach(scanCoords));
    lineRuns.forEach((r) => scanCoords(r.coords));
    subFeats.forEach((f) => { const [x, y] = wgs84ToUtm48n(f.geometry.coordinates[0], f.geometry.coordinates[1]); expand(x, y); });
    plantFeats.forEach((f) => { const [x, y] = wgs84ToUtm48n(f.geometry.coordinates[0], f.geometry.coordinates[1]); expand(x, y); });
  }
  if (!isFinite(minX)) { alert("Không có đối tượng nào đang bật để xuất DXF."); return; }

  // Auto-fit A3 Landscape frame (~85% fill) while keeping 100% true UTM 48N coordinates
  const bw = Math.max(maxX - minX, 5000);
  const bh = Math.max(maxY - minY, 5000);
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;
  const rawScale = Math.max(bw / 365, bh / 235); // meters per mm on A3 landscape
  const step = rawScale < 150 ? 10 : rawScale < 500 ? 25 : 50;
  const S = Math.max(25, Math.ceil(rawScale / step) * step);

  // A3 Landscape outer (420 x 297 mm) & inner (400 x 277 mm) centered on province (cx, cy)
  const fW = 420 * S, fH = 297 * S;
  const mPad = 10 * S;
  const fMinX = cx - fW / 2, fMaxX = cx + fW / 2;
  const fMinY = cy - fH / 2 + 5 * S, fMaxY = cy + fH / 2 + 5 * S; // slight upward room for top title
  const iMinX = fMinX + mPad, iMaxX = fMaxX - mPad;
  const iMinY = fMinY + mPad, iMaxY = fMaxY - mPad;

  // Crisp compact CAD symbol & text sizes so nearby substations don't overlap (exact UTM 48N coords preserved)
  const textH = 1.9 * S;
  const r500 = 1.8 * S, r220 = 1.45 * S, r110 = 1.15 * S;
  const w500 = 0.65 * S, w220 = 0.50 * S, w110 = 0.32 * S, wBorder = 0.85 * S;

  // Load certified R2000 DXF template with pre-wired IMAGE + IMAGEDEF (no .scr needed!)
  const baseName = isCropped
    ? `luoi_dien_cat_${slug !== "all" ? slug : "vietnam"}_A3_utm48n`
    : (isolate ? `luoi_dien_${slug}_A3_utm48n` : "vietnam_luoi_dien_A3_utm48n");
  const pngName = `${baseName}_nen.png`;
  let tplText = window.__EMBEDDED_DATA__?.dxfTemplate || "";
  if (!tplText) {
    const tr = await fetch("data/dxf_a3_template.dxf");
    if (!tr.ok) { alert("Không tải được template DXF."); return; }
    tplText = await tr.text();
  }

  // Emit R2000 entities with valid sequential hex handles & ModelSpace owner handle (17)
  let nextHandle = 0x1000;
  const hNext = () => (nextHandle++).toString(16).toUpperCase();
  const out = [];

  const addPoly = (pts, layer, width = 0, closed = false, ltype = "", aciColor = null) => {
    if (!pts || pts.length < 2) return;
    out.push("  0", "LWPOLYLINE", "  5", hNext(), "330", "17", "100", "AcDbEntity", "  8", layer);
    if (aciColor !== null) out.push(" 62", String(aciColor));
    if (ltype) out.push("  6", ltype, " 48", "1.0");
    const polyFlag = (closed ? 1 : 0) | (ltype ? 128 : 0); // 128 = PLINEGEN continuous dash across vertices
    out.push("100", "AcDbPolyline", " 90", String(pts.length), " 70", String(polyFlag));
    if (width > 0) out.push(" 43", width.toFixed(1));
    pts.forEach(([x, y]) => {
      out.push(" 10", x.toFixed(2), " 20", y.toFixed(2));
    });
  };

  const addFilledDot = (x, y, r, layer) => {
    const hr = r * 0.5;
    out.push(
      "  0", "LWPOLYLINE", "  5", hNext(), "330", "17", "100", "AcDbEntity", "  8", layer,
      "100", "AcDbPolyline", " 90", "2", " 70", "1", " 43", r.toFixed(1),
      " 10", (x - hr).toFixed(2), " 20", y.toFixed(2), " 42", "1.0",
      " 10", (x + hr).toFixed(2), " 20", y.toFixed(2), " 42", "1.0"
    );
    out.push(
      "  0", "CIRCLE", "  5", hNext(), "330", "17", "100", "AcDbEntity", "  8", layer,
      "100", "AcDbCircle", " 10", x.toFixed(2), " 20", y.toFixed(2), " 30", "0.0", " 40", (r * 1.25).toFixed(1)
    );
  };

  const addHalfDot = (x, y, r, layer) => {
    const hr = r * 0.5;
    out.push(
      "  0", "LWPOLYLINE", "  5", hNext(), "330", "17", "100", "AcDbEntity", "  8", layer,
      "100", "AcDbPolyline", " 90", "2", " 70", "0", " 43", r.toFixed(1),
      " 10", x.toFixed(2), " 20", (y - hr).toFixed(2), " 42", "-1.0",
      " 10", x.toFixed(2), " 20", (y + hr).toFixed(2), " 42", "0.0"
    );
    out.push(
      "  0", "CIRCLE", "  5", hNext(), "330", "17", "100", "AcDbEntity", "  8", layer,
      "100", "AcDbCircle", " 10", x.toFixed(2), " 20", y.toFixed(2), " 30", "0.0", " 40", (r * 1.15).toFixed(1)
    );
    addPoly([[x, y - r * 1.15], [x, y + r * 1.15]], layer, r * 0.15, false);
  };

  const addText = (x, y, h, text, layer, center = false, bold = false) => {
    const style = bold || layer === "CHU_GIAI" || layer === "TEN_TRAM" || layer === "TEN_NGUON" || layer === "TEN_TINH" || layer === "TEN_TINH_NEN" ? "TIMES_BOLD" : "TIMES_NEW_ROMAN";
    out.push(
      "  0", "TEXT", "  5", hNext(), "330", "17", "100", "AcDbEntity", "  8", layer,
      "100", "AcDbText", " 10", x.toFixed(2), " 20", y.toFixed(2), " 30", "0.0",
      " 40", h.toFixed(1), "  1", dxfUnicode(text), "  7", style
    );
    if (center) out.push(" 72", "1", " 11", x.toFixed(2), " 21", y.toFixed(2), " 31", "0.0");
    out.push("100", "AcDbText");
  };

  // Pre-reserve Title (top-left) and Legend (bottom-left) zones; symbol boxes tracked separately to ignore self!
  const placedBoxes = [
    [iMinX, iMaxY - 21 * S, iMinX + 185 * S, iMaxY],
    [iMinX, iMinY, iMinX + 98 * S, iMinY + 64 * S],
  ];
  const symbolBoxes = [];
  const inInnerA3 = (b) => b[0] >= iMinX + 2 * S && b[2] <= iMaxX - 2 * S && b[1] >= iMinY + 2 * S && b[3] <= iMaxY - 2 * S;
  const boxesHit = (a, b) => !(a[2] < b[0] || a[0] > b[2] || a[3] < b[1] || a[1] > b[3]);
  const overlaps = (b, selfX, selfY) =>
    !inInnerA3(b) ||
    placedBoxes.some((o) => boxesHit(b, o)) ||
    symbolBoxes.some((sb) => Math.hypot(sb.x - selfX, sb.y - selfY) > 1 && boxesHit(b, sb.box));

  const placeLabel = (cx, cy, r, label, h, layer, allowLeader = true) => {
    const w = label.length * h * 0.62;
    const pad = r * 1.4;
    // 1. Try 8 tight adjacent positions (Right, Left, Top, Bottom, corners) — NO leader line!
    const nearCands = [
      [cx + pad, cy - h * 0.35],
      [cx - pad - w, cy - h * 0.35],
      [cx - w * 0.5, cy + pad],
      [cx - w * 0.5, cy - pad - h],
      [cx + pad, cy + pad * 0.55],
      [cx - pad - w, cy + pad * 0.55],
      [cx + pad, cy - pad - h],
      [cx - pad - w, cy - pad - h],
    ];
    for (const [tx, ty] of nearCands) {
      const box = [tx - h * 0.2, ty - h * 0.2, tx + w + h * 0.2, ty + h * 1.2];
      if (!overlaps(box, cx, cy)) {
        placedBoxes.push(box);
        addText(tx, ty, h, label, layer);
        return;
      }
    }
    // 2. Only for crowded 110kV labels: pull outside with crisp black elbow leader line
    if (allowLeader) {
      const tail = 5.0 * S;
      const angOrder = [0, 8, 1, 7, 15, 9, 2, 6, 14, 10, 3, 5, 13, 11, 4, 12];
      for (const distMm of [10, 18, 28, 40, 54, 70]) {
        const dist = distMm * S;
        for (const k of angOrder) {
          const ang = (k * Math.PI * 2) / 16;
          const ex = cx + Math.cos(ang) * dist;
          const ey = cy + Math.sin(ang) * dist;
          const onRight = Math.cos(ang) >= 0;
          const lxEnd = onRight ? ex + tail : ex - tail;
          const tx = onRight ? lxEnd + h * 0.35 : lxEnd - w - h * 0.35;
          const ty = ey - h * 0.35;
          const box = [tx - h * 0.25, ty - h * 0.25, tx + w + h * 0.25, ty + h * 1.25];
          if (!overlaps(box, cx, cy)) {
            placedBoxes.push(box);
            const sx = cx + Math.cos(ang) * r * 1.25;
            const sy = cy + Math.sin(ang) * r * 1.25;
            addPoly([[sx, sy], [ex, ey], [lxEnd, ey]], "CHU_GIAI", 0.22 * S, false);
            addText(tx, ty, h, label, layer);
            return;
          }
        }
      }
    }
    // Fallback (always adjacent for 500/220kV, no leader line)
    const [fx, fy] = nearCands[0];
    placedBoxes.push([fx, fy, fx + w, fy + h]);
    addText(fx, fy, h, label, layer);
  };

  // Clip polyline segments strictly inside the inner A3 rectangle [iMinX, iMinY, iMaxX, iMaxY] (Liang-Barsky)
  const clipSegToA3 = (x0, y0, x1, y1) => {
    let t0 = 0, t1 = 1;
    const dx = x1 - x0, dy = y1 - y0;
    const checks = [[-dx, x0 - iMinX], [dx, iMaxX - x0], [-dy, y0 - iMinY], [dy, iMaxY - y0]];
    for (const [p, q] of checks) {
      if (Math.abs(p) < 1e-12) { if (q < 0) return null; }
      else {
        const r = q / p;
        if (p < 0) { if (r > t1) return null; if (r > t0) t0 = r; }
        else { if (r < t0) return null; if (r < t1) t1 = r; }
      }
    }
    return [[x0 + t0 * dx, y0 + t0 * dy], [x0 + t1 * dx, y0 + t1 * dy]];
  };
  const addClippedLine = (utmPts, layer, width, ltype = "") => {
    let run = [];
    for (let i = 0; i < utmPts.length - 1; i++) {
      const [x0, y0] = utmPts[i];
      const [x1, y1] = utmPts[i + 1];
      const seg = clipSegToA3(x0, y0, x1, y1);
      if (seg) {
        const [a, b] = seg;
        if (run.length && Math.hypot(run[run.length - 1][0] - a[0], run[run.length - 1][1] - a[1]) < 1.0) {
          run.push(b);
        } else {
          if (run.length >= 2) addPoly(run, layer, width, false, ltype);
          run = [a, b];
        }
      } else if (run.length >= 2) {
        addPoly(run, layer, width, false, ltype);
        run = [];
      }
    }
    if (run.length >= 2) addPoly(run, layer, width, false, ltype);
  };
  const addClippedRing = (utmPts, layer, width, aciColor = null) => {
    let run = [];
    for (let i = 0; i < utmPts.length; i++) {
      const [x0, y0] = utmPts[i];
      const [x1, y1] = utmPts[(i + 1) % utmPts.length];
      const seg = clipSegToA3(x0, y0, x1, y1);
      if (seg) {
        const [a, b] = seg;
        if (run.length && Math.hypot(run[run.length - 1][0] - a[0], run[run.length - 1][1] - a[1]) < 1.0) {
          run.push(b);
        } else {
          if (run.length >= 2) addPoly(run, layer, width, false, "", aciColor);
          run = [a, b];
        }
      } else if (run.length >= 2) {
        addPoly(run, layer, width, false, "", aciColor);
        run = [];
      }
    }
    if (run.length >= 2) addPoly(run, layer, width, false, "", aciColor);
  };

  // 1. Selected province full boundary (clean medium gray ACI 252 — never obscures black text on plot)
  //    + neighboring provinces (light gray ACI 253); collect province labels to emit LAST on top of all lines.
  const provLabelsToEmit = [];
  allProvFeats.forEach((f) => {
    const isSelected = (isolate || (isCropped && slug !== "all")) && f.properties.slug === slug;
    getPolyRings(f).forEach((ring) => {
      const utmPts = ring.map(([lo, la]) => wgs84ToUtm48n(lo, la));
      if (isCropped) {
        addClippedRing(utmPts, isSelected ? "RANH_GIOI_TINH" : "NEN_VIETNAM", isSelected ? wBorder : 0.38 * S, isSelected ? 252 : 253);
      } else if (isSelected || !isolate) {
        addPoly(utmPts, "RANH_GIOI_TINH", wBorder, true, "", 252);
      } else {
        addClippedRing(utmPts, "NEN_VIETNAM", 0.38 * S, 253);
      }
    });
    const c = f.properties.center;
    if (c && c.length === 2) {
      const [pcx, pcy] = wgs84ToUtm48n(c[0], c[1]);
      if (isSelected || !isolate) {
        provLabelsToEmit.push([pcx, pcy, textH * 1.4, cleanText(f.properties.name).toUpperCase(), "TEN_TINH", false, true]);
      } else if (pcx >= iMinX + 5 * S && pcx <= iMaxX - 5 * S && pcy >= iMinY + 5 * S && pcy <= iMaxY - 20 * S) {
        provLabelsToEmit.push([pcx, pcy, textH * 1.0, cleanText(f.properties.name).toUpperCase(), "TEN_TINH_NEN", false, true]);
      }
    }
  });

  // 1b. Selected province internal administrative boundaries (light gray ACI 253 so text stays crisp)
  if ((isolate || isCropped) && state.communesGeo?.features?.length) {
    state.communesGeo.features.forEach((cf) => {
      getPolyRings(cf).forEach((ring) => {
        const utmPts = ring.map(([lo, la]) => wgs84ToUtm48n(lo, la));
        if (isCropped) addClippedRing(utmPts, "RANH_GIOI_XA", 0.22 * S, 253);
        else addPoly(utmPts, "RANH_GIOI_XA", 0.22 * S, true, "", 253);
      });
    });
  }

  // 1c. Neighboring countries & sea labels (LAO, TRUNG QUOC, CAMPUCHIA, BIEN DONG)
  if (isolate && targetBbox) {
    const midLat = (targetBbox[1] + targetBbox[3]) / 2;
    const midLon = (targetBbox[0] + targetBbox[2]) / 2;
    const inAnyVN = (lo, la) => allProvFeats.some((pf) => getPolyRings(pf).some((r) => ptInRing(lo, la, r)));
    // Place labels inside visible A3 frame margins outside Vietnam territory
    const leftLon = targetBbox[0] + (targetBbox[2] - targetBbox[0]) * 0.08;
    const rightLon = targetBbox[2] + 0.25;
    const neighborChecks = [
      [leftLon, targetBbox[1] + (targetBbox[3] - targetBbox[1]) * 0.22, midLat >= 14.5 ? "LÀO" : "CAMPUCHIA"],
      [midLon, targetBbox[3] + 0.18, midLat > 20.5 ? "TRUNG QUỐC" : null],
      [rightLon, midLat, "BIỂN ĐÔNG"],
    ];
    neighborChecks.forEach(([lo, la, lbl]) => {
      if (!lbl || inAnyVN(lo, la)) return;
      const [nx, ny] = wgs84ToUtm48n(lo, la);
      const cxClamped = Math.max(iMinX + 22 * S, Math.min(iMaxX - 22 * S, nx));
      const cyClamped = Math.max(iMinY + 18 * S, Math.min(iMaxY - 24 * S, ny));
      addText(cxClamped, cyClamped, textH * 2.0, cleanText(lbl).toUpperCase(), "TEN_TINH_NEN", true, true);
    });
  }

  // 2. Lines connected to the selected province continue smoothly across borders up to inner A3 frame;
  //    plus keep neighboring substations/plants inside A3 ONLY if connected to those lines.
  const a3Lines = [];
  const inA3Rect = (x, y) => x >= iMinX && x <= iMaxX && y >= iMinY && y <= iMaxY;
  if (state.showLines) {
    const collectA3Lines = (feats, isPlanned) => {
      (feats || []).forEach((f) => {
        const kv = Number(f.properties?.voltage_kv) || 220;
        if (!kvOn(kv)) return;
        const coords = f.geometry?.coordinates;
        if (!coords || coords.length < 2) return;
        const utmPts = coords.map(([lo, la]) => wgs84ToUtm48n(lo, la));
        let hitsA3 = false;
        for (let i = 0; i < utmPts.length - 1; i++) {
          if (clipSegToA3(utmPts[i][0], utmPts[i][1], utmPts[i + 1][0], utmPts[i + 1][1])) {
            hitsA3 = true;
            break;
          }
        }
        if (!hitsA3) return;
        const lineIsPlanned = isPlanned && f.properties?.status !== "existing";
        const touchesProv = !isolate || coords.some(([lo, la]) => ptInTargetProv(lo, la));
        a3Lines.push({ utmPts, kv, isPlanned: lineIsPlanned, touchesProv, connected: !isolate || touchesProv });
      });
    };
    collectA3Lines(state.linesGeo?.features, false);
    if (state.showPlanned) collectA3Lines(getAllPlannedLines(), true);

    // Propagate connectivity along contiguous multi-segment lines leaving the province (within A3)
    if (isolate && a3Lines.length) {
      const endPts = (ln) => [ln.utmPts[0], ln.utmPts[ln.utmPts.length - 1]];
      const nearEnd = (a, b, tol = 250) => Math.hypot(a[0] - b[0], a[1] - b[1]) <= tol;
      let changed = true;
      let hops = 0;
      while (changed && hops < 6) {
        changed = false;
        hops++;
        const activeEnds = [];
        a3Lines.forEach((ln) => {
          if (!ln.connected) return;
          endPts(ln).forEach((ep) => { if (inA3Rect(ep[0], ep[1])) activeEnds.push({ ep, kv: ln.kv }); });
        });
        for (const ln of a3Lines) {
          if (ln.connected) continue;
          const eps = endPts(ln);
          if (activeEnds.some((ae) => ae.kv === ln.kv && eps.some((ep) => nearEnd(ae.ep, ep)))) {
            ln.connected = true;
            changed = true;
          }
        }
      }
    }

    // Douglas-Peucker simplifier so dense zig-zag planned polylines (e.g. 90+ vertices) export smooth & crisp in CAD
    const rdpUtm = (pts, eps) => {
      if (pts.length <= 2) return pts;
      const [x1, y1] = pts[0], [x2, y2] = pts[pts.length - 1];
      const dx = x2 - x1, dy = y2 - y1, l2 = dx * dx + dy * dy;
      let maxD = -1, idx = 0;
      for (let i = 1; i < pts.length - 1; i++) {
        const [px, py] = pts[i];
        const t = l2 === 0 ? 0 : Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / l2));
        const d = Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
        if (d > maxD) { maxD = d; idx = i; }
      }
      return maxD > eps ? [...rdpUtm(pts.slice(0, idx + 1), eps).slice(0, -1), ...rdpUtm(pts.slice(idx), eps)] : [pts[0], pts[pts.length - 1]];
    };

    a3Lines.forEach(({ utmPts, kv, isPlanned, connected }) => {
      if (!connected) return;
      const layer = kv >= 500 ? "500KV_DZ" : kv >= 220 ? "220KV_DZ" : "110KV_DZ";
      const w = kv >= 500 ? w500 : kv >= 220 ? w220 : w110;
      const finalPts = isPlanned && utmPts.length > 18 ? rdpUtm(utmPts, Math.max(80, 0.35 * S)) : utmPts;
      addClippedLine(finalPts, layer, w, isPlanned ? "DASHED" : "");
    });
  }

  // Add neighboring substations/plants inside inner A3 ONLY if connected (< 1.2 km) to a province-connected line
  const extraSubFeats = [];
  const extraPlantFeats = [];
  if (isolate && a3Lines.length) {
    const connPts = [];
    a3Lines.forEach((ln) => {
      if (!ln.connected) return;
      ln.utmPts.forEach((pt) => { if (inA3Rect(pt[0], pt[1])) connPts.push({ x: pt[0], y: pt[1], kv: ln.kv }); });
    });
    const touchesConnLine = (x, y, kv) =>
      inA3Rect(x, y) && connPts.some((cp) => (cp.kv === kv || !kv) && Math.hypot(cp.x - x, cp.y - y) <= 1200);

    const inSubIds = new Set(subFeats.map((f) => f.properties?.id));
    if (state.showSubstations) {
      getAllSubstations().forEach((f) => {
        const p = f.properties || {};
        if (p.feature_kind === "plant" || inSubIds.has(p.id)) return;
        const kv = Number(p.voltage_kv) || 220;
        if (!kvOn(kv) || (p.status === "planned" && !state.showPlanned)) return;
        const [x, y] = wgs84ToUtm48n(f.geometry.coordinates[0], f.geometry.coordinates[1]);
        if (touchesConnLine(x, y, kv)) extraSubFeats.push(f);
      });
    }
    const inPlantIds = new Set(plantFeats.map((f) => f.properties?.id));
    [...(state.plantsGeo?.features || []), ...(state.showPlanned ? state.plannedFeatures.filter((f) => f.properties.feature_kind === "plant") : [])].forEach((f) => {
      const p = f.properties || {};
      if (inPlantIds.has(p.id) || !plantTypeOn[p.plant_type]) return;
      const [x, y] = wgs84ToUtm48n(f.geometry.coordinates[0], f.geometry.coordinates[1]);
      if (touchesConnLine(x, y, 0)) extraPlantFeats.push(f);
    });
  }

  // 3 & 4. Deduplicate generation substations sitting on top of power plants (< 1.8 km):
  // Keep exact coordinates of the plant, inherit the substation's real voltage, and drop the overlapping dot+label.
  const plantUtm = [...plantFeats, ...extraPlantFeats].map((f) => {
    const [x, y] = wgs84ToUtm48n(f.geometry.coordinates[0], f.geometry.coordinates[1]);
    return { f, x, y, kv: inferPlantKv(f) };
  });
  const mergeDistM = Math.max(1800, r500 * 1.6);
  const filteredSubs = [];
  [...subFeats, ...extraSubFeats].forEach((f) => {
    const p = f.properties;
    const kv = Number(p.voltage_kv) || 220;
    const [x, y] = wgs84ToUtm48n(f.geometry.coordinates[0], f.geometry.coordinates[1]);
    // Match to nearest plant within mergeDistM (generation switchyard inside the plant)
    let nearPlant = null, bestD = mergeDistM;
    for (const pl of plantUtm) {
      const d = Math.hypot(x - pl.x, y - pl.y);
      if (d < bestD) { bestD = d; nearPlant = pl; }
    }
    if (nearPlant && (p.substation_type === "generation" || bestD < Math.max(1200, r220 * 1.4))) {
      if (kv > nearPlant.kv) nearPlant.kv = kv;
      return; // skip duplicate overlapping dot on top of the plant
    }
    filteredSubs.push({ f, x, y, kv });
  });

  // Auto-shrink drawn symbol radius locally if two symbols are physically very close (keeps exact x,y coordinates!)
  const allPtsForSpacing = [
    ...filteredSubs.map((s) => [s.x, s.y]),
    ...plantUtm.map((p) => [p.x, p.y]),
  ];
  const safeRadius = (x, y, baseR) => {
    let minD = Infinity;
    for (const [ox, oy] of allPtsForSpacing) {
      const d = Math.hypot(x - ox, y - oy);
      if (d > 1 && d < minD) minD = d;
    }
    return Math.max(0.55 * S, Math.min(baseR, minD * 0.42));
  };

  // 3. Draw Substations & 4. Power Plants symbols first, queue labels by priority (500 -> 220 -> 110 kV)
  const labelQueue = [];

  filteredSubs
    .sort((a, b) => b.kv - a.kv)
    .forEach(({ f, x, y, kv }) => {
      const p = f.properties;
      const layer = kv >= 500 ? "500KV_TBA" : kv >= 220 ? "220KV_TBA" : "110KV_TBA";
      const r = safeRadius(x, y, kv >= 500 ? r500 : kv >= 220 ? r220 : r110);
      if (p.status === "planned") addHalfDot(x, y, r, layer);
      else addFilledDot(x, y, r, layer);
      const lblH = kv >= 500 ? textH * 1.45 : kv >= 220 ? textH * 1.25 : textH * 0.9;
      labelQueue.push({ kv, isSub: 1, x, y, r, label: shortName(p.name, kv, false), h: lblH, layer: "TEN_TRAM" });
    });

  const addSolidQuad = (p1, p2, p3, p4, layer) => {
    // DXF SOLID uses bow-tie vertex order: (p1, p2, p4, p3) for convex quad; (p1, p2, p3, p3) for triangle
    out.push(
      "  0", "SOLID", "  5", hNext(), "330", "17", "100", "AcDbEntity", "  8", layer,
      "100", "AcDbTrace",
      " 10", p1[0].toFixed(2), " 20", p1[1].toFixed(2), " 30", "0.0",
      " 11", p2[0].toFixed(2), " 21", p2[1].toFixed(2), " 31", "0.0",
      " 12", p4[0].toFixed(2), " 22", p4[1].toFixed(2), " 32", "0.0",
      " 13", p3[0].toFixed(2), " 23", p3[1].toFixed(2), " 33", "0.0"
    );
  };

  const drawPlantDxf = (x, y, h, pt, isPlan, layer, strokeW) => {
    if (pt === "wind") {
      out.push(
        "  0", "CIRCLE", "  5", hNext(), "330", "17", "100", "AcDbEntity", "  8", layer,
        ...(isPlan ? ["  6", "DASHED"] : []),
        "100", "AcDbCircle", " 10", x.toFixed(2), " 20", y.toFixed(2), " 30", "0.0", " 40", (h * 1.1).toFixed(1)
      );
      for (let k = 0; k < 3; k++) {
        const ang = Math.PI / 2 + (k * 2 * Math.PI) / 3;
        addPoly([[x, y], [x + Math.cos(ang) * h * 0.9, y + Math.sin(ang) * h * 0.9]], layer, strokeW * 0.85, false);
      }
      return;
    }
    addPoly([[x - h, y - h], [x + h, y - h], [x + h, y + h], [x - h, y + h]], layer, strokeW, true);
    if (pt === "solar") {
      if (isPlan) {
        addSolidQuad([x - h, y - h], [x, y - h], [x, y + h], [x - h, y + h], layer);
      }
      addFilledDot(x, y, h * 0.42, layer);
    } else if (pt === "hydro") {
      if (isPlan) {
        // Bottom-left filled triangle matching reference & web icon
        addSolidQuad([x - h, y - h], [x + h, y - h], [x - h, y + h], [x - h, y + h], layer);
      }
    } else if (pt === "biomass") {
      if (isPlan) {
        // Bottom-half filled rectangle
        addSolidQuad([x - h, y - h], [x + h, y - h], [x + h, y], [x - h, y], layer);
      }
    } else if (pt === "thermal") {
      addPoly([[x - h, y - h], [x + h, y + h]], layer, strokeW * 0.85, false);
      if (isPlan) {
        // Bottom-half filled rectangle + diagonal
        addSolidQuad([x - h, y - h], [x + h, y - h], [x + h, y], [x - h, y], layer);
      }
    }
  };

  plantUtm.forEach(({ f, x, y, kv }) => {
    const p = f.properties;
    const layer = kv >= 500 ? "500KV_TBA" : kv >= 220 ? "220KV_TBA" : "110KV_TBA";
    const h = safeRadius(x, y, (kv >= 500 ? r500 : kv >= 220 ? r220 : r110) * 0.95);
    const pt = p.plant_type || "thermal";
    const isPlan = p.status === "planned";
    drawPlantDxf(x, y, h, pt, isPlan, layer, w220 * 0.65);
    const pLblH = kv >= 500 ? textH * 1.45 : kv >= 220 ? textH * 1.25 : textH * 0.9;
    labelQueue.push({ kv, isSub: 0, x, y, r: h, label: shortName(p.name, kv, true, pt), h: pLblH, layer: "TEN_NGUON" });
  });

  // Reserve every substation & plant symbol bounding box (ignoring self in overlaps())
  labelQueue.forEach((it) => {
    const sr = it.r * 1.2;
    symbolBoxes.push({ x: it.x, y: it.y, box: [it.x - sr, it.y - sr, it.x + sr, it.y + sr] });
  });

  // Place labels strictly in priority: 500kV -> 220kV -> 110kV (emitted AFTER all boundaries & lines so text plots on top)
  provLabelsToEmit.forEach((args) => addText(...args));
  labelQueue
    .sort((a, b) => (b.kv - a.kv) || (b.isSub - a.isSub))
    .forEach((it) => placeLabel(it.x, it.y, it.r, it.label, it.h, it.layer, it.kv < 220));

  // 5. A3 Landscape Plot Frame (420 x 297 mm) + Top-Centered Title + Compact Right-Corner Legend
  addPoly([[fMinX, fMinY], [fMaxX, fMinY], [fMaxX, fMaxY], [fMinX, fMaxY]], "KHUNG_A3_NGOAI", 0.25 * S, true);
  addPoly([[iMinX, iMinY], [iMaxX, iMinY], [iMaxX, iMaxY], [iMinX, iMaxY]], "KHUNG_A3_TRONG", 0.5 * S, true);

  const provDisplayName = cleanText((state.summary?.provinces || []).find((x) => x.slug === slug)?.name || slug).toUpperCase();
  const titleStr = isCropped
    ? (slug !== "all" ? `SƠ ĐỒ LƯỚI ĐIỆN TỈNH ${provDisplayName} (TRÍCH VÙNG)` : "SƠ ĐỒ LƯỚI ĐIỆN VIỆT NAM (TRÍCH VÙNG)")
    : (isolate ? `SƠ ĐỒ LƯỚI ĐIỆN TỈNH ${provDisplayName}` : "SƠ ĐỒ LƯỚI ĐIỆN VIỆT NAM 500/220/110kV");
  const subStr = `TỶ LỆ 1 : ${(S * 1000).toLocaleString("vi-VN")}   |   KHỔ GIẤY A3 NGANG (420x297mm)   |   UTM 48N (WGS84)`;

  // Top-left large title inside A3 frame (Times New Roman, full Vietnamese diacritics)
  addText(iMinX + 6 * S, iMaxY - 11.5 * S, 6.2 * S, titleStr, "CHU_GIAI", false);
  addText(iMinX + 6 * S, iMaxY - 17.5 * S, 2.4 * S, subStr, "CHU_GIAI", false);

  // Compact 3-column Legend table at bottom-left corner matching the web map (Hạng mục | Hiện trạng | 2026-2030)
  const bxW = 92 * S, bxH = 68 * S;
  const bxX = iMinX + 3 * S, bxY = iMinY + 3 * S;
  const c1 = bxX + 46 * S, c2 = bxX + 69 * S; // column dividers
  addPoly([[bxX, bxY], [bxX + bxW, bxY], [bxX + bxW, bxY + bxH], [bxX, bxY + bxH]], "KHUNG_A3_TRONG", 0.3 * S, true);
  addPoly([[bxX, bxY + bxH - 7 * S], [bxX + bxW, bxY + bxH - 7 * S]], "KHUNG_A3_TRONG", 0.25 * S, false);
  addPoly([[c1, bxY], [c1, bxY + bxH]], "KHUNG_A3_TRONG", 0.18 * S, false);
  addPoly([[c2, bxY], [c2, bxY + bxH]], "KHUNG_A3_TRONG", 0.18 * S, false);

  addText(bxX + 3 * S, bxY + bxH - 5.0 * S, 1.8 * S, "Hạng mục", "CHU_GIAI");
  addText((c1 + c2) / 2, bxY + bxH - 5.0 * S, 1.7 * S, "Hiện trạng", "CHU_GIAI", true);
  addText((c2 + bxX + bxW) / 2, bxY + bxH - 5.0 * S, 1.7 * S, "2026-2030", "CHU_GIAI", true);

  const xHT = (c1 + c2) / 2, xQH = (c2 + bxX + bxW) / 2, halfSeg = 6.5 * S, sqR = 1.4 * S;
  const legendRows = [
    ["line", "500KV_DZ", w500, "Đường dây 500kV"],
    ["line", "220KV_DZ", w220, "Đường dây 220kV"],
    ["line", "110KV_DZ", w110, "Đường dây 110kV"],
    ["sub", "500KV_TBA", 1.5 * S, "Trạm biến áp 500kV"],
    ["sub", "220KV_TBA", 1.3 * S, "Trạm biến áp 220kV"],
    ["sub", "110KV_TBA", 1.1 * S, "Trạm biến áp 110kV"],
    ["solar", "110KV_TBA", sqR, "NMĐ Mặt trời"],
    ["hydro", "110KV_TBA", sqR, "NMĐ Thủy điện"],
    ["wind", "110KV_TBA", sqR, "NMĐ Gió"],
    ["thermal", "110KV_TBA", sqR, "NMĐ Nhiệt điện"],
    ["biomass", "110KV_TBA", sqR, "NMĐ ĐR, ĐSK"],
  ];
  legendRows.forEach(([kind, lay, sz, lbl], idx) => {
    const yy = bxY + bxH - (11.2 + idx * 5.2) * S;
    const ym = yy + 0.8 * S;
    addText(bxX + 3 * S, yy, 1.5 * S, lbl, "CHU_GIAI");
    if (kind === "line") {
      addPoly([[xHT - halfSeg, ym], [xHT + halfSeg, ym]], lay, sz, false);
      addPoly([[xQH - halfSeg, ym], [xQH + halfSeg, ym]], lay, sz, false, "DASHED");
    } else if (kind === "sub") {
      addFilledDot(xHT, ym, sz, lay);
      addHalfDot(xQH, ym, sz, lay);
    } else {
      drawPlantDxf(xHT, ym, sz, kind, false, lay, 0.25 * S);
      drawPlantDxf(xQH, ym, sz, kind, true, lay, 0.25 * S);
    }
  });

  const iw = iMaxX - iMinX, ih = iMaxY - iMinY;
  const imgPx = iw / 2000.0; // exact UTM meters per pixel for 2000 x 1385 px inner A3 image
  const finalDxf = tplText
    .replace(/__PNG_FILE__/g, pngName)
    .replace(/__LTSCALE__/g, (S * 3.0).toFixed(2))
    .replace(/__IMG_X__/g, iMinX.toFixed(2))
    .replace(/__IMG_Y__/g, iMinY.toFixed(2))
    .replace(/__IMG_PX__/g, imgPx.toFixed(6))
    .replace("__ENTITIES__", out.join("\n"));

  const dlBlob = (blob, filename) => {
    const u = URL.createObjectURL(blob);
    const el = document.createElement("a");
    el.href = u;
    el.download = filename;
    el.click();
    setTimeout(() => URL.revokeObjectURL(u), 2000);
  };

  dlBlob(new Blob([finalDxf], { type: "application/dxf" }), `${baseName}.dxf`);

  // Download World_Topo_Map PNG (exact UTM 48N, matching default web Topo basemap)
  try {
    const imgUrl = `https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/export?bbox=${iMinX.toFixed(2)},${iMinY.toFixed(2)},${iMaxX.toFixed(2)},${iMaxY.toFixed(2)}&bboxSR=32648&imageSR=32648&size=2000,1385&format=png&f=image`;
    const resp = await fetch(imgUrl);
    if (resp.ok) dlBlob(await resp.blob(), pngName);
  } catch (err) {
    console.warn("Could not export Vietnam basemap PNG:", err);
  }
}

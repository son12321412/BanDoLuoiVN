/* Shared geometry, projection & province-connectivity helpers (loaded before app.js) */

function getPolyRings(feat) {
  const g = feat?.geometry;
  if (!g) return [];
  if (g.type === "Polygon") return [g.coordinates[0]];
  if (g.type === "MultiPolygon") return g.coordinates.map((p) => p[0]);
  return [];
}

function ptInRing(lon, lat, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1];
    if ((yi > lat) !== (yj > lat) && lon < ((xj - xi) * (lat - yi)) / ((yj - yi) || 1e-12) + xi) inside = !inside;
  }
  return inside;
}

function rdpUtm(pts, eps) {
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
  return maxD > eps
    ? [...rdpUtm(pts.slice(0, idx + 1), eps).slice(0, -1), ...rdpUtm(pts.slice(idx), eps)]
    : [pts[0], pts[pts.length - 1]];
}

/**
 * Compute all line IDs & neighboring substation/plant IDs connected to a selected province
 * (lines leaving into neighboring provinces up to ~65 km buffer + stations within 1.2 km of those lines).
 */
function computeProvinceConnectedIds(slug, state, allSubs, allPlannedLines) {
  if (!slug || slug === "all") return { lineIds: [], nodeIds: [] };
  const provFeat = (state.provincesGeo?.features || []).find((f) => f.properties?.slug === slug);
  const rings = getPolyRings(provFeat);
  if (!rings.length) return { lineIds: [], nodeIds: [] };

  let minLon = Infinity, minLat = Infinity, maxLon = -Infinity, maxLat = -Infinity;
  rings.forEach((r) => r.forEach(([lo, la]) => {
    if (lo < minLon) minLon = lo;
    if (la < minLat) minLat = la;
    if (lo > maxLon) maxLon = lo;
    if (la > maxLat) maxLat = la;
  }));
  // ~65 km geographic buffer around province bbox so outgoing tie-lines reach neighboring province hubs without traversing the whole country
  const buf = 0.6;
  const inBuf = (lo, la) => lo >= minLon - buf && lo <= maxLon + buf && la >= minLat - buf && la <= maxLat + buf;
  const inProv = (lo, la) =>
    lo >= minLon && lo <= maxLon && la >= minLat && la <= maxLat && rings.some((r) => ptInRing(lo, la, r));

  const candLines = [];
  const addLines = (arr) => {
    (arr || []).forEach((f) => {
      const coords = f.geometry?.coordinates;
      const id = f.properties?.id;
      if (!id || !coords || coords.length < 2) return;
      if (!coords.some(([lo, la]) => inBuf(lo, la))) return;
      const touches = f.properties?.province_slug === slug || coords.some(([lo, la]) => inProv(lo, la));
      candLines.push({
        id,
        kv: Number(f.properties?.voltage_kv) || 220,
        coords,
        endA: coords[0],
        endB: coords[coords.length - 1],
        connected: touches,
      });
    });
  };
  addLines(state.linesGeo?.features);
  addLines(allPlannedLines);

  // Propagate up to 4 hops along contiguous same-voltage segments within the neighbor buffer (~250m endpoint tolerance)
  const nearDeg = (a, b) => Math.abs(a[0] - b[0]) <= 0.0028 && Math.abs(a[1] - b[1]) <= 0.0028;
  let changed = true, hops = 0;
  while (changed && hops < 4) {
    changed = false;
    hops++;
    const activeEnds = [];
    for (const ln of candLines) {
      if (!ln.connected) continue;
      if (inBuf(ln.endA[0], ln.endA[1])) activeEnds.push({ pt: ln.endA, kv: ln.kv });
      if (inBuf(ln.endB[0], ln.endB[1])) activeEnds.push({ pt: ln.endB, kv: ln.kv });
    }
    for (const ln of candLines) {
      if (ln.connected) continue;
      if (activeEnds.some((ae) => ae.kv === ln.kv && (nearDeg(ae.pt, ln.endA) || nearDeg(ae.pt, ln.endB)))) {
        ln.connected = true;
        changed = true;
      }
    }
  }

  const lineIds = [];
  const connPts = [];
  for (const ln of candLines) {
    if (!ln.connected) continue;
    lineIds.push(ln.id);
    // Sample vertices (every point for short lines, every 2nd for very dense lines) for fast station matching
    const step = ln.coords.length > 40 ? 2 : 1;
    for (let i = 0; i < ln.coords.length; i += step) {
      const c = ln.coords[i];
      if (inBuf(c[0], c[1])) connPts.push({ lo: c[0], la: c[1], kv: ln.kv });
    }
    const last = ln.coords[ln.coords.length - 1];
    if (inBuf(last[0], last[1])) connPts.push({ lo: last[0], la: last[1], kv: ln.kv });
  }

  // Keep neighboring substations & power plants within ~1.3 km (~0.012 deg) of any outgoing connected line
  const nodeIds = [];
  const checkNode = (f, matchKv) => {
    const p = f.properties || {};
    if (!p.id || p.province_slug === slug) return;
    const c = f.geometry?.coordinates;
    if (!c || typeof c[0] !== "number" || !inBuf(c[0], c[1])) return;
    const kv = Number(p.voltage_kv) || 0;
    for (const cp of connPts) {
      if (matchKv && kv && cp.kv !== kv) continue;
      if (Math.abs(cp.lo - c[0]) <= 0.012 && Math.abs(cp.la - c[1]) <= 0.012) {
        nodeIds.push(p.id);
        return;
      }
    }
  };
  (allSubs || []).forEach((f) => checkNode(f, true));
  (state.plantsGeo?.features || []).forEach((f) => checkNode(f, false));
  return { lineIds, nodeIds };
}

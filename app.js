/* global maplibregl */

const STORAGE_KEY = "vn_power_planned_v1";
const STORAGE_LINES_KEY = "vn_power_planned_lines_v1";
const STORAGE_MOVED_KEY = "vn_power_moved_v1";
const STORAGE_NAMES_KEY = "vn_power_names_v1";
const STORAGE_PROPS_KEY = "vn_power_props_v1";
const STORAGE_EDITED_PROVS_KEY = "vn_power_edited_provs_v1";
const STORAGE_EDIT_LOG_KEY = "vn_power_edit_log_v1";
const STORAGE_DELETED_KEY = "vn_power_deleted_v1";

const BASEMAPS = {
  topo: {
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
    ],
    attribution: "© Esri, HERE, Garmin, © OpenStreetMap contributors",
  },
  positron: {
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    ],
    overlayTiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
    ],
    attribution: "© Esri, HERE, Garmin, © OpenStreetMap contributors",
  },
  dark: {
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    ],
    overlayTiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
    ],
    attribution: "© Esri, HERE, Garmin, © OpenStreetMap contributors",
  },
  osm: {
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    attribution: "© OpenStreetMap contributors",
  },
  opentopo: {
    tiles: [
      "https://a.tile.opentopomap.org/{z}/{x}/{y}.png",
      "https://b.tile.opentopomap.org/{z}/{x}/{y}.png",
      "https://c.tile.opentopomap.org/{z}/{x}/{y}.png",
    ],
    attribution: "© OpenStreetMap contributors, SRTM | Style: © OpenTopoMap (CC-BY-SA)",
  },
  osm_hot: {
    tiles: [
      "https://a.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
      "https://b.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
      "https://c.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
    ],
    attribution: "© OpenStreetMap contributors, Humanitarian OpenStreetMap Team",
  },
  gray_clean: {
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    ],
    attribution: "© Esri, HERE, Garmin, © OpenStreetMap contributors",
  },
  satellite: {
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    ],
    attribution: "Tiles © Esri",
  },
};

const state = {
  provincesGeo: null,
  communesGeo: null,
  substationsGeo: null,
  linesGeo: null,
  plannedLinesGeo: null,
  plantsGeo: null,
  summary: null,
  plannedFeatures: [],
  userPlannedLines: [],
  nameOverrides: {},
  propOverrides: {},
  editedProvinces: {},
  editLog: [],
  deletedIds: [],
  deletedCache: {},
  undoStack: [],
  baseFeatureCache: {},
  selectedFeature: null,
  clipboardFeature: null,
  lastMouseLngLat: null,
  osnapEnabled: true,
  activeSnap: null,
  lastServerSyncAt: null,
  selectedProvince: "all",
  isolateProvince: true,
  show500: true,
  show220: true,
  show110: true,
  showSubstations: true,
  showLines: true,
  showPlantSolar: true,
  showPlantHydro: true,
  showPlantWind: true,
  showPlantThermal: true,
  showPlantBiomass: true,
  showProvinces: true,
  showPlanned: true,
  basemap: "topo",
  addPlannedMode: false,
  movePlannedId: null,
  dragEditMode: false,
  selectedEditLine: null, // { sourceName, feature }
  drawLineMode: false,
  draftLineCoords: [],
  coordAuditMode: false,
  pendingLngLat: null,
};

function wgs84ToUtm48n(lon, lat) {
  const a = 6378137.0, f = 1 / 298.257223563, k0 = 0.9996;
  const e2 = f * (2 - f), ep2 = e2 / (1 - e2), lon0 = (105.0 * Math.PI) / 180;
  const phi = (lat * Math.PI) / 180, lam = (lon * Math.PI) / 180;
  const sp = Math.sin(phi), cp = Math.cos(phi), tp = Math.tan(phi);
  const N = a / Math.sqrt(1 - e2 * sp * sp), T = tp * tp, C = ep2 * cp * cp, A = cp * (lam - lon0);
  const M = a * (
    (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi
    - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * Math.sin(2 * phi)
    + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * Math.sin(4 * phi)
    - (35 * e2 ** 3 / 3072) * Math.sin(6 * phi)
  );
  const x = 500000 + k0 * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A ** 5 / 120);
  const y = k0 * (M + N * tp * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24 + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A ** 6 / 720));
  return [x, y];
}

function utm48nToWgs84(x, y) {
  const a = 6378137.0, f = 1 / 298.257223563, k0 = 0.9996;
  const e2 = f * (2 - f), ep2 = e2 / (1 - e2), e1 = (1 - Math.sqrt(1 - e2)) / (1 + Math.sqrt(1 - e2));
  const M = y / k0;
  const mu = M / (a * (1 - e2 / 4 - (3 * e2 * e2) / 64 - (5 * e2 ** 3) / 256));
  const phi1 = mu + ((3 * e1) / 2 - (27 * e1 ** 3) / 32) * Math.sin(2 * mu)
    + ((21 * e1 * e1) / 16 - (55 * e1 ** 4) / 32) * Math.sin(4 * mu)
    + ((151 * e1 ** 3) / 96) * Math.sin(6 * mu)
    + ((1097 * e1 ** 4) / 512) * Math.sin(8 * mu);
  const sinP = Math.sin(phi1), cosP = Math.cos(phi1), tanP = Math.tan(phi1);
  const N1 = a / Math.sqrt(1 - e2 * sinP * sinP);
  const T1 = tanP * tanP, C1 = ep2 * cosP * cosP;
  const R1 = (a * (1 - e2)) / Math.pow(1 - e2 * sinP * sinP, 1.5);
  const D = (x - 500000.0) / (N1 * k0);
  const lat = phi1 - ((N1 * tanP) / R1) * ((D * D) / 2 - ((5 + 3 * T1 + 10 * C1 - 4 * C1 * C1 - 9 * ep2) * D ** 4) / 24 + ((61 + 90 * T1 + 298 * C1 + 45 * T1 * T1 - 252 * ep2 - 3 * C1 * C1) * D ** 6) / 720);
  const lon = (105.0 * Math.PI) / 180 + (D - ((1 + 2 * T1 + C1) * D ** 3) / 6 + ((5 - 2 * C1 + 28 * T1 - 3 * C1 * C1 + 8 * ep2 + 24 * T1 * T1) * D ** 5) / 120) / cosP;
  return [(lon * 180) / Math.PI, (lat * 180) / Math.PI];
}

function haversineKm(lon1, lat1, lon2, lat2) {
  const r = 6371, rad = Math.PI / 180;
  const dp = (lat2 - lat1) * rad, dl = (lon2 - lon1) * rad;
  const a = Math.sin(dp / 2) ** 2 + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dl / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(a));
}

const PLANT_LABELS = {
  solar: "NMĐ Mặt trời",
  hydro: "NMĐ Thủy điện",
  biomass: "NMĐ ĐR, ĐSK",
  wind: "NMĐ Gió",
  thermal: "NMĐ Nhiệt điện / Khác",
};

function makeCanvasIcon(drawFn, size = 32) {
  const c = document.createElement("canvas");
  c.width = size;
  c.height = size;
  const ctx = c.getContext("2d");
  drawFn(ctx, size);
  return ctx.getImageData(0, 0, size, size);
}

function registerMapSymbols() {
  // Substations: solid circle (Hiện trạng) & left-half filled circle (2026-2030)
  const subSpecs = [
    ["500", "#00d400", "#006600"],
    ["220", "#ef0000", "#8b0000"],
    ["110", "#1d4ed8", "#1e3a8a"],
  ];
  subSpecs.forEach(([kv, fill, stroke]) => {
    map.addImage(`sub-${kv}-existing`, makeCanvasIcon((ctx, s) => {
      const r = s * 0.38;
      ctx.beginPath();
      ctx.arc(s / 2, s / 2, r, 0, Math.PI * 2);
      ctx.fillStyle = fill;
      ctx.fill();
      ctx.lineWidth = 2.4;
      ctx.strokeStyle = stroke;
      ctx.stroke();
    }), { pixelRatio: 2 });

    map.addImage(`sub-${kv}-planned`, makeCanvasIcon((ctx, s) => {
      const cx = s / 2, cy = s / 2, r = s * 0.38;
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fillStyle = "#ffffff";
      ctx.fill();
      // Left half filled
      ctx.beginPath();
      ctx.arc(cx, cy, r, Math.PI / 2, (Math.PI * 3) / 2);
      ctx.closePath();
      ctx.fillStyle = fill;
      ctx.fill();
      // Vertical divider + outer border
      ctx.beginPath();
      ctx.moveTo(cx, cy - r);
      ctx.lineTo(cx, cy + r);
      ctx.arc(cx, cy, r, Math.PI / 2, (Math.PI * 5) / 2);
      ctx.lineWidth = 2.4;
      ctx.strokeStyle = stroke;
      ctx.stroke();
    }), { pixelRatio: 2 });
  });

  // Power plants: exact geometric symbols synced 1:1 with exported DXF (colored by voltage: 500 green, 220 red, 110 blue)
  const sq = (s) => [s * 0.16, s * 0.16, s * 0.68, s * 0.68];
  const kvColors = [
    ["500", "#00b800", "#006600"],
    ["220", "#ef0000", "#8b0000"],
    ["110", "#1d4ed8", "#1e3a8a"],
  ];

  // 1. Solar (NMĐ Mặt trời): hollow square + center filled dot (existing) / vertical half-filled (planned)
  const drawSolar = (ctx, s, col, _dark, planned) => {
    const [x, y, w, h] = sq(s);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(x, y, w, h);
    if (planned) {
      ctx.fillStyle = col;
      ctx.fillRect(x, y, w / 2, h);
    }
    ctx.strokeStyle = col;
    ctx.lineWidth = 2.4;
    ctx.strokeRect(x, y, w, h);
    ctx.beginPath();
    ctx.arc(s / 2, s / 2, s * 0.15, 0, Math.PI * 2);
    ctx.fillStyle = col;
    ctx.fill();
  };

  // 2. Hydro (NMĐ Thủy điện): hollow square (existing) / diagonal half-filled (planned)
  const drawHydro = (ctx, s, col, _dark, planned) => {
    const [x, y, w, h] = sq(s);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(x, y, w, h);
    if (planned) {
      ctx.beginPath();
      ctx.moveTo(x, y); ctx.lineTo(x + w, y + h); ctx.lineTo(x, y + h); ctx.closePath();
      ctx.fillStyle = col; ctx.fill();
    }
    ctx.strokeStyle = col;
    ctx.lineWidth = 2.5;
    ctx.strokeRect(x, y, w, h);
  };

  // 3. Wind (NMĐ Gió): circle + 3 turbine blades
  const drawWind = (ctx, s, col, _dark, planned) => {
    const cx = s / 2, cy = s / 2;
    ctx.beginPath(); ctx.arc(cx, cy, s * 0.38, 0, Math.PI * 2);
    ctx.fillStyle = "#ffffff"; ctx.fill();
    ctx.lineWidth = 2.3; ctx.strokeStyle = col;
    if (planned) ctx.setLineDash([4, 2]);
    ctx.stroke(); ctx.setLineDash([]);
    for (let i = 0; i < 3; i++) {
      const ang = -Math.PI / 2 + (i * 2 * Math.PI) / 3;
      ctx.beginPath(); ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(ang) * s * 0.3, cy + Math.sin(ang) * s * 0.3);
      ctx.strokeStyle = col; ctx.lineWidth = 2.3; ctx.lineCap = "round"; ctx.stroke();
    }
  };

  // 4. Thermal (NMĐ Nhiệt điện): hollow square + bottom-left to top-right diagonal line
  const drawThermal = (ctx, s, col, _dark, planned) => {
    const [x, y, w, h] = sq(s);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(x, y, w, h);
    if (planned) {
      ctx.fillStyle = col; ctx.globalAlpha = 0.35; ctx.fillRect(x, y + h / 2, w, h / 2); ctx.globalAlpha = 1;
    }
    ctx.strokeStyle = col; ctx.lineWidth = 2.4; ctx.strokeRect(x, y, w, h);
    ctx.beginPath(); ctx.moveTo(x, y + h); ctx.lineTo(x + w, y);
    ctx.strokeStyle = col; ctx.lineWidth = 2.0; ctx.stroke();
  };

  // 5. Biomass / Waste (NMĐ ĐR, ĐSK): hollow square (existing) / bottom-half filled (planned)
  const drawBiomass = (ctx, s, col, _dark, planned) => {
    const [x, y, w, h] = sq(s);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(x, y, w, h);
    if (planned) {
      ctx.fillStyle = col; ctx.fillRect(x, y + h / 2, w, h / 2);
    }
    ctx.strokeStyle = col; ctx.lineWidth = 2.5; ctx.strokeRect(x, y, w, h);
  };

  const plantDrawers = { solar: drawSolar, hydro: drawHydro, wind: drawWind, thermal: drawThermal, biomass: drawBiomass };
  Object.entries(plantDrawers).forEach(([ptype, fn]) => {
    kvColors.forEach(([kv, col, dark]) => {
      map.addImage(`plant-${ptype}-${kv}-existing`, makeCanvasIcon((ctx, s) => fn(ctx, s, col, dark, false)), { pixelRatio: 2 });
      map.addImage(`plant-${ptype}-${kv}-planned`, makeCanvasIcon((ctx, s) => fn(ctx, s, col, dark, true)), { pixelRatio: 2 });
    });
    map.addImage(`plant-${ptype}-existing`, makeCanvasIcon((ctx, s) => fn(ctx, s, "#1d4ed8", "#1e3a8a", false)), { pixelRatio: 2 });
    map.addImage(`plant-${ptype}-planned`, makeCanvasIcon((ctx, s) => fn(ctx, s, "#1d4ed8", "#1e3a8a", true)), { pixelRatio: 2 });
  });
}

function syncPlantVoltagesFromSubs() {
  const subs = state.substationsGeo?.features || [];
  const plants = state.plantsGeo?.features || [];
  plants.forEach((pf) => {
    let kv = inferPlantKv(pf);
    const [plo, pla] = pf.geometry.coordinates;
    for (const sf of subs) {
      const [slo, sla] = sf.geometry.coordinates;
      if (Math.abs(plo - slo) < 0.02 && Math.abs(pla - sla) < 0.02 && haversineKm(plo, pla, slo, sla) < 1.8) {
        const skv = Number(sf.properties.voltage_kv) || 110;
        if (skv > kv) kv = skv;
      }
    }
    pf.properties.voltage_kv = kv;
  });
}

function inferPlantKv(f) {
  const p = f.properties || {};
  const v = Number(p.voltage_kv || 0);
  if (v >= 500) return 500;
  if (v >= 220) return 220;
  if (v >= 110) return 110;
  const m = String(p.capacity || "").match(/(\d+(?:\.\d+)?)\s*(GW|MW)/i);
  if (m) {
    const mw = m[2].toUpperCase() === "GW" ? Number(m[1]) * 1000 : Number(m[1]);
    if (mw >= 500) return 500;
    if (mw >= 100) return 220;
  }
  return 110;
}

function normalizeVN(str) {
  return String(str || "")
    .replace(/Đ/g, "D")
    .replace(/đ/g, "d")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function loadPlannedFromStorage() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function savePlannedToStorage() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state.plannedFeatures));
}

function loadPlannedLinesFromStorage() {
  try {
    const raw = localStorage.getItem(STORAGE_LINES_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function savePlannedLinesToStorage() {
  localStorage.setItem(STORAGE_LINES_KEY, JSON.stringify(state.userPlannedLines));
}

function loadMovedOverrides() {
  try { return JSON.parse(localStorage.getItem(STORAGE_MOVED_KEY) || "{}"); } catch { return {}; }
}

function saveMovedOverride(id, coords, provinceSlug) {
  const mapObj = loadMovedOverrides();
  mapObj[id] = coords;
  localStorage.setItem(STORAGE_MOVED_KEY, JSON.stringify(mapObj));
  if (provinceSlug) markProvinceEdited(provinceSlug);
}

function loadNameOverrides() {
  try { return JSON.parse(localStorage.getItem(STORAGE_NAMES_KEY) || "{}"); } catch { return {}; }
}

function saveNameOverridesToStorage() {
  localStorage.setItem(STORAGE_NAMES_KEY, JSON.stringify(state.nameOverrides || {}));
}

function loadPropOverrides() {
  try { return JSON.parse(localStorage.getItem(STORAGE_PROPS_KEY) || "{}"); } catch { return {}; }
}

function savePropOverridesToStorage() {
  localStorage.setItem(STORAGE_PROPS_KEY, JSON.stringify(state.propOverrides || {}));
}

function applyPropOverrides() {
  const po = state.propOverrides || {};
  if (!Object.keys(po).length) return;
  [state.substationsGeo, state.plantsGeo, state.linesGeo].forEach((fc) => {
    (fc?.features || []).forEach((f) => {
      const ov = po[f.properties?.id];
      if (!ov) return;
      Object.assign(f.properties, ov, { edited: true });
      if (ov.voltage_kv) f.properties.voltage_label = `${ov.voltage_kv} kV`;
      if (ov.plant_type) f.properties.plant_label = PLANT_LABELS[ov.plant_type] || "Nguồn điện";
    });
  });
}

function loadEditedProvinces() {
  try { return JSON.parse(localStorage.getItem(STORAGE_EDITED_PROVS_KEY) || "{}"); } catch { return {}; }
}

function saveEditedProvincesToStorage() {
  localStorage.setItem(STORAGE_EDITED_PROVS_KEY, JSON.stringify(state.editedProvinces || {}));
}

function loadEditLog() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_EDIT_LOG_KEY) || "[]");
    return Array.isArray(raw) ? raw : [];
  } catch { return []; }
}

function saveEditLogToStorage() {
  localStorage.setItem(STORAGE_EDIT_LOG_KEY, JSON.stringify((state.editLog || []).slice(0, 300)));
}

function loadDeletedIds() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_DELETED_KEY) || "[]");
    return Array.isArray(raw) ? raw : [];
  } catch { return []; }
}

function saveDeletedIdsToStorage() {
  localStorage.setItem(STORAGE_DELETED_KEY, JSON.stringify([...new Set(state.deletedIds || [])]));
}

function applyDeletedIds() {
  const delSet = new Set(state.deletedIds || []);
  const targets = [
    ["substationsGeo", state.substationsGeo],
    ["plantsGeo", state.plantsGeo],
    ["linesGeo", state.linesGeo],
    ["plannedLinesGeo", state.plannedLinesGeo],
  ];
  // Restore any previously cached items that are no longer in deletedIds (e.g. after Ctrl+Z)
  Object.entries(state.deletedCache || {}).forEach(([id, entry]) => {
    if (delSet.has(id)) return;
    const fc = state[entry.fcKey];
    if (fc && Array.isArray(fc.features) && !fc.features.some((f) => f.properties?.id === id)) {
      fc.features.push(entry.feature);
    }
    delete state.deletedCache[id];
  });
  if (!delSet.size) return;
  targets.forEach(([fcKey, fc]) => {
    if (!fc || !Array.isArray(fc.features)) return;
    const kept = [];
    fc.features.forEach((f) => {
      const id = f.properties?.id;
      if (id && delSet.has(id)) {
        if (!state.deletedCache[id]) state.deletedCache[id] = { fcKey, feature: f };
      } else {
        kept.push(f);
      }
    });
    fc.features = kept;
  });
}

function cacheBaseFeature(feat) {
  const id = feat?.properties?.id;
  if (!id || state.baseFeatureCache[id]) return;
  state.baseFeatureCache[id] = {
    name: feat.properties.name,
    coords: JSON.parse(JSON.stringify(feat.geometry.coordinates)),
  };
}

function updateUndoBtnUi() {
  const btn = document.getElementById("undoEditBtn");
  if (!btn) return;
  const n = (state.undoStack || []).length;
  btn.disabled = n === 0;
  btn.textContent = n > 0 ? `↩️ Hoàn tác (${n}) · Ctrl+Z` : "↩️ Hoàn tác (Ctrl+Z)";
}

function pushUndoSnapshot(label) {
  state.undoStack = state.undoStack || [];
  state.undoStack.push({
    label: label || "chỉnh sửa",
    plannedFeatures: JSON.parse(JSON.stringify(state.plannedFeatures || [])),
    userPlannedLines: JSON.parse(JSON.stringify(state.userPlannedLines || [])),
    nameOverrides: JSON.parse(JSON.stringify(state.nameOverrides || {})),
    propOverrides: JSON.parse(JSON.stringify(state.propOverrides || {})),
    movedOverrides: JSON.parse(JSON.stringify(loadMovedOverrides() || {})),
    editLog: JSON.parse(JSON.stringify(state.editLog || [])),
    deletedIds: [...(state.deletedIds || [])],
  });
  if (state.undoStack.length > 30) state.undoStack.shift();
  updateUndoBtnUi();
}

function performUndo() {
  if (!state.undoStack || !state.undoStack.length) return;
  const snap = state.undoStack.pop();
  state.plannedFeatures = snap.plannedFeatures;
  state.userPlannedLines = snap.userPlannedLines;
  state.nameOverrides = snap.nameOverrides;
  state.propOverrides = snap.propOverrides || {};
  state.editLog = snap.editLog;
  state.deletedIds = Array.isArray(snap.deletedIds) ? snap.deletedIds : [];
  localStorage.setItem(STORAGE_MOVED_KEY, JSON.stringify(snap.movedOverrides || {}));
  savePlannedToStorage();
  savePlannedLinesToStorage();
  saveNameOverridesToStorage();
  savePropOverridesToStorage();
  saveEditLogToStorage();
  saveDeletedIdsToStorage();
  applyDeletedIds();

  // Restore any cached base OSM features back to original before re-applying overrides
  [state.substationsGeo, state.plantsGeo, state.linesGeo, state.plannedLinesGeo].forEach((fc) => {
    (fc?.features || []).forEach((f) => {
      const base = state.baseFeatureCache[f.properties?.id];
      if (!base) return;
      f.properties.name = base.name;
      f.geometry.coordinates = JSON.parse(JSON.stringify(base.coords));
      f.properties.edited = false;
      if (f.geometry.type === "LineString") f.properties.length_km = calcLineLengthKm(f.geometry.coordinates);
    });
  });
  applyMovedOverrides();
  applyNameOverrides();
  applyPropOverrides();

  map.getSource("substations")?.setData(state.substationsGeo);
  map.getSource("plants")?.setData(state.plantsGeo);
  map.getSource("lines")?.setData(state.linesGeo);
  map.getSource("planned")?.setData({ type: "FeatureCollection", features: state.plannedFeatures });
  syncPlannedLinesSource();
  syncEditedProvincesVisuals();
  updateStatsAndList();
  updateUndoBtnUi();
  if (activePopup) activePopup.remove();

  const stEl = document.getElementById("saveEditsStatus");
  if (stEl) {
    stEl.style.color = "#0369a1";
    stEl.textContent = `↩️ Đã hoàn tác: ${snap.label}`;
    stEl.classList.remove("hidden");
  }
}

function updateCopyPasteUi() {
  const pasteBtn = document.getElementById("pasteFeatBtn");
  if (pasteBtn) pasteBtn.disabled = !state.clipboardFeature;
}

function copySelectedFeature(featOverride = null) {
  const src = featOverride || state.selectedFeature;
  if (!src || !src.geometry) {
    const stEl = document.getElementById("saveEditsStatus");
    if (stEl) {
      stEl.style.color = "#b45309";
      stEl.textContent = "Hãy click chọn 1 TBA / Nguồn / ĐZ trước khi Copy.";
      stEl.classList.remove("hidden");
    }
    return false;
  }
  state.clipboardFeature = JSON.parse(JSON.stringify(src));
  updateCopyPasteUi();
  const stEl = document.getElementById("saveEditsStatus");
  if (stEl) {
    stEl.style.color = "#0369a1";
    stEl.textContent = `📋 Đã copy "${src.properties?.name || "phần tử"}" · Di chuột & bấm Ctrl+V để dán`;
    stEl.classList.remove("hidden");
  }
  return true;
}

function deleteSelectedFeature(featOverride = null) {
  const feat = featOverride || state.selectedFeature;
  if (!feat || !feat.properties) {
    const stEl = document.getElementById("saveEditsStatus");
    if (stEl) {
      stEl.style.color = "#b45309";
      stEl.textContent = "Hãy click chọn 1 TBA / Nguồn / ĐZ trước khi nhấn Delete.";
      stEl.classList.remove("hidden");
    }
    return false;
  }
  const p = feat.properties;
  const id = p.id;
  const isLine = feat.geometry?.type === "LineString";
  const isPlant = p.feature_kind === "plant" || Boolean(p.plant_type);
  const coord = isLine ? lineMidpoint(feat.geometry.coordinates) : feat.geometry?.coordinates;

  pushUndoSnapshot(`xóa "${p.name || "phần tử"}"`);

  const inUserLines = state.userPlannedLines.some((x) => x.properties?.id === id);
  const inUserPts = state.plannedFeatures.some((x) => x.properties?.id === id);
  if (inUserLines) {
    state.userPlannedLines = state.userPlannedLines.filter((x) => x.properties?.id !== id);
    savePlannedLinesToStorage();
    syncPlannedLinesSource();
  } else if (inUserPts) {
    state.plannedFeatures = state.plannedFeatures.filter((x) => x.properties?.id !== id);
    savePlannedToStorage();
    map.getSource("planned")?.setData({ type: "FeatureCollection", features: state.plannedFeatures });
  } else if (id) {
    state.deletedIds = [...new Set([...(state.deletedIds || []), id])];
    saveDeletedIdsToStorage();
    applyDeletedIds();
    map.getSource("substations")?.setData(state.substationsGeo);
    map.getSource("plants")?.setData(state.plantsGeo);
    map.getSource("lines")?.setData(state.linesGeo);
    syncPlannedLinesSource();
  }

  recordEditLog({
    action: "delete",
    kind: isLine ? "ĐZ" : isPlant ? "Nguồn" : "TBA",
    id: id || "",
    name: p.name || "",
    detail: `Đã xóa ${p.name || "phần tử"}`,
    province: p.province || "",
    coords: coord || null,
  });
  state.selectedFeature = null;
  if (activePopup) { activePopup.remove(); activePopup = null; }
  updateStatsAndList();
  return true;
}

function pasteClipboardFeature() {
  const src = state.clipboardFeature;
  if (!src || !src.geometry) return false;
  const p = src.properties || {};
  const isLine = src.geometry.type === "LineString";
  const target = state.lastMouseLngLat
    ? [Number(state.lastMouseLngLat.lng.toFixed(6)), Number(state.lastMouseLngLat.lat.toFixed(6))]
    : null;

  pushUndoSnapshot(`dán "${p.name || "phần tử"}"`);

  if (isLine) {
    const origCoords = src.geometry.coordinates;
    const mid = lineMidpoint(origCoords) || origCoords[0];
    const dest = target || [Number((mid[0] + 0.02).toFixed(6)), Number((mid[1] + 0.02).toFixed(6))];
    const dx = dest[0] - mid[0], dy = dest[1] - mid[1];
    const newCoords = origCoords.map(([x, y]) => [Number((x + dx).toFixed(6)), Number((y + dy).toFixed(6))]);
    const kv = Number(p.voltage_kv) || 220;
    const newFeat = {
      type: "Feature",
      geometry: { type: "LineString", coordinates: newCoords },
      properties: {
        ...p,
        id: `copy_ln_${Date.now()}`,
        name: `${p.name || `ĐZ ${kv}kV`} (bản sao)`,
        voltage_kv: kv,
        circuits: p.circuits || "2",
        length_km: calcLineLengthKm(newCoords),
        status: p.status || "planned",
        user_added: true,
        edited: true,
      },
    };
    state.userPlannedLines.push(newFeat);
    savePlannedLinesToStorage();
    syncPlannedLinesSource();
    const newMid = lineMidpoint(newCoords);
    recordEditLog({
      action: "add",
      kind: `ĐZ ${kv}kV`,
      id: newFeat.properties.id,
      name: newFeat.properties.name,
      detail: `Dán ĐZ ${kv}kV: ${newFeat.properties.name} (${newFeat.properties.length_km} km)`,
      province: newFeat.properties.province || "",
      coords: newMid,
    });
    updateStatsAndList();
    if (newMid) showFeaturePopup(newFeat, { lng: newMid[0], lat: newMid[1] });
  } else {
    const orig = src.geometry.coordinates;
    const dest = target || [Number((orig[0] + 0.015).toFixed(6)), Number((orig[1] + 0.015).toFixed(6))];
    const kv = Number(p.voltage_kv) || 110;
    const isPlant = p.feature_kind === "plant" || Boolean(p.plant_type);
    const status = p.status === "existing" ? "existing" : "planned";
    const iconId = p.icon_id || (isPlant ? `plant-${p.plant_type || "thermal"}-${kv}-${status}` : `sub-${kv}-${status}`);
    const newFeat = {
      type: "Feature",
      geometry: { type: "Point", coordinates: dest },
      properties: {
        ...p,
        id: `copy_pt_${Date.now()}`,
        feature_kind: isPlant ? "plant" : "substation",
        icon_id: iconId,
        name: `${p.name || "Công trình"} (bản sao)`,
        voltage_kv: kv,
        voltage_label: `${kv} kV`,
        status,
        user_added: true,
        edited: true,
      },
    };
    state.plannedFeatures.push(newFeat);
    savePlannedToStorage();
    map.getSource("planned")?.setData({ type: "FeatureCollection", features: state.plannedFeatures });
    recordEditLog({
      action: "add",
      kind: isPlant ? `Nguồn ${kv}kV` : `TBA ${kv}kV`,
      id: newFeat.properties.id,
      name: newFeat.properties.name,
      detail: `Dán ${status === "existing" ? "Hiện trạng" : "Quy hoạch"}: ${newFeat.properties.name}`,
      province: newFeat.properties.province || "",
      coords: dest,
    });
    updateStatsAndList();
    showFeaturePopup(newFeat, { lng: dest[0], lat: dest[1] });
  }
  return true;
}

function deleteSelectedFeature(featOverride = null) {
  const feat = featOverride || state.selectedFeature;
  if (!feat || !feat.properties) {
    const stEl = document.getElementById("saveEditsStatus");
    if (stEl) {
      stEl.style.color = "#b45309";
      stEl.textContent = "Hãy click chọn 1 TBA / Nguồn / ĐZ trước khi nhấn Delete.";
      stEl.classList.remove("hidden");
    }
    return false;
  }
  const p = feat.properties;
  const id = p.id;
  const isLine = feat.geometry?.type === "LineString";
  const isPlant = p.feature_kind === "plant" || Boolean(p.plant_type);
  const coord = isLine ? lineMidpoint(feat.geometry.coordinates) : feat.geometry?.coordinates;

  pushUndoSnapshot(`xóa "${p.name || "phần tử"}"`);

  const inUserLines = state.userPlannedLines.some((x) => x.properties?.id === id);
  const inUserPts = state.plannedFeatures.some((x) => x.properties?.id === id);
  if (inUserLines) {
    state.userPlannedLines = state.userPlannedLines.filter((x) => x.properties?.id !== id);
    savePlannedLinesToStorage();
    syncPlannedLinesSource();
  } else if (inUserPts) {
    state.plannedFeatures = state.plannedFeatures.filter((x) => x.properties?.id !== id);
    savePlannedToStorage();
    map.getSource("planned")?.setData({ type: "FeatureCollection", features: state.plannedFeatures });
  } else if (id) {
    state.deletedIds = [...new Set([...(state.deletedIds || []), id])];
    saveDeletedIdsToStorage();
    applyDeletedIds();
    map.getSource("substations")?.setData(state.substationsGeo);
    map.getSource("plants")?.setData(state.plantsGeo);
    map.getSource("lines")?.setData(state.linesGeo);
    syncPlannedLinesSource();
  }

  recordEditLog({
    action: "delete",
    kind: isLine ? "ĐZ" : isPlant ? "Nguồn" : "TBA",
    id: id || "",
    name: p.name || "",
    detail: `Đã xóa ${p.name || "phần tử"}`,
    province: p.province || "",
    coords: coord || null,
  });
  state.selectedFeature = null;
  if (activePopup) { activePopup.remove(); activePopup = null; }
  updateStatsAndList();
  return true;
}

function dedupeEditLogByElement(list) {
  // Keep only the latest edit per feature id (preserve chronological newest-first order)
  const sorted = [...(list || [])].sort((a, b) => (b.at || "").localeCompare(a.at || ""));
  const seenIds = new Set();
  const out = [];
  for (const it of sorted) {
    if (it.id) {
      if (seenIds.has(it.id)) continue;
      seenIds.add(it.id);
    }
    out.push(it);
  }
  return out.slice(0, 300);
}

function recordEditLog(entry) {
  if (!entry) return;
  const item = {
    at: new Date().toISOString(),
    action: entry.action || "edit",
    kind: entry.kind || "",
    id: entry.id || "",
    name: entry.name || "",
    detail: entry.detail || "",
    province: entry.province || "",
    coords: entry.coords || null,
    import_batch: entry.import_batch || "",
  };
  const rest = (state.editLog || []).filter((x) => !(item.id && x.id === item.id));
  state.editLog = [item, ...rest].slice(0, 300);
  saveEditLogToStorage();
  syncEditedProvincesVisuals();
}

function markProvinceEdited() {
  // Province-level marking intentionally disabled; edits are marked directly on each TBA/plant/line + edit log tab.
  syncEditedProvincesVisuals();
}

function applyNameOverrides() {
  const ov = state.nameOverrides || {};
  if (!Object.keys(ov).length) return;
  [state.substationsGeo, state.plantsGeo].forEach((fc) => {
    (fc?.features || []).forEach((f) => {
      const nm = ov[f.properties?.id];
      if (nm) {
        f.properties.name = nm;
        f.properties.edited = true;
      }
    });
  });
}

function lineMidpoint(coords) {
  if (!Array.isArray(coords) || !coords.length) return null;
  const mid = coords[Math.floor(coords.length / 2)];
  return Array.isArray(mid) && typeof mid[0] === "number" ? [mid[0], mid[1]] : null;
}

function renderEditLogItemsHtml(items, startIdx = 0) {
  const icons = { rename: "✏️ Đổi tên", add: "➕ Thêm mới", move: "✋ Di chuyển", delete: "🗑️ Xóa", import: "📥 Nhập file" };
  return items.map((it, i) => {
    const idx = startIdx + i;
    const tStr = it.at ? new Date(it.at).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", second: "2-digit", day: "2-digit", month: "2-digit", year: "numeric" }) : "";
    const tag = icons[it.action] || "✎ Chỉnh sửa";
    const meta = [it.province, tStr].filter(Boolean).join(" · ");
    return `
      <div class="edit-log-item" data-log-idx="${idx}" title="Click để nhảy tới vị trí trên bản đồ">
        <div class="edit-log-item-head">
          <span>${escapeHtml(tag)} ${escapeHtml(it.kind || "")}</span>
          <button type="button" data-del-log-idx="${idx}" title="Xóa thông báo này" style="border:none;background:transparent;color:#b91c1c;font-weight:700;cursor:pointer;padding:0 4px;line-height:1;font-size:14px;">×</button>
        </div>
        <div class="edit-log-item-detail">${escapeHtml(it.detail || it.name)}</div>
        ${meta ? `<div class="edit-log-item-meta">${escapeHtml(meta)}</div>` : ""}
      </div>
    `;
  }).join("");
}

function openImportBatchModal(logItem) {
  const modalEl = document.getElementById("importBatchModal");
  const titleEl = document.getElementById("importBatchTitle");
  const listEl = document.getElementById("importBatchList");
  const tabsEl = document.getElementById("importSheetTabs");
  if (!modalEl || !listEl || !tabsEl) return;

  const bid = logItem.import_batch || logItem.id;
  const pts = (state.plannedFeatures || []).filter((f) => f.properties?.import_batch === bid);
  const tbas = pts.filter((f) => f.properties?.feature_kind !== "plant");
  const plants = pts.filter((f) => f.properties?.feature_kind === "plant");
  const lines = (state.userPlannedLines || []).filter((f) => f.properties?.import_batch === bid);

  if (titleEl) titleEl.textContent = `📥 ${logItem.name || "File đã nhập"}`;
  const cTba = document.getElementById("sheetCountTba");
  const cPl = document.getElementById("sheetCountPlant");
  const cLn = document.getElementById("sheetCountLine");
  if (cTba) cTba.textContent = String(tbas.length);
  if (cPl) cPl.textContent = String(plants.length);
  if (cLn) cLn.textContent = String(lines.length);

  const sheets = { tba: tbas, plant: plants, line: lines };
  let activeSheet = tbas.length ? "tba" : plants.length ? "plant" : "line";

  const renderSheet = (key) => {
    activeSheet = key;
    tabsEl.querySelectorAll("[data-sheet]").forEach((b) => {
      const on = b.dataset.sheet === key;
      b.classList.toggle("btn-primary", on);
      b.classList.toggle("btn-secondary", !on);
    });
    const arr = sheets[key] || [];
    if (!arr.length) {
      listEl.innerHTML = `<div class="edit-log-empty">Không có hạng mục nào trong mục này.</div>`;
      return;
    }
    listEl.innerHTML = arr.map((f, i) => {
      const p = f.properties || {};
      const extra = key === "line"
        ? `${p.voltage_kv || ""}kV${p.length_km ? ` · ${p.length_km} km` : ""}`
        : `${p.voltage_kv || ""}kV${p.plant_label ? ` · ${p.plant_label}` : ""}${p.capacity ? ` · ${p.capacity}` : ""}`;
      return `
        <div class="edit-log-item" data-item-idx="${i}" title="Click để trỏ tới vị trí trên bản đồ">
          <div class="edit-log-item-head"><span>${escapeHtml(p.name || `#${i + 1}`)}</span></div>
          <div class="edit-log-item-meta">${escapeHtml([extra, p.province].filter(Boolean).join(" · "))}</div>
        </div>
      `;
    }).join("");
    listEl.querySelectorAll(".edit-log-item").forEach((el) => {
      el.addEventListener("click", () => {
        const feat = arr[Number(el.dataset.itemIdx)];
        if (!feat) return;
        modalEl.classList.add("hidden");
        const coord = feat.geometry?.type === "LineString"
          ? lineMidpoint(feat.geometry.coordinates)
          : feat.geometry?.coordinates;
        if (coord && typeof coord[0] === "number") {
          map.flyTo({ center: coord, zoom: Math.max(map.getZoom(), 11), speed: 1.4 });
          showFeaturePopup(feat, { lng: coord[0], lat: coord[1] });
        }
      });
    });
  };

  tabsEl.querySelectorAll("[data-sheet]").forEach((b) => {
    b.onclick = () => renderSheet(b.dataset.sheet);
  });
  renderSheet(activeSheet);
  modalEl.classList.remove("hidden");
}

function deleteEditLogAt(idx) {
  const logs = state.editLog || [];
  if (idx < 0 || idx >= logs.length) return;
  pushUndoSnapshot("xóa thông báo");
  state.editLog = logs.filter((_, i) => i !== idx);
  saveEditLogToStorage();
  renderEditLogPanel();
  const modalEl = document.getElementById("editLogModal");
  const modalList = document.getElementById("editLogModalList");
  if (modalEl && !modalEl.classList.contains("hidden") && modalList) {
    modalList.innerHTML = state.editLog.length
      ? renderEditLogItemsHtml(state.editLog, 0)
      : `<div class="edit-log-empty">Chưa có thông báo nào.</div>`;
    bindEditLogItemClicks(modalList, state.editLog, true);
  }
}

function clearAllEditLogs() {
  if (!(state.editLog || []).length) return;
  if (!confirm(`Xóa toàn bộ ${state.editLog.length} thông báo? (Không làm mất dữ liệu đã chỉnh sửa trên bản đồ)`)) return;
  pushUndoSnapshot("xóa tất cả thông báo");
  state.editLog = [];
  saveEditLogToStorage();
  renderEditLogPanel();
  const modalList = document.getElementById("editLogModalList");
  if (modalList) modalList.innerHTML = `<div class="edit-log-empty">Chưa có thông báo nào.</div>`;
}

function bindEditLogItemClicks(container, logs, closeModalOnClick = false) {
  container.querySelectorAll("[data-del-log-idx]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      deleteEditLogAt(Number(btn.dataset.delLogIdx));
    });
  });
  container.querySelectorAll(".edit-log-item").forEach((el) => {
    el.addEventListener("click", () => {
      const it = logs[Number(el.dataset.logIdx)];
      if (closeModalOnClick) document.getElementById("editLogModal")?.classList.add("hidden");
      if (it?.action === "import") {
        openImportBatchModal(it);
        return;
      }
      if (it?.coords && Array.isArray(it.coords) && it.coords.length === 2) {
        map.flyTo({ center: it.coords, zoom: Math.max(map.getZoom(), 11), speed: 1.4 });
      }
    });
  });
}

function renderEditLogPanel() {
  const listEl = document.getElementById("editLogList");
  const cntEl = document.getElementById("editLogCount");
  const clrBtn = document.getElementById("clearEditLogBtn");
  const logs = dedupeEditLogByElement(state.editLog || []);
  state.editLog = logs;
  if (cntEl) cntEl.textContent = String(logs.length);
  if (clrBtn) clrBtn.classList.toggle("hidden", logs.length === 0);
  if (!listEl) return;
  if (!logs.length) {
    listEl.innerHTML = `<div class="edit-log-empty">Chưa có thông báo nào.</div>`;
    return;
  }
  const top9 = logs.slice(0, 9);
  const restCount = logs.length - top9.length;
  let html = renderEditLogItemsHtml(top9, 0);
  if (restCount > 0) {
    html += `<button type="button" id="openMoreEditLogBtn" class="btn btn-secondary btn-sm" style="width:100%;font-weight:700;color:#b45309;border-color:#fcd34d;background:#fffbeb;">+${restCount} thông báo khác (Xem tất cả)</button>`;
  }
  listEl.innerHTML = html;
  bindEditLogItemClicks(listEl, logs, false);

  document.getElementById("openMoreEditLogBtn")?.addEventListener("click", () => {
    const modalEl = document.getElementById("editLogModal");
    const modalList = document.getElementById("editLogModalList");
    if (!modalEl || !modalList) return;
    modalList.innerHTML = renderEditLogItemsHtml(logs, 0);
    bindEditLogItemClicks(modalList, logs, true);
    modalEl.classList.remove("hidden");
  });
}

function syncEditedProvincesVisuals() {
  // Per-feature markers on edited/added TBA, power plants & transmission lines (web only, never exported to DXF)
  const nmIds = new Set(Object.keys(state.nameOverrides || {}));
  const mvIds = new Set(Object.keys(loadMovedOverrides() || {}));
  const lineFeats = [];
  const badgeFeats = [];

  const pushPtBadge = (coord, label) => {
    if (!coord || typeof coord[0] !== "number") return;
    badgeFeats.push({
      type: "Feature",
      geometry: { type: "Point", coordinates: [coord[0], coord[1]] },
      properties: { badge: label || "✎" },
    });
  };

  [state.substationsGeo, state.plantsGeo].forEach((fc) => {
    (fc?.features || []).forEach((f) => {
      const id = f.properties?.id;
      if (nmIds.has(id) || mvIds.has(id) || f.properties?.edited) {
        pushPtBadge(f.geometry?.coordinates, "✎");
      }
    });
  });
  (state.plannedFeatures || []).forEach((f) => {
    pushPtBadge(f.geometry?.coordinates, f.properties?.status === "existing" ? "✎ HT" : "✎ QH");
  });

  [state.linesGeo, state.plannedLinesGeo].forEach((fc) => {
    (fc?.features || []).forEach((f) => {
      const id = f.properties?.id;
      if (mvIds.has(id) || f.properties?.edited) {
        lineFeats.push({ type: "Feature", geometry: f.geometry, properties: {} });
        pushPtBadge(lineMidpoint(f.geometry?.coordinates), "✎ ĐZ");
      }
    });
  });
  (state.userPlannedLines || []).forEach((f) => {
    lineFeats.push({ type: "Feature", geometry: f.geometry, properties: {} });
    pushPtBadge(lineMidpoint(f.geometry?.coordinates), "✎ ĐZ");
  });

  map.getSource("edited-lines")?.setData({ type: "FeatureCollection", features: lineFeats });
  map.getSource("edited-badges")?.setData({ type: "FeatureCollection", features: badgeFeats });
  renderEditLogPanel();
}

function rebuildEditedProvincesFromData() {
  // Kept as no-op hook; per-feature edit markers & editLog are authoritative.
}

function applyEditsBundle(bundle, persistLocal = false) {
  if (!bundle || typeof bundle !== "object") return;
  if (Array.isArray(bundle.plannedFeatures) && bundle.plannedFeatures.length) {
    const existingIds = new Set(state.plannedFeatures.map((x) => x.properties?.id));
    bundle.plannedFeatures.forEach((f) => {
      if (!existingIds.has(f.properties?.id)) state.plannedFeatures.push(f);
    });
  }
  if (Array.isArray(bundle.userPlannedLines) && bundle.userPlannedLines.length) {
    const existingIds = new Set(state.userPlannedLines.map((x) => x.properties?.id));
    bundle.userPlannedLines.forEach((f) => {
      if (!existingIds.has(f.properties?.id)) state.userPlannedLines.push(f);
    });
  }
  if (bundle.movedOverrides && typeof bundle.movedOverrides === "object") {
    const mergedMoved = { ...bundle.movedOverrides, ...loadMovedOverrides() };
    if (persistLocal) localStorage.setItem(STORAGE_MOVED_KEY, JSON.stringify(mergedMoved));
    [state.substationsGeo, state.plantsGeo, state.linesGeo, state.plannedLinesGeo].forEach((fc) => {
      (fc?.features || []).forEach((f) => {
        const c = mergedMoved[f.properties?.id];
        if (!c) return;
        f.geometry.coordinates = c;
        if (f.geometry.type === "LineString") f.properties.length_km = calcLineLengthKm(c);
      });
    });
  }
  if (bundle.nameOverrides && typeof bundle.nameOverrides === "object") {
    state.nameOverrides = { ...bundle.nameOverrides, ...state.nameOverrides };
  }
  if (bundle.propOverrides && typeof bundle.propOverrides === "object") {
    state.propOverrides = { ...bundle.propOverrides, ...state.propOverrides };
  }
  if (bundle.editedProvinces && typeof bundle.editedProvinces === "object") {
    state.editedProvinces = { ...bundle.editedProvinces, ...state.editedProvinces };
  }
  if (Array.isArray(bundle.editLog) && bundle.editLog.length) {
    state.editLog = dedupeEditLogByElement([...(state.editLog || []), ...bundle.editLog]);
  }
  if (Array.isArray(bundle.deletedIds) && bundle.deletedIds.length) {
    state.deletedIds = [...new Set([...(state.deletedIds || []), ...bundle.deletedIds])];
  }
  applyDeletedIds();
  applyNameOverrides();
  applyPropOverrides();
  rebuildEditedProvincesFromData();
  if (persistLocal) {
    savePlannedToStorage();
    savePlannedLinesToStorage();
    saveNameOverridesToStorage();
    savePropOverridesToStorage();
    saveEditedProvincesToStorage();
    saveEditLogToStorage();
    saveDeletedIdsToStorage();
  }
}

function buildEditsBundle() {
  return {
    kind: "vn_power_map_edits",
    version: 1,
    updatedAt: new Date().toISOString(),
    editedProvinces: state.editedProvinces,
    nameOverrides: state.nameOverrides,
    propOverrides: state.propOverrides || {},
    movedOverrides: loadMovedOverrides(),
    plannedFeatures: state.plannedFeatures,
    userPlannedLines: state.userPlannedLines,
    editLog: state.editLog || [],
    deletedIds: state.deletedIds || [],
  };
}

function applyMovedOverrides() {
  const ov = loadMovedOverrides();
  if (!ov || !Object.keys(ov).length) return;
  [state.substationsGeo, state.plantsGeo, state.linesGeo, state.plannedLinesGeo].forEach((fc) => {
    (fc?.features || []).forEach((f) => {
      const c = ov[f.properties?.id];
      if (!c) return;
      f.geometry.coordinates = c;
      f.properties.edited = true;
      if (f.geometry.type === "LineString") f.properties.length_km = calcLineLengthKm(c);
    });
  });
}

function getAllPlannedLines() {
  return [...(state.plannedLinesGeo?.features || []), ...state.userPlannedLines];
}

function syncPlannedLinesSource() {
  const allPl = getAllPlannedLines();
  const dashed = allPl.filter((f) => f.properties?.status !== "existing");
  const solidUser = state.userPlannedLines.filter((f) => f.properties?.status === "existing");
  const plSrc = map.getSource("planned-lines");
  if (plSrc) plSrc.setData({ type: "FeatureCollection", features: dashed });
  const lnSrc = map.getSource("lines");
  if (lnSrc && state.linesGeo) {
    lnSrc.setData({ type: "FeatureCollection", features: [...(state.linesGeo.features || []), ...solidUser] });
  }
}

function calcLineLengthKm(coords) {
  let km = 0;
  for (let i = 0; i < coords.length - 1; i++) {
    km += haversineKm(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1]);
  }
  return Math.round(km * 100) / 100;
}

function buildInitialStyle() {
  const sources = {};
  const layers = [];
  Object.entries(BASEMAPS).forEach(([key, cfg]) => {
    sources[`basemap-${key}`] = {
      type: "raster",
      tiles: cfg.tiles,
      tileSize: 256,
      attribution: cfg.attribution,
    };
    layers.push({
      id: `basemap-${key}`,
      type: "raster",
      source: `basemap-${key}`,
      layout: { visibility: key === state.basemap ? "visible" : "none" },
    });
    if (cfg.overlayTiles) {
      sources[`basemap-${key}-overlay`] = {
        type: "raster",
        tiles: cfg.overlayTiles,
        tileSize: 256,
      };
      layers.push({
        id: `basemap-${key}-overlay`,
        type: "raster",
        source: `basemap-${key}-overlay`,
        layout: { visibility: key === state.basemap ? "visible" : "none" },
      });
    }
  });

  return {
    version: 8,
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    sources,
    layers,
  };
}

const map = new maplibregl.Map({
  container: "map",
  style: buildInitialStyle(),
  center: [106.2, 16.3],
  zoom: 5.4,
  hash: true,
});

map.addControl(new maplibregl.NavigationControl(), "top-right");
map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");

let activePopup = null;

async function fetchData() {
  if (window.__EMBEDDED_DATA__) {
    const d = window.__EMBEDDED_DATA__;
    state.provincesGeo = d.provinces;
    state.substationsGeo = d.substations;
    state.linesGeo = d.lines;
    state.plannedLinesGeo = d.plannedLines || { type: "FeatureCollection", features: [] };
    state.plantsGeo = d.plants || { type: "FeatureCollection", features: [] };
    syncPlantVoltagesFromSubs();
    state.summary = d.summary;
    state.plannedFeatures = loadPlannedFromStorage();
    state.userPlannedLines = loadPlannedLinesFromStorage();
    state.nameOverrides = loadNameOverrides();
    state.propOverrides = loadPropOverrides();
    state.editedProvinces = loadEditedProvinces();
    state.editLog = loadEditLog();
    state.deletedIds = loadDeletedIds();
    applyDeletedIds();
    applyMovedOverrides();
    applyNameOverrides();
    rebuildEditedProvincesFromData();
    return;
  }
  const [provRes, subRes, lineRes, plLineRes, plantRes, sumRes, apiEditsRes, sharedEditsRes] = await Promise.all([
    fetch("data/vietnam_provinces.geojson"),
    fetch("data/vietnam_substations_220_500kv.geojson"),
    fetch("data/vietnam_lines_220_500kv.geojson"),
    fetch("data/vietnam_planned_lines.geojson"),
    fetch("data/vietnam_plants.geojson"),
    fetch("data/grid_summary.json"),
    fetch("/api/edits", { cache: "no-store" }).catch(() => null),
    fetch("data/map_edits.json").catch(() => null),
  ]);
  state.provincesGeo = await provRes.json();
  state.substationsGeo = await subRes.json();
  state.linesGeo = await lineRes.json();
  state.plannedLinesGeo = plLineRes.ok ? await plLineRes.json() : { type: "FeatureCollection", features: [] };
  state.plantsGeo = plantRes.ok ? await plantRes.json() : { type: "FeatureCollection", features: [] };
  syncPlantVoltagesFromSubs();
  state.summary = await sumRes.json();
  state.plannedFeatures = loadPlannedFromStorage();
  state.userPlannedLines = loadPlannedLinesFromStorage();
  state.nameOverrides = loadNameOverrides();
  state.propOverrides = loadPropOverrides();
  state.editedProvinces = loadEditedProvinces();
  state.editLog = loadEditLog();
  state.deletedIds = loadDeletedIds();
  if (sharedEditsRes && sharedEditsRes.ok) {
    try {
      applyEditsBundle(await sharedEditsRes.json(), false);
    } catch { /* ignore */ }
  }
  if (apiEditsRes && apiEditsRes.ok) {
    try {
      const srv = await apiEditsRes.json();
      if (srv && srv.kind === "vn_power_map_edits") {
        state.lastServerSyncAt = srv.updatedAt || null;
        applyEditsBundle(srv, true);
      }
    } catch { /* ignore */ }
  }
  applyDeletedIds();
  applyMovedOverrides();
  applyNameOverrides();
  applyPropOverrides();
  rebuildEditedProvincesFromData();
}

function addGridLayers() {
  // 1. Provinces
  map.addSource("provinces", {
    type: "geojson",
    data: state.provincesGeo,
  });

  map.addLayer({
    id: "provinces-fill",
    type: "fill",
    source: "provinces",
    paint: {
      "fill-color": "#0284c7",
      "fill-opacity": 0.03,
    },
  });

  map.addLayer({
    id: "provinces-outline",
    type: "line",
    source: "provinces",
    paint: {
      "line-color": "#334155",
      "line-width": 1.6,
      "line-dasharray": [4, 2],
      "line-opacity": 0.85,
    },
  });

  map.addLayer({
    id: "province-selected-fill",
    type: "fill",
    source: "provinces",
    filter: ["==", ["get", "slug"], "__none__"],
    paint: {
      "fill-color": "#0284c7",
      "fill-opacity": 0.08,
    },
  });

  map.addLayer({
    id: "province-selected-outline",
    type: "line",
    source: "provinces",
    filter: ["==", ["get", "slug"], "__none__"],
    paint: {
      "line-color": "#0f172a",
      "line-width": 3.4,
      "line-opacity": 1.0,
    },
  });

  // 1a. Per-feature edit markers (web only — never exported to DXF)
  map.addSource("edited-lines", {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  });

  map.addLayer({
    id: "edited-lines-glow",
    type: "line",
    source: "edited-lines",
    paint: {
      "line-color": "#f59e0b",
      "line-width": 6,
      "line-dasharray": [2, 2],
      "line-opacity": 0.55,
    },
  });

  map.addSource("edited-badges", {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  });

  map.addLayer({
    id: "edited-points-badge",
    type: "symbol",
    source: "edited-badges",
    minzoom: 8,
    layout: {
      "text-font": ["Noto Sans Regular"],
      "text-field": ["get", "badge"],
      "text-size": 10,
      "text-offset": [1.0, -1.0],
      "text-anchor": "bottom-left",
      "text-allow-overlap": true,
    },
    paint: {
      "text-color": "#b45309",
      "text-halo-color": "#fef3c7",
      "text-halo-width": 2.0,
    },
  });

  // 1b. Commune / Ward boundaries (loaded dynamically when a province is selected)
  map.addSource("communes", {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  });

  map.addLayer({
    id: "communes-outline",
    type: "line",
    source: "communes",
    paint: {
      "line-color": "#475569",
      "line-width": 0.75,
      "line-dasharray": [2, 2],
      "line-opacity": 0.7,
    },
  });

  map.addLayer({
    id: "communes-label",
    type: "symbol",
    source: "communes",
    minzoom: 11,
    layout: {
      "text-font": ["Noto Sans Regular"],
      "text-field": ["get", "name"],
      "text-size": 10,
    },
    paint: {
      "text-color": "#475569",
      "text-halo-color": "#ffffff",
      "text-halo-width": 1.4,
    },
  });

  // 2. Transmission Lines (110kV below 220kV below 500kV)
  map.addSource("lines", {
    type: "geojson",
    data: state.linesGeo,
  });

  map.addLayer({
    id: "lines-110",
    type: "line",
    source: "lines",
    filter: ["==", ["get", "voltage_kv"], 110],
    layout: { "line-join": "round", "line-cap": "round" },
    paint: {
      "line-color": "#1d4ed8",
      "line-width": ["interpolate", ["linear"], ["zoom"], 5, 0.7, 9, 1.5, 13, 2.5],
      "line-opacity": 0.8,
    },
  });

  map.addLayer({
    id: "lines-220",
    type: "line",
    source: "lines",
    filter: ["==", ["get", "voltage_kv"], 220],
    layout: { "line-join": "round", "line-cap": "round" },
    paint: {
      "line-color": "#ef0000",
      "line-width": ["interpolate", ["linear"], ["zoom"], 5, 1.2, 9, 2.3, 13, 3.5],
      "line-opacity": 0.9,
    },
  });

  map.addLayer({
    id: "lines-500",
    type: "line",
    source: "lines",
    filter: ["==", ["get", "voltage_kv"], 500],
    layout: { "line-join": "round", "line-cap": "round" },
    paint: {
      "line-color": "#00cc00",
      "line-width": ["interpolate", ["linear"], ["zoom"], 5, 2.0, 9, 3.3, 13, 4.8],
      "line-opacity": 0.95,
    },
  });

  // 2b. Planned / Connection Lines (dashed style matching 2026-2030 legend)
  map.addSource("planned-lines", {
    type: "geojson",
    data: { type: "FeatureCollection", features: getAllPlannedLines() },
  });

  [
    ["planned-lines-110", 110, "#1d4ed8", 1.8],
    ["planned-lines-220", 220, "#ef0000", 2.5],
    ["planned-lines-500", 500, "#00cc00", 3.4],
  ].forEach(([id, kv, color, width]) => {
    map.addLayer({
      id,
      type: "line",
      source: "planned-lines",
      filter: ["==", ["get", "voltage_kv"], kv],
      layout: { "line-join": "round", "line-cap": "round" },
      paint: {
        "line-color": color,
        "line-width": width,
        "line-dasharray": [4, 2.5],
        "line-opacity": 0.95,
      },
    });
  });

  // 2c. Live preview layer while drawing a new planned transmission line
  map.addSource("draft-line", {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  });
  map.addLayer({
    id: "draft-line-stroke",
    type: "line",
    source: "draft-line",
    paint: { "line-color": "#d97706", "line-width": 3, "line-dasharray": [3, 2] },
  });
  map.addLayer({
    id: "draft-line-pts",
    type: "circle",
    source: "draft-line",
    filter: ["==", ["geometry-type"], "Point"],
    paint: { "circle-radius": 5, "circle-color": "#d97706", "circle-stroke-color": "#fff", "circle-stroke-width": 2 },
  });

  // 3. Power Plants (Solar, Hydro, Biomass/Waste, Wind, Thermal)
  map.addSource("plants", {
    type: "geojson",
    data: state.plantsGeo,
  });

  map.addLayer({
    id: "plants-symbol",
    type: "symbol",
    source: "plants",
    layout: {
      "icon-image": [
        "concat",
        "plant-",
        ["coalesce", ["get", "plant_type"], "thermal"],
        "-",
        ["to-string", ["coalesce", ["get", "voltage_kv"], 110]],
        "-",
        ["coalesce", ["get", "status"], "existing"],
      ],
      "icon-size": ["interpolate", ["linear"], ["zoom"], 5, 0.55, 8, 0.8, 12, 1.1],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });

  map.addLayer({
    id: "plants-label",
    type: "symbol",
    source: "plants",
    minzoom: 9.5,
    layout: {
      "text-font": ["Noto Sans Regular"],
      "text-field": ["get", "name"],
      "text-size": 10.5,
      "text-offset": [0, 1.1],
      "text-anchor": "top",
      "text-max-width": 12,
    },
    paint: {
      "text-color": "#1e3a8a",
      "text-halo-color": "#ffffff",
      "text-halo-width": 1.6,
    },
  });

  // 4. Substations using exact legend circle icons
  map.addSource("substations", {
    type: "geojson",
    data: state.substationsGeo,
  });

  map.addLayer({
    id: "sub-110",
    type: "symbol",
    source: "substations",
    filter: ["==", ["get", "voltage_kv"], 110],
    layout: {
      "icon-image": "sub-110-existing",
      "icon-size": ["interpolate", ["linear"], ["zoom"], 5, 0.48, 8, 0.72, 12, 1.0],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });

  map.addLayer({
    id: "sub-220",
    type: "symbol",
    source: "substations",
    filter: ["==", ["get", "voltage_kv"], 220],
    layout: {
      "icon-image": "sub-220-existing",
      "icon-size": ["interpolate", ["linear"], ["zoom"], 5, 0.65, 8, 0.9, 12, 1.2],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });

  map.addLayer({
    id: "sub-500",
    type: "symbol",
    source: "substations",
    filter: ["==", ["get", "voltage_kv"], 500],
    layout: {
      "icon-image": "sub-500-existing",
      "icon-size": ["interpolate", ["linear"], ["zoom"], 5, 0.85, 8, 1.1, 12, 1.4],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });

  // Labels for Substations
  map.addLayer({
    id: "sub-110-label",
    type: "symbol",
    source: "substations",
    minzoom: 10,
    filter: ["==", ["get", "voltage_kv"], 110],
    layout: {
      "text-font": ["Noto Sans Regular"],
      "text-field": ["get", "name"],
      "text-size": 10.5,
      "text-offset": [0, 1.05],
      "text-anchor": "top",
      "text-max-width": 12,
    },
    paint: {
      "text-color": "#1e3a8a",
      "text-halo-color": "#ffffff",
      "text-halo-width": 1.5,
    },
  });

  map.addLayer({
    id: "sub-220-label",
    type: "symbol",
    source: "substations",
    minzoom: 8.5,
    filter: ["==", ["get", "voltage_kv"], 220],
    layout: {
      "text-font": ["Noto Sans Regular"],
      "text-field": ["get", "name"],
      "text-size": 11,
      "text-offset": [0, 1.1],
      "text-anchor": "top",
      "text-max-width": 12,
    },
    paint: {
      "text-color": "#991b1b",
      "text-halo-color": "#ffffff",
      "text-halo-width": 1.6,
    },
  });

  map.addLayer({
    id: "sub-500-label",
    type: "symbol",
    source: "substations",
    minzoom: 6.5,
    filter: ["==", ["get", "voltage_kv"], 500],
    layout: {
      "text-font": ["Noto Sans Regular"],
      "text-field": ["get", "name"],
      "text-size": 12,
      "text-offset": [0, 1.2],
      "text-anchor": "top",
      "text-max-width": 12,
    },
    paint: {
      "text-color": "#006600",
      "text-halo-color": "#ffffff",
      "text-halo-width": 1.8,
    },
  });

  // 5. User-added Planned Substations & Plants (2026-2030 half-filled icons)
  map.addSource("planned", {
    type: "geojson",
    data: { type: "FeatureCollection", features: state.plannedFeatures },
  });

  map.addLayer({
    id: "planned-circle",
    type: "symbol",
    source: "planned",
    layout: {
      "icon-image": [
        "coalesce",
        ["get", "icon_id"],
        ["concat", "sub-", ["to-string", ["coalesce", ["get", "voltage_kv"], 220]], "-planned"],
      ],
      "icon-size": [
        "interpolate", ["linear"], ["zoom"],
        5, ["case", ["==", ["get", "feature_kind"], "plant"], 0.55, ["==", ["get", "voltage_kv"], 500], 0.85, ["==", ["get", "voltage_kv"], 220], 0.65, 0.48],
        8, ["case", ["==", ["get", "feature_kind"], "plant"], 0.8, ["==", ["get", "voltage_kv"], 500], 1.1, ["==", ["get", "voltage_kv"], 220], 0.9, 0.72],
        12, ["case", ["==", ["get", "feature_kind"], "plant"], 1.1, ["==", ["get", "voltage_kv"], 500], 1.4, ["==", ["get", "voltage_kv"], 220], 1.2, 1.0],
      ],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });

  map.addLayer({
    id: "planned-label",
    type: "symbol",
    source: "planned",
    layout: {
      "text-font": ["Noto Sans Regular"],
      "text-field": ["get", "name"],
      "text-size": ["case", ["==", ["get", "voltage_kv"], 500], 12, ["==", ["get", "voltage_kv"], 220], 11, 10.5],
      "text-offset": [0, 1.1],
      "text-anchor": "top",
      "text-max-width": 12,
    },
    paint: {
      "text-color": "#92400e",
      "text-halo-color": "#ffffff",
      "text-halo-width": 1.8,
    },
  });

  // Topmost layer: draggable vertex & midpoint handles when editing a transmission line
  map.addSource("edit-vertices", {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  });
  map.addLayer({
    id: "edit-vertices-circle",
    type: "circle",
    source: "edit-vertices",
    paint: {
      "circle-radius": ["case", ["==", ["get", "isMid"], true], 6, 8.5],
      "circle-color": ["case", ["==", ["get", "isMid"], true], "#e0f2fe", "#f59e0b"],
      "circle-stroke-color": ["case", ["==", ["get", "isMid"], true], "#0284c7", "#ffffff"],
      "circle-stroke-width": 2.5,
    },
  });

  // CAD OSNAP highlight target ring (topmost visual indicator)
  map.addSource("snap-ring", {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  });
  map.addLayer({
    id: "snap-ring-circle",
    type: "circle",
    source: "snap-ring",
    paint: {
      "circle-radius": 11,
      "circle-color": "rgba(16, 185, 129, 0.18)",
      "circle-stroke-color": "#10b981",
      "circle-stroke-width": 2.6,
    },
  });
}

function getAllSubstations() {
  return [
    ...(state.substationsGeo?.features || []),
    ...state.plannedFeatures,
  ];
}

let _provConnCache = { key: "", data: { lineIds: [], nodeIds: [] } };

function applyFilters() {
  const slug = state.selectedProvince;
  const isolate = slug !== "all" && state.isolateProvince;

  // Province highlight
  const provFilter = slug === "all" ? ["==", ["get", "slug"], "__none__"] : ["==", ["get", "slug"], slug];
  map.setFilter("province-selected-fill", provFilter);
  map.setFilter("province-selected-outline", provFilter);

  const provVis = state.showProvinces ? "visible" : "none";
  map.setLayoutProperty("provinces-fill", "visibility", provVis);
  map.setLayoutProperty("provinces-outline", "visibility", provVis);
  map.setLayoutProperty("province-selected-fill", "visibility", provVis);
  map.setLayoutProperty("province-selected-outline", "visibility", provVis);

  // A1: Zoom-adaptive 110kV detail on full-Vietnam view (smooth pan/zoom; full detail when province selected)
  const z110Min = slug === "all" ? 7.2 : 0;
  ["lines-110", "planned-lines-110", "sub-110"].forEach((lid) => {
    if (map.getLayer(lid)) map.setLayerZoomRange(lid, z110Min, 24);
  });

  // Compute outgoing tie-lines & connected neighboring substations/plants when isolating a province
  let conn = { lineIds: [], nodeIds: [] };
  if (isolate && typeof computeProvinceConnectedIds === "function") {
    const cacheKey = `${slug}|${state.plannedFeatures.length}|${state.userPlannedLines.length}|${(state.deletedIds || []).length}`;
    if (_provConnCache.key !== cacheKey) {
      _provConnCache = {
        key: cacheKey,
        data: computeProvinceConnectedIds(slug, state, getAllSubstations(), getAllPlannedLines()),
      };
    }
    conn = _provConnCache.data;
  }

  const mkLineFilter = (kv) => {
    const conds = ["all", ["==", ["get", "voltage_kv"], kv]];
    if (isolate) {
      conds.push(conn.lineIds.length
        ? ["any", ["==", ["get", "province_slug"], slug], ["in", ["get", "id"], ["literal", conn.lineIds]]]
        : ["==", ["get", "province_slug"], slug]);
    }
    return conds;
  };
  const mkNodeFilter = (kv) => {
    const conds = ["all", ["==", ["get", "voltage_kv"], kv]];
    if (isolate) {
      conds.push(conn.nodeIds.length
        ? ["any", ["==", ["get", "province_slug"], slug], ["in", ["get", "id"], ["literal", conn.nodeIds]]]
        : ["==", ["get", "province_slug"], slug]);
    }
    return conds;
  };

  map.setFilter("lines-500", mkLineFilter(500));
  map.setFilter("lines-220", mkLineFilter(220));
  map.setFilter("lines-110", mkLineFilter(110));
  map.setFilter("planned-lines-500", mkLineFilter(500));
  map.setFilter("planned-lines-220", mkLineFilter(220));
  map.setFilter("planned-lines-110", mkLineFilter(110));
  map.setFilter("sub-500", mkNodeFilter(500));
  map.setFilter("sub-220", mkNodeFilter(220));
  map.setFilter("sub-110", mkNodeFilter(110));
  map.setFilter("sub-500-label", mkNodeFilter(500));
  map.setFilter("sub-220-label", mkNodeFilter(220));
  map.setFilter("sub-110-label", mkNodeFilter(110));

  const enabledPlantTypes = [
    state.showPlantSolar && "solar",
    state.showPlantHydro && "hydro",
    state.showPlantWind && "wind",
    state.showPlantThermal && "thermal",
    state.showPlantBiomass && "biomass",
  ].filter(Boolean);

  const plantConds = ["all", ["in", ["get", "plant_type"], ["literal", enabledPlantTypes]]];
  if (isolate) {
    plantConds.push(conn.nodeIds.length
      ? ["any", ["==", ["get", "province_slug"], slug], ["in", ["get", "id"], ["literal", conn.nodeIds]]]
      : ["==", ["get", "province_slug"], slug]);
  }
  map.setFilter("plants-symbol", plantConds);
  map.setFilter("plants-label", plantConds);

  const plannedConds = isolate
    ? (conn.nodeIds.length
      ? ["any", ["==", ["get", "province_slug"], slug], ["in", ["get", "id"], ["literal", conn.nodeIds]]]
      : ["==", ["get", "province_slug"], slug])
    : null;
  map.setFilter("planned-circle", plannedConds);
  map.setFilter("planned-label", plannedConds);

  // Layer visibilities
  map.setLayoutProperty("lines-500", "visibility", state.showLines && state.show500 ? "visible" : "none");
  map.setLayoutProperty("lines-220", "visibility", state.showLines && state.show220 ? "visible" : "none");
  map.setLayoutProperty("lines-110", "visibility", state.showLines && state.show110 ? "visible" : "none");
  map.setLayoutProperty("planned-lines-500", "visibility", state.showLines && state.showPlanned && state.show500 ? "visible" : "none");
  map.setLayoutProperty("planned-lines-220", "visibility", state.showLines && state.showPlanned && state.show220 ? "visible" : "none");
  map.setLayoutProperty("planned-lines-110", "visibility", state.showLines && state.showPlanned && state.show110 ? "visible" : "none");
  map.setLayoutProperty("sub-500", "visibility", state.showSubstations && state.show500 ? "visible" : "none");
  map.setLayoutProperty("sub-220", "visibility", state.showSubstations && state.show220 ? "visible" : "none");
  map.setLayoutProperty("sub-110", "visibility", state.showSubstations && state.show110 ? "visible" : "none");
  map.setLayoutProperty("sub-500-label", "visibility", state.showSubstations && state.show500 ? "visible" : "none");
  map.setLayoutProperty("sub-220-label", "visibility", state.showSubstations && state.show220 ? "visible" : "none");
  map.setLayoutProperty("sub-110-label", "visibility", state.showSubstations && state.show110 ? "visible" : "none");
  const anyPlant = enabledPlantTypes.length > 0;
  map.setLayoutProperty("plants-symbol", "visibility", anyPlant ? "visible" : "none");
  map.setLayoutProperty("plants-label", "visibility", anyPlant ? "visible" : "none");
  map.setLayoutProperty("planned-circle", "visibility", state.showPlanned ? "visible" : "none");
  map.setLayoutProperty("planned-label", "visibility", state.showPlanned ? "visible" : "none");

  updateStatsAndList();
}

function updateStatsAndList() {
  const slug = state.selectedProvince;
  const matchProv = (f) => slug === "all" || f.properties.province_slug === slug;

  const subs = getAllSubstations().filter((f) => {
    if (!matchProv(f)) return false;
    if (f.properties.status === "planned" && !state.showPlanned) return false;
    if (f.properties.voltage_kv === 500 && !state.show500) return false;
    if (f.properties.voltage_kv === 220 && !state.show220) return false;
    if (f.properties.voltage_kv === 110 && !state.show110) return false;
    return true;
  });

  const lines = (state.linesGeo?.features || []).filter(matchProv);

  const c500 = subs.filter((s) => s.properties.voltage_kv === 500).length;
  const c220 = subs.filter((s) => s.properties.voltage_kv === 220).length;
  const c110 = subs.filter((s) => s.properties.voltage_kv === 110).length;
  const km500 = lines
    .filter((l) => l.properties.voltage_kv === 500)
    .reduce((acc, l) => acc + (Number(l.properties.length_km) || 0), 0);
  const km220 = lines
    .filter((l) => l.properties.voltage_kv === 220)
    .reduce((acc, l) => acc + (Number(l.properties.length_km) || 0), 0);
  const km110 = lines
    .filter((l) => l.properties.voltage_kv === 110)
    .reduce((acc, l) => acc + (Number(l.properties.length_km) || 0), 0);

  document.getElementById("statSub500").textContent = c500;
  document.getElementById("statSub220").textContent = c220;
  document.getElementById("statSub110").textContent = c110;
  document.getElementById("statKm500").textContent = Math.round(km500).toLocaleString("vi-VN");
  document.getElementById("statKm220").textContent = Math.round(km220).toLocaleString("vi-VN");
  document.getElementById("statKm110").textContent = Math.round(km110).toLocaleString("vi-VN");

  // Render Substation List (sorted: 500kV first, then name)
  const sorted = [...subs].sort((a, b) => {
    if (b.properties.voltage_kv !== a.properties.voltage_kv) {
      return b.properties.voltage_kv - a.properties.voltage_kv;
    }
    return String(a.properties.name).localeCompare(String(b.properties.name), "vi");
  });

  document.getElementById("listCount").textContent = sorted.length;
  const listEl = document.getElementById("substationList");
  listEl.innerHTML = "";
  const limit = Math.min(sorted.length, 250);
  for (let i = 0; i < limit; i++) {
    const f = sorted[i];
    const p = f.properties;
    const row = document.createElement("div");
    row.className = "sub-row";
    const badgeClass = p.status === "planned"
      ? "badge-planned"
      : p.voltage_kv === 500 ? "badge-500" : p.voltage_kv === 110 ? "badge-110" : "badge-220";
    row.innerHTML = `
      <div>
        <div>${escapeHtml(p.name)}</div>
        <div class="sub-row-meta">${escapeHtml(p.province)}${p.status === "planned" ? " · " + escapeHtml(p.stage) : ""}</div>
      </div>
      <span class="badge ${badgeClass}">${p.voltage_kv} kV</span>
    `;
    row.addEventListener("click", () => focusSubstation(f));
    listEl.appendChild(row);
  }
  if (sorted.length === 0) {
    listEl.innerHTML = `<div style="padding:10px;font-size:12px;color:#64748b;">Không có trạm biến áp phù hợp bộ lọc.</div>`;
  }
}

function showFeaturePopup(feature, lngLat) {
  state.selectedFeature = feature;
  const p = feature.properties;
  const isLine = feature.geometry.type === "LineString";
  const isPlant = p.feature_kind === "plant";
  const badgeClass = isPlant
    ? "badge-plant"
    : p.voltage_kv === 500 ? "badge-500" : p.voltage_kv === 110 ? "badge-110" : "badge-220";
  const coords = isLine ? lngLat : { lng: feature.geometry.coordinates[0], lat: feature.geometry.coordinates[1] };

  let rows = `
    <tr><td>Tỉnh / TP</td><td><strong>${escapeHtml(p.province || "—")}</strong></td></tr>
    <tr><td>${isPlant ? "Loại nguồn" : "Cấp điện áp"}</td><td>${escapeHtml(isPlant ? (p.plant_label || "Nguồn điện") : (p.voltage_label || p.voltage_kv + " kV"))}</td></tr>
    <tr><td>Trạng thái</td><td>${escapeHtml(p.stage || "Hiện trạng")}</td></tr>
  `;
  if (p.capacity) rows += `<tr><td>Công suất</td><td>${escapeHtml(p.capacity)}</td></tr>`;
  if (p.operator) rows += `<tr><td>Đơn vị QL</td><td>${escapeHtml(p.operator)}</td></tr>`;
  if (isLine && p.circuits) rows += `<tr><td>Số mạch</td><td>${escapeHtml(p.circuits)}</td></tr>`;
  if (isLine && p.length_km) rows += `<tr><td>Chiều dài đoạn</td><td>${p.length_km} km</td></tr>`;
  rows += `<tr><td>Tọa độ</td><td>${coords.lat.toFixed(5)}, ${coords.lng.toFixed(5)}</td></tr>`;

  const oimUrl = p.oim_url || `https://openinframap.org/#13/${coords.lat.toFixed(5)}/${coords.lng.toFixed(5)}`;
  let footerHtml = `<div class="popup-links"><a href="${oimUrl}" target="_blank" rel="noopener">Mở trên OpenInfraMap ↗</a>`;
  if (p.osm_url) {
    footerHtml += `<a href="${p.osm_url}" target="_blank" rel="noopener">Xem OSM ↗</a>`;
  }
  footerHtml += `</div>`;

  if (!isLine && p.id) {
    const curKv = Number(p.voltage_kv) || 110;
    const curSt = p.status === "planned" ? "planned" : "existing";
    const curPt = p.plant_type || "thermal";
    footerHtml += `
      <div class="popup-rename-wrap" style="margin-top:6px;">
        <button class="btn btn-secondary btn-sm" style="width:100%;" data-rename-toggle="${escapeHtml(p.id)}">✏️ Chỉnh sửa thông tin ${isPlant ? "nguồn" : "TBA"}</button>
        <div class="popup-rename-box hidden" data-rename-box="${escapeHtml(p.id)}" style="display:flex;flex-direction:column;gap:5px;margin-top:6px;padding:6px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;">
          <input type="text" class="text-input" style="padding:4px 6px;font-size:12px;" data-rename-input="${escapeHtml(p.id)}" value="${escapeHtml(p.name || "")}" placeholder="Tên ${isPlant ? "nhà máy" : "trạm biến áp"}" />
          <div style="display:flex;gap:4px;">
            <select class="select-input" style="flex:1;padding:4px;font-size:12px;" data-sub-kv="${escapeHtml(p.id)}">
              <option value="500" ${curKv === 500 ? "selected" : ""}>500 kV</option>
              <option value="220" ${curKv === 220 ? "selected" : ""}>220 kV</option>
              <option value="110" ${curKv === 110 ? "selected" : ""}>110 kV</option>
            </select>
            <select class="select-input" style="flex:1;padding:4px;font-size:12px;" data-sub-status="${escapeHtml(p.id)}">
              <option value="existing" ${curSt === "existing" ? "selected" : ""}>Hiện trạng</option>
              <option value="planned" ${curSt === "planned" ? "selected" : ""}>Quy hoạch</option>
            </select>
          </div>
          ${isPlant ? `
          <select class="select-input" style="padding:4px;font-size:12px;" data-sub-ptype="${escapeHtml(p.id)}">
            <option value="solar" ${curPt === "solar" ? "selected" : ""}>NMĐ Mặt trời</option>
            <option value="hydro" ${curPt === "hydro" ? "selected" : ""}>NMĐ Thủy điện</option>
            <option value="wind" ${curPt === "wind" ? "selected" : ""}>NMĐ Gió</option>
            <option value="thermal" ${curPt === "thermal" ? "selected" : ""}>NMĐ Nhiệt điện</option>
            <option value="biomass" ${curPt === "biomass" ? "selected" : ""}>NMĐ ĐR, ĐSK</option>
          </select>` : ""}
          <input type="text" class="text-input" style="padding:4px 6px;font-size:12px;" data-sub-cap="${escapeHtml(p.id)}" value="${escapeHtml(p.capacity || "")}" placeholder="Công suất (VD: 2x250 MVA / 48 MW)" />
          <input type="text" class="text-input" style="padding:4px 6px;font-size:12px;" data-sub-op="${escapeHtml(p.id)}" value="${escapeHtml(p.operator || "")}" placeholder="Đơn vị QL / Ghi chú (VD: EVNNPT)" />
          <input type="text" class="text-input" style="padding:4px 6px;font-size:12px;" data-sub-stage="${escapeHtml(p.id)}" value="${escapeHtml(p.stage || (curSt === "planned" ? "Quy hoạch 2026-2030" : "Hiện trạng"))}" placeholder="Giai đoạn" />
          <button class="btn btn-primary btn-sm" data-rename-save="${escapeHtml(p.id)}">Lưu thông tin</button>
        </div>
      </div>
    `;
  }

  if (isLine && p.id) {
    const curKv = Number(p.voltage_kv) || 220;
    const curCirc = String(p.circuits || "2");
    const curStatus = p.status === "existing" ? "existing" : "planned";
    footerHtml += `
      <div class="popup-edit-line-wrap" style="margin-top:6px;">
        <button class="btn btn-secondary btn-sm" style="width:100%;" data-edit-line-toggle="${escapeHtml(p.id)}">✏️ Chỉnh sửa thông số đường dây</button>
        <div class="hidden" data-edit-line-box="${escapeHtml(p.id)}" style="display:flex;flex-direction:column;gap:5px;margin-top:6px;padding:6px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;">
          <input type="text" class="text-input" style="padding:4px 6px;font-size:12px;" data-el-name="${escapeHtml(p.id)}" value="${escapeHtml(p.name || "")}" placeholder="Tên tuyến đường dây" />
          <div style="display:flex;gap:4px;">
            <select class="select-input" style="flex:1;padding:4px;font-size:12px;" data-el-kv="${escapeHtml(p.id)}">
              <option value="500" ${curKv === 500 ? "selected" : ""}>500 kV</option>
              <option value="220" ${curKv === 220 ? "selected" : ""}>220 kV</option>
              <option value="110" ${curKv === 110 ? "selected" : ""}>110 kV</option>
            </select>
            <select class="select-input" style="flex:1;padding:4px;font-size:12px;" data-el-circ="${escapeHtml(p.id)}">
              <option value="1" ${curCirc === "1" ? "selected" : ""}>1 mạch</option>
              <option value="2" ${curCirc === "2" ? "selected" : ""}>2 mạch</option>
              <option value="4" ${curCirc === "4" ? "selected" : ""}>4 mạch</option>
            </select>
          </div>
          <select class="select-input" style="padding:4px;font-size:12px;" data-el-status="${escapeHtml(p.id)}">
            <option value="planned" ${curStatus === "planned" ? "selected" : ""}>Quy hoạch (nét đứt)</option>
            <option value="existing" ${curStatus === "existing" ? "selected" : ""}>Hiện trạng (nét liền)</option>
          </select>
          <button class="btn btn-primary btn-sm" data-el-save="${escapeHtml(p.id)}">Lưu thông số ĐZ</button>
        </div>
        <button class="btn btn-secondary btn-sm" style="width:100%;margin-top:5px;" data-el-verts="${escapeHtml(p.id)}">✋ Kéo chỉnh đường đi / đỉnh ĐZ</button>
      </div>
    `;
  }

  footerHtml += `<button class="btn btn-secondary btn-sm" style="width:100%;margin-top:6px;" data-copy-feat="1">📋 Copy phần tử này (Ctrl+C)</button>`;

  const isUserAdded = p.status === "planned" || Boolean(p.user_added);
  if (isUserAdded && !isLine) {
    footerHtml += `<button class="btn btn-secondary btn-sm" style="width:100%;margin-top:6px;" data-move-id="${escapeHtml(p.id)}">Di chuyển vị trí trên bản đồ</button>`;
  }
  if (p.id) {
    footerHtml += `<button class="popup-delete-btn" data-delete-id="${escapeHtml(p.id)}">🗑️ Xóa phần tử này (Delete)</button>`;
  }

  const movedOv = loadMovedOverrides();
  const isEditedItem = Boolean(state.nameOverrides?.[p.id] || movedOv?.[p.id] || p.edited || isUserAdded);
  const featLog = (state.editLog || []).find((x) => x.id === p.id);
  if (featLog) {
    rows += `<tr><td>Chỉnh sửa</td><td style="color:#b45309;font-weight:600;">${escapeHtml(featLog.detail || featLog.name)}</td></tr>`;
  }
  const badgeText = isPlant ? (p.plant_label || "Nguồn điện") : `${p.voltage_kv} kV`;
  const kindLabel = isLine ? "Đường dây" : isPlant ? "Nguồn điện" : "Trạm biến áp";
  const html = `
    <div class="popup-header">
      <span class="badge ${badgeClass}">${escapeHtml(badgeText)}</span>
      <span class="badge" style="background:#475569;">${kindLabel}</span>
      ${isEditedItem ? `<span class="badge" style="background:#d97706;">✓ Đã chỉnh sửa</span>` : ""}
    </div>
    <div class="popup-title">${escapeHtml(p.name)}</div>
    <table class="popup-table">${rows}</table>
    ${footerHtml}
  `;

  if (activePopup) activePopup.remove();
  activePopup = new maplibregl.Popup({ offset: 12 })
    .setLngLat([coords.lng, coords.lat])
    .setHTML(html)
    .addTo(map);

  setTimeout(() => {
    const copyBtn = document.querySelector(`[data-copy-feat="1"]`);
    if (copyBtn) {
      copyBtn.addEventListener("click", () => {
        copySelectedFeature(feature);
        copyBtn.textContent = "✓ Đã copy! Di chuột & bấm Ctrl+V";
      });
    }
    if (isLine && p.id) {
      const elToggle = document.querySelector(`[data-edit-line-toggle="${CSS.escape(p.id)}"]`);
      const elBox = document.querySelector(`[data-edit-line-box="${CSS.escape(p.id)}"]`);
      const elName = document.querySelector(`[data-el-name="${CSS.escape(p.id)}"]`);
      const elKv = document.querySelector(`[data-el-kv="${CSS.escape(p.id)}"]`);
      const elCirc = document.querySelector(`[data-el-circ="${CSS.escape(p.id)}"]`);
      const elStatus = document.querySelector(`[data-el-status="${CSS.escape(p.id)}"]`);
      const elSave = document.querySelector(`[data-el-save="${CSS.escape(p.id)}"]`);
      const elVerts = document.querySelector(`[data-el-verts="${CSS.escape(p.id)}"]`);

      if (elToggle && elBox) {
        elToggle.addEventListener("click", () => {
          elBox.classList.toggle("hidden");
          if (!elBox.classList.contains("hidden")) elName?.focus();
        });
      }
      if (elSave) {
        elSave.addEventListener("click", () => {
          const newName = (elName?.value || "").trim() || p.name;
          const newKv = Number(elKv?.value) || Number(p.voltage_kv) || 220;
          const newCirc = String(elCirc?.value || p.circuits || "2");
          const newStatus = elStatus?.value === "existing" ? "existing" : "planned";
          const oldName = p.name || "";

          let targetFeat = state.userPlannedLines.find((x) => x.properties?.id === p.id);
          let isUserLn = Boolean(targetFeat);
          if (!targetFeat) {
            targetFeat = (state.linesGeo?.features || []).find((x) => x.properties?.id === p.id)
              || (state.plannedLinesGeo?.features || []).find((x) => x.properties?.id === p.id);
          }
          if (!targetFeat) return;

          if (!isUserLn) cacheBaseFeature(targetFeat);
          pushUndoSnapshot(`chỉnh sửa ĐZ "${oldName}"`);
          targetFeat.properties.name = newName;
          targetFeat.properties.voltage_kv = newKv;
          targetFeat.properties.circuits = newCirc;
          targetFeat.properties.status = newStatus;
          targetFeat.properties.stage = newStatus === "existing" ? "Hiện trạng (bổ sung)" : (targetFeat.properties.stage || "Quy hoạch 2026-2030");
          targetFeat.properties.edited = true;

          if (isUserLn) {
            savePlannedLinesToStorage();
            syncPlannedLinesSource();
          } else {
            state.nameOverrides[p.id] = newName;
            saveNameOverridesToStorage();
            syncPlannedLinesSource();
          }
          recordEditLog({
            action: "rename",
            kind: `ĐZ ${newKv}kV`,
            id: p.id,
            name: newName,
            detail: `Sửa ĐZ: "${newName}" (${newKv}kV · ${newCirc} mạch · ${newStatus === "existing" ? "Hiện trạng" : "Quy hoạch"})`,
            province: targetFeat.properties.province || "",
            coords: [coords.lng, coords.lat],
          });
          updateStatsAndList();
          showFeaturePopup(targetFeat, coords);
        });
      }
      if (elVerts) {
        elVerts.addEventListener("click", () => {
          const isUserLn = state.userPlannedLines.some((x) => x.properties?.id === p.id);
          const targetFeat = isUserLn
            ? state.userPlannedLines.find((x) => x.properties?.id === p.id)
            : (state.linesGeo?.features || []).find((x) => x.properties?.id === p.id)
              || (state.plannedLinesGeo?.features || []).find((x) => x.properties?.id === p.id);
          if (!targetFeat) return;
          const srcName = isUserLn ? (targetFeat.properties.status === "existing" ? "lines" : "planned-lines")
            : ((state.plannedLinesGeo?.features || []).includes(targetFeat) ? "planned-lines" : "lines");
          if (activePopup) activePopup.remove();
          window.__startLineVertexEdit?.(targetFeat, srcName);
        });
      }
    }
    if (!isLine && p.id) {
      const rToggle = document.querySelector(`[data-rename-toggle="${CSS.escape(p.id)}"]`);
      const rBox = document.querySelector(`[data-rename-box="${CSS.escape(p.id)}"]`);
      const rInput = document.querySelector(`[data-rename-input="${CSS.escape(p.id)}"]`);
      const rKv = document.querySelector(`[data-sub-kv="${CSS.escape(p.id)}"]`);
      const rStatus = document.querySelector(`[data-sub-status="${CSS.escape(p.id)}"]`);
      const rPtype = document.querySelector(`[data-sub-ptype="${CSS.escape(p.id)}"]`);
      const rCap = document.querySelector(`[data-sub-cap="${CSS.escape(p.id)}"]`);
      const rOp = document.querySelector(`[data-sub-op="${CSS.escape(p.id)}"]`);
      const rStage = document.querySelector(`[data-sub-stage="${CSS.escape(p.id)}"]`);
      const rSave = document.querySelector(`[data-rename-save="${CSS.escape(p.id)}"]`);
      if (rToggle && rBox) {
        rToggle.addEventListener("click", () => {
          rBox.classList.toggle("hidden");
          if (!rBox.classList.contains("hidden")) {
            rInput?.focus();
            rInput?.select();
          }
        });
      }
      const doRename = () => {
        const newName = (rInput?.value || "").trim();
        if (!newName) return;
        const newKv = Number(rKv?.value) || Number(p.voltage_kv) || 110;
        const newStatus = rStatus?.value === "planned" ? "planned" : "existing";
        const newPtype = isPlant ? (rPtype?.value || p.plant_type || "thermal") : null;
        const newCap = (rCap?.value || "").trim();
        const newOp = (rOp?.value || "").trim();
        const newStage = (rStage?.value || "").trim() || (newStatus === "planned" ? "Quy hoạch 2026-2030" : "Hiện trạng");
        const oldName = p.name || "";

        const patch = {
          name: newName,
          voltage_kv: newKv,
          voltage_label: `${newKv} kV`,
          status: newStatus,
          capacity: newCap,
          operator: newOp,
          stage: newStage,
          edited: true,
        };
        if (isPlant && newPtype) {
          patch.plant_type = newPtype;
          patch.plant_label = PLANT_LABELS[newPtype] || "Nguồn điện";
        }

        let updatedFeat = state.plannedFeatures.find((x) => x.properties?.id === p.id);
        if (updatedFeat) {
          pushUndoSnapshot(`sửa thông tin "${oldName}"`);
          Object.assign(updatedFeat.properties, patch);
          updatedFeat.properties.icon_id = isPlant
            ? `plant-${updatedFeat.properties.plant_type || "thermal"}-${newKv}-${newStatus}`
            : `sub-${newKv}-${newStatus}`;
          savePlannedToStorage();
          map.getSource("planned")?.setData({ type: "FeatureCollection", features: state.plannedFeatures });
        } else {
          const fc = isPlant ? state.plantsGeo : state.substationsGeo;
          updatedFeat = (fc?.features || []).find((x) => x.properties?.id === p.id);
          if (updatedFeat) {
            cacheBaseFeature(updatedFeat);
            pushUndoSnapshot(`sửa thông tin "${oldName}"`);
            Object.assign(updatedFeat.properties, patch);
            state.nameOverrides[p.id] = newName;
            state.propOverrides[p.id] = patch;
            saveNameOverridesToStorage();
            savePropOverridesToStorage();
            map.getSource(isPlant ? "plants" : "substations")?.setData(fc);
          }
        }
        if (updatedFeat) {
          const summaryParts = [`${newKv}kV`, newCap, newStatus === "planned" ? "QH" : "HT"].filter(Boolean).join(" · ");
          recordEditLog({
            action: "rename",
            kind: isPlant ? "Nguồn" : "TBA",
            id: p.id,
            name: newName,
            detail: oldName !== newName ? `"${oldName}" → "${newName}" (${summaryParts})` : `Cập nhật "${newName}" (${summaryParts})`,
            province: updatedFeat.properties.province || "",
            coords: [coords.lng, coords.lat],
          });
          updateStatsAndList();
          showFeaturePopup(updatedFeat, coords);
        }
      };
      rSave?.addEventListener("click", doRename);
      rInput?.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter") {
          ev.preventDefault();
          doRename();
        }
      });
    }

    if (isUserAdded) {
      const mBtn = document.querySelector(`[data-move-id="${CSS.escape(p.id)}"]`);
      if (mBtn) {
        mBtn.addEventListener("click", () => {
          state.movePlannedId = p.id;
          map.getCanvas().style.cursor = "crosshair";
          const hint = document.getElementById("planningHint");
          if (hint) {
            hint.textContent = `Click vị trí mới trên bản đồ để dời "${p.name}". Nhấn Esc để hủy.`;
            hint.classList.remove("hidden");
          }
          if (activePopup) activePopup.remove();
        });
      }
    }
    if (p.id) {
      const btn = document.querySelector(`[data-delete-id="${CSS.escape(p.id)}"]`);
      if (btn) {
        btn.addEventListener("click", () => deleteSelectedFeature(feature));
      }
    }
  }, 0);
}

function focusSubstation(feature) {
  const [lng, lat] = feature.geometry.coordinates;
  map.flyTo({ center: [lng, lat], zoom: Math.max(map.getZoom(), 11), speed: 1.4 });
  showFeaturePopup(feature, { lng, lat });
}

function populateProvinceSelect() {
  const select = document.getElementById("provinceSelect");
  const provinces = state.summary?.provinces || [];
  provinces.forEach((p) => {
    const opt = document.createElement("option");
    opt.value = p.slug;
    const parts = [];
    if (p.count_500kv) parts.push(`${p.count_500kv}×500`);
    if (p.count_220kv) parts.push(`${p.count_220kv}×220`);
    if (p.count_110kv) parts.push(`${p.count_110kv}×110`);
    opt.textContent = `${p.name} (${parts.length ? parts.join(", ") : "0 TBA"})`;
    select.appendChild(opt);
  });
}

function downloadJson(obj, filename) {
  const blob = new Blob([JSON.stringify(obj, null, 2)], { type: "application/geo+json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function setupUIEvents() {
  // Sidebar toggle & drag-to-move by header
  const sidebar = document.getElementById("sidebar");
  const openBtn = document.getElementById("openSidebarBtn");
  const sidebarHeader = sidebar.querySelector(".sidebar-header");
  document.getElementById("toggleSidebarBtn").addEventListener("click", () => {
    sidebar.classList.add("collapsed");
    openBtn.classList.remove("hidden");
  });
  openBtn.addEventListener("click", () => {
    sidebar.classList.remove("collapsed");
    openBtn.classList.add("hidden");
  });
  if (sidebarHeader) {
    let dragging = false, offX = 0, offY = 0;
    sidebarHeader.addEventListener("pointerdown", (e) => {
      if (e.target.closest("button")) return;
      dragging = true;
      const rect = sidebar.getBoundingClientRect();
      offX = e.clientX - rect.left;
      offY = e.clientY - rect.top;
      sidebarHeader.setPointerCapture(e.pointerId);
    });
    sidebarHeader.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      const maxX = Math.max(0, window.innerWidth - sidebar.offsetWidth - 8);
      const maxY = Math.max(0, window.innerHeight - 60);
      sidebar.style.left = `${Math.max(6, Math.min(maxX, e.clientX - offX))}px`;
      sidebar.style.top = `${Math.max(6, Math.min(maxY, e.clientY - offY))}px`;
    });
    const stopDrag = () => { dragging = false; };
    sidebarHeader.addEventListener("pointerup", stopDrag);
    sidebarHeader.addEventListener("pointercancel", stopDrag);
  }

  // Province select & quick search
  const provSelect = document.getElementById("provinceSelect");
  const exportProvBtn = document.getElementById("exportProvinceBtn");
  const provSearchInput = document.getElementById("provinceSearchInput");
  const provSearchBtn = document.getElementById("provinceSearchBtn");
  const provSearchResults = document.getElementById("provinceSearchResults");

  const selectProvinceBySlug = (slug, label) => {
    provSelect.value = slug;
    provSelect.dispatchEvent(new Event("change"));
    if (label) provSearchInput.value = label;
    provSearchResults.classList.remove("open");
  };

  const findProvinces = (raw) => {
    const q = normalizeVN(raw.trim());
    if (!q) return [];
    return (state.summary?.provinces || []).filter((p) => normalizeVN(p.name).includes(q));
  };

  provSearchInput.addEventListener("input", () => {
    const matches = findProvinces(provSearchInput.value).slice(0, 10);
    provSearchResults.innerHTML = "";
    matches.forEach((p) => {
      const li = document.createElement("li");
      li.innerHTML = `<span>${escapeHtml(p.name)}</span><small style="color:#64748b">${p.total_substations} TBA</small>`;
      li.addEventListener("click", () => selectProvinceBySlug(p.slug, p.name));
      provSearchResults.appendChild(li);
    });
    provSearchResults.classList.toggle("open", matches.length > 0);
  });

  const runProvinceSearch = () => {
    const matches = findProvinces(provSearchInput.value);
    if (matches.length > 0) selectProvinceBySlug(matches[0].slug, matches[0].name);
  };
  provSearchBtn.addEventListener("click", runProvinceSearch);
  provSearchInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      runProvinceSearch();
    }
  });
  provSelect.addEventListener("change", async () => {
    state.selectedProvince = provSelect.value;
    exportProvBtn.disabled = state.selectedProvince === "all";
    state.communesGeo = null;
    const commSrc = map.getSource("communes");
    if (state.selectedProvince !== "all") {
      if (window.__EMBEDDED_DATA__?.communes?.[state.selectedProvince]) {
        state.communesGeo = window.__EMBEDDED_DATA__.communes[state.selectedProvince];
      } else {
        try {
          const r = await fetch(`data/communes/${state.selectedProvince}.geojson`);
          if (r.ok) state.communesGeo = await r.json();
        } catch {}
      }
    }
    if (commSrc) commSrc.setData(state.communesGeo || { type: "FeatureCollection", features: [] });
    applyFilters();

    if (state.selectedProvince === "all") {
      map.flyTo({ center: [106.2, 16.3], zoom: 5.4, speed: 1.4 });
    } else {
      const p = (state.summary?.provinces || []).find((x) => x.slug === state.selectedProvince);
      if (p && p.bbox) {
        map.fitBounds(
          [[p.bbox[0], p.bbox[1]], [p.bbox[2], p.bbox[3]]],
          { padding: 60, maxZoom: 10.5, duration: 900 }
        );
      }
    }
  });

  document.getElementById("isolateProvince").addEventListener("change", (e) => {
    state.isolateProvince = e.target.checked;
    applyFilters();
  });

  document.getElementById("resetViewBtn").addEventListener("click", () => {
    provSelect.value = "all";
    state.selectedProvince = "all";
    exportProvBtn.disabled = true;
    applyFilters();
    map.flyTo({ center: [106.2, 16.3], zoom: 5.4, speed: 1.4 });
  });

  // Export selected province GeoJSON
  exportProvBtn.addEventListener("click", () => {
    const slug = state.selectedProvince;
    if (slug === "all") return;
    const subs = getAllSubstations().filter((f) => f.properties.province_slug === slug);
    const lines = (state.linesGeo?.features || []).filter((f) => f.properties.province_slug === slug);
    const provPoly = (state.provincesGeo?.features || []).filter((f) => f.properties.slug === slug);
    downloadJson(
      {
        type: "FeatureCollection",
        metadata: { province_slug: slug, exported_at: new Date().toISOString() },
        features: [...provPoly, ...lines, ...subs],
      },
      `luoi_dien_220_500kv_${slug}.geojson`
    );
  });

  // DXF exporter lives in export_dxf.js; PDF exporter lives in export_pdf.js
  document.getElementById("exportDxfBtn").addEventListener("click", () => exportDxfRegion(null));

  const cropPdfBtn = document.getElementById("cropPdfBtn");
  const cropBoxEl = document.getElementById("cropBox");
  let cropMode = false;
  let cropPt1 = null; // { clientX, clientY, x, y, lngLat }

  const setCropMode = (active) => {
    cropMode = active;
    cropPt1 = null;
    cropBoxEl?.classList.add("hidden");
    cropPdfBtn?.classList.toggle("active-mode", active);
    if (cropPdfBtn) cropPdfBtn.textContent = active ? "✂️ Đang khoanh vùng... (Esc hủy)" : "✂️ Cắt vùng xuất PDF";
    map.getCanvas().style.cursor = active ? "crosshair" : "";
    const hint = document.getElementById("planningHint");
    if (hint) {
      if (active) {
        hint.textContent = "Click góc thứ 1, di chuột rồi click góc thứ 2 để cắt vùng xuất PDF A3 (Esc để hủy).";
        hint.classList.remove("hidden");
      } else {
        hint.classList.add("hidden");
      }
    }
  };

  cropPdfBtn?.addEventListener("click", () => {
    if (state.addPlannedMode) setAddMode(false);
    if (state.drawLineMode) setDrawLineMode(false);
    if (state.dragEditMode) setDragEditMode(false);
    if (state.coordAuditMode) setAuditMode(false);
    setCropMode(!cropMode);
  });

  map.on("mousemove", (e) => {
    if (!cropMode || !cropPt1 || !cropBoxEl) return;
    const ev = e.originalEvent;
    const x0 = Math.min(cropPt1.clientX, ev.clientX);
    const y0 = Math.min(cropPt1.clientY, ev.clientY);
    const w = Math.abs(ev.clientX - cropPt1.clientX);
    const h = Math.abs(ev.clientY - cropPt1.clientY);
    cropBoxEl.style.left = `${x0}px`;
    cropBoxEl.style.top = `${y0}px`;
    cropBoxEl.style.width = `${w}px`;
    cropBoxEl.style.height = `${h}px`;
    cropBoxEl.classList.remove("hidden");
  });

  let pendingCrop = null;
  const cropChoiceModal = document.getElementById("cropChoiceModal");
  const cropBoundsInfo = document.getElementById("cropBoundsInfo");

  document.getElementById("cropExportPdfBtn")?.addEventListener("click", () => {
    cropChoiceModal?.classList.add("hidden");
    if (pendingCrop) exportCroppedPdf(pendingCrop.pt1, pendingCrop.pt2);
    pendingCrop = null;
  });

  document.getElementById("cropExportDxfBtn")?.addEventListener("click", () => {
    cropChoiceModal?.classList.add("hidden");
    if (pendingCrop) {
      const { pt1, pt2 } = pendingCrop;
      exportDxfRegion({
        minLon: Math.min(pt1.lngLat.lng, pt2.lngLat.lng),
        maxLon: Math.max(pt1.lngLat.lng, pt2.lngLat.lng),
        minLat: Math.min(pt1.lngLat.lat, pt2.lngLat.lat),
        maxLat: Math.max(pt1.lngLat.lat, pt2.lngLat.lat),
      });
    }
    pendingCrop = null;
  });

  document.getElementById("cropCancelBtn")?.addEventListener("click", () => {
    cropChoiceModal?.classList.add("hidden");
    pendingCrop = null;
  });

  map.on("click", (e) => {
    if (!cropMode) return;
    const ev = e.originalEvent;
    if (!cropPt1) {
      cropPt1 = { clientX: ev.clientX, clientY: ev.clientY, x: e.point.x, y: e.point.y, lngLat: e.lngLat };
      return;
    }
    const pt1 = cropPt1;
    const pt2 = { clientX: ev.clientX, clientY: ev.clientY, x: e.point.x, y: e.point.y, lngLat: e.lngLat };
    setCropMode(false);
    pendingCrop = { pt1, pt2 };
    if (cropBoundsInfo) {
      const wKm = haversineKm(pt1.lngLat.lng, pt1.lngLat.lat, pt2.lngLat.lng, pt1.lngLat.lat).toFixed(1);
      const hKm = haversineKm(pt1.lngLat.lng, pt1.lngLat.lat, pt1.lngLat.lng, pt2.lngLat.lat).toFixed(1);
      cropBoundsInfo.textContent = `Vùng chọn: ~${wKm} km × ${hKm} km (WGS84). Chọn định dạng xuất:`;
    }
    cropChoiceModal?.classList.remove("hidden");
  });

  // === AutoCAD-style Command Bar (type command + Space/Enter) ===
  const cadBarEl = document.getElementById("cadCmdBar");
  const cadTextEl = document.getElementById("cadCmdText");
  let cadBuffer = "";
  let cadIdleTimer = null;

  const showCadFeedback = (msg, isActive = false) => {
    if (!cadTextEl || !cadBarEl) return;
    cadTextEl.textContent = msg;
    cadBarEl.classList.toggle("active", isActive);
    if (cadIdleTimer) clearTimeout(cadIdleTimer);
    if (!isActive) {
      cadIdleTimer = setTimeout(() => {
        if (!cadBuffer) cadTextEl.textContent = "Gõ lệnh CAD (L, M, CO, E, U, C, DI, PDF, DXF, S, Z) + Space/Enter";
      }, 3200);
    }
  };

  const executeCadCommand = (rawCmd) => {
    const cmd = (rawCmd || "").trim().toUpperCase();
    cadBuffer = "";
    if (!cmd) return;
    if (cmd === "L" || cmd === "PL" || cmd === "LINE") {
      if (state.drawLineMode) {
        document.getElementById("finishLineBtn")?.click();
        showCadFeedback("✓ Hoàn tất vẽ tuyến ĐZ (PL)");
      } else {
        document.getElementById("drawLineBtn")?.click();
        showCadFeedback("PLINE: Click các đỉnh tuyến ĐZ · Space/Enter hoàn tất · U lùi điểm · Esc hủy");
      }
    } else if (cmd === "M" || cmd === "MOVE") {
      document.getElementById("dragEditBtn")?.click();
      showCadFeedback("MOVE: Kéo thả TBA / Nguồn / Đỉnh ĐZ (Esc thoát)");
    } else if (cmd === "CO" || cmd === "CP" || cmd === "COPY") {
      const ok = copySelectedFeature();
      showCadFeedback(ok ? "COPY: Đã copy · Di chuột & bấm Ctrl+V (hoặc gõ PA + Enter)" : "COPY: Hãy click chọn 1 TBA/Nguồn/ĐZ trước");
    } else if (cmd === "PA" || cmd === "PASTE") {
      const ok = pasteClipboardFeature();
      showCadFeedback(ok ? "✓ Đã dán bản sao tại con trỏ" : "PASTE: Chưa có phần tử nào được copy");
    } else if (cmd === "E" || cmd === "ERASE" || cmd === "DEL") {
      const ok = deleteSelectedFeature();
      showCadFeedback(ok ? "✓ ERASE: Đã xóa phần tử (gõ U hoặc Ctrl+Z để hoàn tác)" : "ERASE: Hãy click chọn 1 phần tử trước");
    } else if (cmd === "U" || cmd === "UNDO") {
      if (state.drawLineMode) {
        document.getElementById("undoVertexBtn")?.click();
        showCadFeedback("↩️ Đã lùi 1 đỉnh ĐZ");
      } else {
        performUndo();
        showCadFeedback("↩️ UNDO: Đã hoàn tác thao tác gần nhất");
      }
    } else if (cmd === "C" || cmd === "A" || cmd === "SUB") {
      document.getElementById("addPlannedSubBtn")?.click();
      showCadFeedback("ADD: Click vị trí trên bản đồ để thêm TBA / Nguồn");
    } else if (cmd === "DI" || cmd === "DIST" || cmd === "ID") {
      showCadFeedback("ID/Tọa độ: Click chuột phải vào bất kỳ điểm nào trên bản đồ để xem tọa độ");
    } else if (cmd === "RE" || cmd === "RENAME") {
      const id = state.selectedFeature?.properties?.id;
      const toggle = id && (document.querySelector(`[data-rename-toggle="${CSS.escape(id)}"]`) || document.querySelector(`[data-edit-line-toggle="${CSS.escape(id)}"]`));
      if (toggle) { toggle.click(); showCadFeedback("RENAME: Đang mở ô sửa tên/thông số"); }
      else showCadFeedback("RENAME: Hãy click chọn 1 TBA / Nguồn / ĐZ trước");
    } else if (cmd === "PDF" || cmd === "PLOT") {
      setCropMode(true);
      showCadFeedback("PLOT PDF: Click 2 góc để khoanh vùng xuất PDF A3");
    } else if (cmd === "DXF") {
      document.getElementById("exportDxfBtn")?.click();
      showCadFeedback("DXF: Đang xuất file AutoCAD A3...");
    } else if (cmd === "S" || cmd === "QSAVE" || cmd === "SAVE") {
      document.getElementById("saveEditsBtn")?.click();
      showCadFeedback("QSAVE: Đang lưu & đồng bộ server...");
    } else if (cmd === "Z" || cmd === "ZE") {
      document.getElementById("resetViewBtn")?.click();
      showCadFeedback("ZOOM EXTENTS: Toàn quốc");
    } else {
      showCadFeedback(`Không nhận diện lệnh "${cmd}" (Hỗ trợ: L, PL, M, CO, PA, E, U, C, RE, DI, PDF, DXF, S, Z)`);
    }
  };

  // Export all
  document.getElementById("exportAllBtn").addEventListener("click", () => {
    downloadJson(
      {
        type: "FeatureCollection",
        metadata: { scope: "Vietnam 110/220/500kV", exported_at: new Date().toISOString() },
        features: [
          ...(state.linesGeo?.features || []),
          ...getAllPlannedLines(),
          ...getAllSubstations(),
        ],
      },
      "vietnam_luoi_dien_110_220_500kv_all.geojson"
    );
  });

  // Import custom GeoJSON or KML (both Point substations/plants AND LineString transmission lines)
  const parseKmlToFeatures = (kmlText) => {
    const doc = new DOMParser().parseFromString(kmlText, "text/xml");
    const feats = [];
    doc.querySelectorAll("Placemark").forEach((pm) => {
      const name = pm.querySelector("name")?.textContent?.trim() || "";
      const parseCoords = (raw) =>
        raw.trim().split(/\s+/).map((tok) => {
          const [lo, la] = tok.split(",").map(Number);
          return isFinite(lo) && isFinite(la) ? [lo, la] : null;
        }).filter(Boolean);
      const ls = pm.querySelector("LineString coordinates");
      if (ls) {
        const coords = parseCoords(ls.textContent);
        if (coords.length >= 2) feats.push({ type: "Feature", geometry: { type: "LineString", coordinates: coords }, properties: { name } });
      }
      const pt = pm.querySelector("Point coordinates");
      if (pt) {
        const coords = parseCoords(pt.textContent);
        if (coords.length >= 1) feats.push({ type: "Feature", geometry: { type: "Point", coordinates: coords[0] }, properties: { name } });
      }
    });
    return feats;
  };

  // Download sample CSV template for batch planning import (Excel UTF-8)
  document.getElementById("renameHintBtn")?.addEventListener("click", () => {
    const hint = document.getElementById("planningHint");
    if (hint) {
      hint.textContent = "Click vào bất kỳ TBA hoặc Nguồn điện nào trên bản đồ (kể cả từ OpenInfraMap) → bấm '✏️ Đổi tên'.";
      hint.classList.remove("hidden");
    }
  });

  async function pushEditsToServer() {
    const bundle = buildEditsBundle();
    try {
      const res = await fetch("/api/edits", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(bundle),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.ok) {
        state.lastServerSyncAt = data.updatedAt || bundle.updatedAt;
        return { ok: true, updatedAt: state.lastServerSyncAt };
      }
      return { ok: false, configured: data.configured !== false, error: data.error || `HTTP ${res.status}` };
    } catch (err) {
      return { ok: false, configured: false, error: err.message };
    }
  }

  async function pullEditsFromServer() {
    if (window.__EMBEDDED_DATA__) return;
    try {
      const res = await fetch("/api/edits", { cache: "no-store" });
      if (!res.ok) return;
      const srv = await res.json();
      if (!srv || srv.kind !== "vn_power_map_edits" || !srv.updatedAt) return;
      if (srv.updatedAt === state.lastServerSyncAt) return;
      state.lastServerSyncAt = srv.updatedAt;
      // Apply server authoritative state
      state.plannedFeatures = Array.isArray(srv.plannedFeatures) ? srv.plannedFeatures : [];
      state.userPlannedLines = Array.isArray(srv.userPlannedLines) ? srv.userPlannedLines : [];
      state.nameOverrides = srv.nameOverrides || {};
      state.propOverrides = srv.propOverrides || {};
      state.editedProvinces = srv.editedProvinces || {};
      state.editLog = Array.isArray(srv.editLog) ? srv.editLog : [];
      state.deletedIds = Array.isArray(srv.deletedIds) ? srv.deletedIds : [];
      if (srv.movedOverrides) localStorage.setItem(STORAGE_MOVED_KEY, JSON.stringify(srv.movedOverrides));
      savePlannedToStorage();
      savePlannedLinesToStorage();
      saveNameOverridesToStorage();
      savePropOverridesToStorage();
      saveEditedProvincesToStorage();
      saveEditLogToStorage();
      saveDeletedIdsToStorage();
      applyDeletedIds();
      applyMovedOverrides();
      applyNameOverrides();
      rebuildEditedProvincesFromData();
      map.getSource("substations")?.setData(state.substationsGeo);
      map.getSource("plants")?.setData(state.plantsGeo);
      map.getSource("lines")?.setData(state.linesGeo);
      map.getSource("planned")?.setData({ type: "FeatureCollection", features: state.plannedFeatures });
      syncPlannedLinesSource();
      syncEditedProvincesVisuals();
      updateStatsAndList();
    } catch { /* ignore transient network error */ }
  }

  setInterval(pullEditsFromServer, 15000);

  document.getElementById("saveEditsBtn")?.addEventListener("click", async () => {
    const btn = document.getElementById("saveEditsBtn");
    if (state.selectedProvince && state.selectedProvince !== "all") {
      markProvinceEdited(state.selectedProvince);
    }
    rebuildEditedProvincesFromData();
    savePlannedToStorage();
    savePlannedLinesToStorage();
    saveNameOverridesToStorage();
    saveEditedProvincesToStorage();
    saveEditLogToStorage();
    syncEditedProvincesVisuals();

    const stEl = document.getElementById("saveEditsStatus");
    if (btn) btn.disabled = true;
    const srvRes = await pushEditsToServer();
    if (btn) btn.disabled = false;

    if (stEl) {
      const now = new Date().toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
      const nLogs = (state.editLog || []).length;
      if (srvRes.ok) {
        stEl.style.color = "#15803d";
        stEl.textContent = `✓ Đã đồng bộ server lúc ${now} (${nLogs} mục chỉnh sửa)`;
      } else {
        stEl.style.color = "#b45309";
        stEl.textContent = `✓ Đã lưu máy lúc ${now} (chưa gắn KV MAP_EDITS trên Cloudflare)`;
      }
      stEl.classList.remove("hidden");
    }
  });

  // Top-right Edit Notification Tab toggle + history modal close + Copy/Paste buttons
  document.getElementById("undoEditBtn")?.addEventListener("click", performUndo);
  document.getElementById("copyFeatBtn")?.addEventListener("click", () => copySelectedFeature());
  document.getElementById("pasteFeatBtn")?.addEventListener("click", () => pasteClipboardFeature());
  document.getElementById("deleteFeatBtn")?.addEventListener("click", () => deleteSelectedFeature());
  map.on("mousemove", (e) => { state.lastMouseLngLat = e.lngLat; });
  document.getElementById("clearEditLogBtn")?.addEventListener("click", clearAllEditLogs);
  document.getElementById("clearEditLogModalBtn")?.addEventListener("click", clearAllEditLogs);
  document.getElementById("closeEditLogModalBtn")?.addEventListener("click", () => {
    document.getElementById("editLogModal")?.classList.add("hidden");
  });
  document.getElementById("editLogModal")?.addEventListener("click", (ev) => {
    if (ev.target?.id === "editLogModal") ev.target.classList.add("hidden");
  });
  document.getElementById("closeImportBatchBtn")?.addEventListener("click", () => {
    document.getElementById("importBatchModal")?.classList.add("hidden");
  });
  document.getElementById("importBatchModal")?.addEventListener("click", (ev) => {
    if (ev.target?.id === "importBatchModal") ev.target.classList.add("hidden");
  });
  document.getElementById("toggleEditLogBtn")?.addEventListener("click", () => {
    const body = document.getElementById("editLogBody");
    const btn = document.getElementById("toggleEditLogBtn");
    if (!body || !btn) return;
    const willHide = !body.classList.contains("hidden");
    body.classList.toggle("hidden", willHide);
    btn.textContent = willHide ? "Hiện" : "Ẩn";
  });

  document.getElementById("exportEditsBtn")?.addEventListener("click", () => {
    rebuildEditedProvincesFromData();
    const bundle = buildEditsBundle();
    const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json;charset=utf-8" });
    const u = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = u;
    a.download = "map_edits.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(u), 2000);
  });

  document.getElementById("removeImportedBtn")?.addEventListener("click", () => {
    const allUser = [...state.plannedFeatures, ...state.userPlannedLines];
    if (!allUser.length) {
      alert("Hiện chưa có dữ liệu nhập nào để gỡ.");
      return;
    }
    // Find latest import_batch first; fallback to all imported/planned items
    const batches = [...new Set(allUser.map((f) => f.properties?.import_batch).filter(Boolean))];
    let removeBatch = null;
    let label = "";
    let count = 0;
    if (batches.length) {
      removeBatch = batches[batches.length - 1];
      const matched = allUser.filter((f) => f.properties?.import_batch === removeBatch);
      const fname = matched[0]?.properties?.import_file || "file vừa nhập";
      count = matched.length;
      label = `${count} đối tượng từ "${fname}"`;
    } else {
      count = allUser.length;
      label = `toàn bộ ${count} đối tượng quy hoạch đã nhập`;
    }
    if (!confirm(`Gỡ ${label} khỏi bản đồ?`)) return;
    pushUndoSnapshot(`gỡ ${label}`);

    if (removeBatch) {
      state.plannedFeatures = state.plannedFeatures.filter((f) => f.properties?.import_batch !== removeBatch);
      state.userPlannedLines = state.userPlannedLines.filter((f) => f.properties?.import_batch !== removeBatch);
      state.editLog = (state.editLog || []).filter((x) => x.import_batch !== removeBatch && x.id !== removeBatch);
    } else {
      state.plannedFeatures = [];
      state.userPlannedLines = [];
      state.editLog = (state.editLog || []).filter((x) => x.action !== "import");
    }
    savePlannedToStorage();
    savePlannedLinesToStorage();
    saveEditLogToStorage();
    map.getSource("planned")?.setData({ type: "FeatureCollection", features: state.plannedFeatures });
    syncPlannedLinesSource();
    syncEditedProvincesVisuals();
    updateStatsAndList();
    const stEl = document.getElementById("saveEditsStatus");
    if (stEl) {
      stEl.style.color = "#b45309";
      stEl.textContent = `✓ Đã gỡ ${count} đối tượng · Bấm Lưu chỉnh sửa để đồng bộ server`;
      stEl.classList.remove("hidden");
    }
  });

  document.getElementById("downloadCsvTplBtn")?.addEventListener("click", () => {
    const csv = [
      "\uFEFFname,kind,voltage_kv,capacity,stage,lat,lon,to_lat,to_lon",
      "TBA 220kV Quy hoạch mẫu,tba,220,2x250 MVA,Quy hoạch 2026-2030,18.7500,105.6200,,",
      "NMĐ Mặt trời mẫu,solar,110,50 MW,Quy hoạch 2026-2030,18.8200,105.5500,,",
      "ĐZ 220kV Nối mẫu,line,220,2 mạch,Quy hoạch 2026-2030,18.7500,105.6200,18.6700,105.6800",
    ].join("\r\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const u = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = u; a.download = "mau_quy_hoach_luoi_dien.csv"; a.click();
    setTimeout(() => URL.revokeObjectURL(u), 2000);
  });

  // Parse AutoCAD DXF (UTM 48N) -> GeoJSON features, auto-skipping frame/background & existing grid duplicates
  const parseDxfToFeatures = (dxfText) => {
    const rawLines = dxfText.replace(/\r\n/g, "\n").split("\n");
    const pairs = [];
    for (let i = 0; i + 1 < rawLines.length; i += 2) {
      pairs.push([rawLines[i].trim(), rawLines[i + 1].trim()]);
    }
    const skipLayers = /^(KHUNG_A3|NEN_|RANH_GIOI|CHU_GIAI|TEN_TINH)/i;
    const decodeDxfUni = (s) => s.replace(/\\U\+([0-9A-Fa-f]{4})/g, (_, h) => String.fromCharCode(parseInt(h, 16)));
    const inferKvFromDxf = (lay, aci) => {
      if (/500/.test(lay) || aci === 3) return 500;
      if (/220/.test(lay) || aci === 1) return 220;
      if (/110/.test(lay) || aci === 5) return 110;
      return 220;
    };

    const existSubPts = (state.substationsGeo?.features || []).map((f) => wgs84ToUtm48n(f.geometry.coordinates[0], f.geometry.coordinates[1]));
    const existLineMids = (state.linesGeo?.features || []).map((f) => {
      const cs = f.geometry.coordinates, m = cs[Math.floor(cs.length / 2)];
      return wgs84ToUtm48n(m[0], m[1]);
    });
    const isNearAny = (x, y, arr, tol) => arr.some(([ox, oy]) => Math.hypot(x - ox, y - oy) < tol);

    let inEntities = false;
    const rawEntities = [];
    let cur = null;
    for (let i = 0; i < pairs.length; i++) {
      const [c, v] = pairs[i];
      if (c === "2" && v === "ENTITIES") { inEntities = true; continue; }
      if (inEntities && c === "0" && v === "ENDSEC") { if (cur) rawEntities.push(cur); break; }
      if (!inEntities) continue;
      if (c === "0") {
        if (cur) rawEntities.push(cur);
        cur = { type: v, layer: "0", aci: 0, pts: [], x: null, y: null, r: 0, text: "" };
      } else if (cur) {
        if (c === "8") cur.layer = v;
        else if (c === "62") cur.aci = Number(v) || 0;
        else if (c === "1") cur.text = decodeDxfUni(v);
        else if (c === "40") cur.r = Number(v) || 0;
        else if (c === "10") {
          const xv = Number(v);
          if (cur.type === "LWPOLYLINE") cur.pts.push([xv, 0]);
          else cur.x = xv;
        } else if (c === "20") {
          const yv = Number(v);
          if (cur.type === "LWPOLYLINE" && cur.pts.length) cur.pts[cur.pts.length - 1][1] = yv;
          else cur.y = yv;
        } else if (c === "11" && cur.type === "LINE") cur.x2 = Number(v);
        else if (c === "21" && cur.type === "LINE") cur.y2 = Number(v);
      }
    }

    const texts = rawEntities.filter((e) => e.type === "TEXT" && e.x != null && e.y != null && e.text && !skipLayers.test(e.layer));
    const nearestText = (x, y, maxD = 8000) => {
      let best = "", bestD = maxD;
      for (const t of texts) {
        const d = Math.hypot(x - t.x, y - t.y);
        if (d < bestD) { bestD = d; best = t.text; }
      }
      return best;
    };

    const feats = [];
    for (const e of rawEntities) {
      if (skipLayers.test(e.layer)) continue;
      const kv = inferKvFromDxf(e.layer, e.aci);
      if ((e.type === "CIRCLE" || e.type === "POINT") && e.x > 100000 && e.y > 500000) {
        if (isNearAny(e.x, e.y, existSubPts, 300)) continue;
        const [lo, la] = utm48nToWgs84(e.x, e.y);
        feats.push({
          type: "Feature",
          geometry: { type: "Point", coordinates: [Number(lo.toFixed(6)), Number(la.toFixed(6))] },
          properties: { name: nearestText(e.x, e.y) || `TBA ${kv}kV (CAD)`, voltage_kv: kv, stage: "Quy hoạch (nhập DXF)" },
        });
      } else if (e.type === "LWPOLYLINE" && e.pts.length >= 2) {
        if (e.pts.length === 2 && Math.hypot(e.pts[0][0] - e.pts[1][0], e.pts[0][1] - e.pts[1][1]) < 3000 && /TBA/i.test(e.layer)) continue;
        const valid = e.pts.filter(([x, y]) => x > 100000 && y > 500000);
        if (valid.length < 2) continue;
        const mid = valid[Math.floor(valid.length / 2)];
        if (isNearAny(mid[0], mid[1], existLineMids, 250)) continue;
        const coords = valid.map(([x, y]) => { const [lo, la] = utm48nToWgs84(x, y); return [Number(lo.toFixed(6)), Number(la.toFixed(6))]; });
        feats.push({
          type: "Feature",
          geometry: { type: "LineString", coordinates: coords },
          properties: { name: nearestText(mid[0], mid[1], 12000) || `ĐZ ${kv}kV (CAD)`, voltage_kv: kv, stage: "Quy hoạch (nhập DXF)" },
        });
      } else if (e.type === "LINE" && e.x > 100000 && e.y > 500000 && e.x2 > 100000 && e.y2 > 500000) {
        const mx = (e.x + e.x2) / 2, my = (e.y + e.y2) / 2;
        if (isNearAny(mx, my, existLineMids, 250)) continue;
        const [lo1, la1] = utm48nToWgs84(e.x, e.y), [lo2, la2] = utm48nToWgs84(e.x2, e.y2);
        feats.push({
          type: "Feature",
          geometry: { type: "LineString", coordinates: [[Number(lo1.toFixed(6)), Number(la1.toFixed(6))], [Number(lo2.toFixed(6)), Number(la2.toFixed(6))]] },
          properties: { name: nearestText(mx, my, 12000) || `ĐZ ${kv}kV (CAD)`, voltage_kv: kv, stage: "Quy hoạch (nhập DXF)" },
        });
      }
    }
    return feats;
  };

  // Parse CSV (Excel UTF-8): name,kind,voltage_kv,capacity,stage,lat,lon,to_lat,to_lon
  const parseCsvToFeatures = (csvText) => {
    const rows = csvText.replace(/^\uFEFF/, "").replace(/\r\n/g, "\n").split("\n").map((r) => r.trim()).filter(Boolean);
    if (rows.length < 2) return [];
    const headers = rows[0].split(",").map((h) => h.trim().toLowerCase());
    const idx = (k) => headers.indexOf(k);
    const feats = [];
    for (let i = 1; i < rows.length; i++) {
      const cols = rows[i].split(",").map((c) => c.trim());
      const name = cols[idx("name")] || `Công trình #${i}`;
      const kind = (cols[idx("kind")] || "tba").toLowerCase();
      const kv = Number(cols[idx("voltage_kv")]) || 220;
      const cap = cols[idx("capacity")] || "";
      const stage = cols[idx("stage")] || "Quy hoạch 2026-2030";
      const lat = Number(cols[idx("lat")]), lon = Number(cols[idx("lon")]);
      const toLat = Number(cols[idx("to_lat")]), toLon = Number(cols[idx("to_lon")]);
      if (!isFinite(lat) || !isFinite(lon)) continue;
      if (kind === "line" && isFinite(toLat) && isFinite(toLon) && toLat !== 0 && toLon !== 0) {
        feats.push({
          type: "Feature",
          geometry: { type: "LineString", coordinates: [[lon, lat], [toLon, toLat]] },
          properties: { name, voltage_kv: kv, circuits: cap || "2", stage },
        });
      } else {
        const isPlant = ["solar", "hydro", "wind", "thermal", "biomass"].includes(kind);
        feats.push({
          type: "Feature",
          geometry: { type: "Point", coordinates: [lon, lat] },
          properties: {
            name,
            feature_kind: isPlant ? "plant" : "substation",
            plant_type: isPlant ? kind : null,
            plant_label: isPlant ? (PLANT_LABELS[kind] || "Nguồn điện") : "",
            icon_id: isPlant ? `plant-${kind}-${kv}-planned` : `sub-${kv}-planned`,
            voltage_kv: kv,
            capacity: cap,
            stage,
          },
        });
      }
    }
    return feats;
  };

  document.getElementById("importGeojsonInput").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const lname = file.name.toLowerCase();
      const parsedJson = (!lname.endsWith(".dxf") && !lname.endsWith(".csv") && !lname.endsWith(".kml") && !text.trim().startsWith("<"))
        ? JSON.parse(text)
        : null;
      if (parsedJson && parsedJson.kind === "vn_power_map_edits") {
        applyEditsBundle(parsedJson, true);
        map.getSource("substations")?.setData(state.substationsGeo);
        map.getSource("plants")?.setData(state.plantsGeo);
        map.getSource("lines")?.setData(state.linesGeo);
        map.getSource("planned")?.setData({ type: "FeatureCollection", features: state.plannedFeatures });
        syncPlannedLinesSource();
        syncEditedProvincesVisuals();
        updateStatsAndList();
        alert(`Đã nạp file chỉnh sửa (${Object.keys(state.editedProvinces).length} vùng đã chỉnh sửa).`);
        e.target.value = "";
        return;
      }
      const rawFeats = lname.endsWith(".dxf")
        ? parseDxfToFeatures(text)
        : lname.endsWith(".csv")
          ? parseCsvToFeatures(text)
          : (lname.endsWith(".kml") || text.trim().startsWith("<"))
            ? parseKmlToFeatures(text)
            : (parsedJson?.features || []);
      let addedPts = 0, addedLines = 0;
      const batchId = `batch_${Date.now()}`;
      if (rawFeats.length) pushUndoSnapshot(`nhập file "${file.name}"`);
      const inferKv = (p) => {
        const v = Number(p.voltage_kv || p.voltage || 0);
        if (v >= 500 || /500\s*kv/i.test(p.name || "")) return 500;
        if (v >= 220 || /220\s*kv/i.test(p.name || "")) return 220;
        if (v >= 110 || /110\s*kv/i.test(p.name || "")) return 110;
        return 220;
      };
      rawFeats.forEach((f, idx) => {
        const p = f.properties || {};
        const g = f.geometry;
        if (!g) return;
        const kv = inferKv(p);
        if (g.type === "Point") {
          state.plannedFeatures.push({
            type: "Feature",
            geometry: g,
            properties: {
              id: p.id || `imported_pt_${Date.now()}_${idx}`,
              name: p.name || `TBA nhập #${idx + 1}`,
              feature_kind: p.feature_kind || "substation",
              plant_type: p.plant_type || null,
              plant_label: p.plant_label || "",
              icon_id: p.icon_id || p.icon || "",
              voltage_kv: kv,
              voltage_label: p.voltage_label || `${kv} kV`,
              capacity: p.capacity || "",
              province: p.province || "Tự nhập",
              province_slug: p.province_slug || (state.selectedProvince !== "all" ? state.selectedProvince : "chua_xac_dinh"),
              status: "planned",
              stage: p.stage || "Quy hoạch (nhập file)",
              import_batch: batchId,
              import_file: file.name,
            },
          });
          addedPts++;
        } else if (g.type === "LineString" || g.type === "MultiLineString") {
          const coordSets = g.type === "LineString" ? [g.coordinates] : g.coordinates;
          coordSets.forEach((coords, subIdx) => {
            if (!coords || coords.length < 2) return;
            state.userPlannedLines.push({
              type: "Feature",
              geometry: { type: "LineString", coordinates: coords },
              properties: {
                id: p.id || `imported_ln_${Date.now()}_${idx}_${subIdx}`,
                name: p.name || `ĐZ ${kv}kV nhập #${idx + 1}`,
                voltage_kv: kv,
                circuits: p.circuits || "2",
                length_km: calcLineLengthKm(coords),
                province: p.province || "Tự nhập",
                province_slug: p.province_slug || (state.selectedProvince !== "all" ? state.selectedProvince : "chua_xac_dinh"),
                status: "planned",
                stage: p.stage || "Quy hoạch (nhập file)",
                import_batch: batchId,
                import_file: file.name,
              },
            });
            addedLines++;
          });
        }
      });
      savePlannedToStorage();
      savePlannedLinesToStorage();
      if (addedPts + addedLines > 0) {
        const batchPts = state.plannedFeatures.filter((f) => f.properties?.import_batch === batchId);
        const nTba = batchPts.filter((f) => f.properties?.feature_kind !== "plant").length;
        const nPl = batchPts.filter((f) => f.properties?.feature_kind === "plant").length;
        const firstFeat = batchPts[0] || state.userPlannedLines.find((f) => f.properties?.import_batch === batchId);
        const firstCoord = firstFeat?.geometry?.type === "LineString"
          ? lineMidpoint(firstFeat.geometry.coordinates)
          : firstFeat?.geometry?.coordinates || null;
        recordEditLog({
          action: "import",
          kind: "File",
          id: batchId,
          import_batch: batchId,
          name: file.name,
          detail: `Nhập "${file.name}" (${nTba} TBA · ${nPl} Nguồn · ${addedLines} ĐZ) — bấm để xem chi tiết`,
          province: firstFeat?.properties?.province || "",
          coords: firstCoord,
        });
      }
      map.getSource("planned").setData({ type: "FeatureCollection", features: state.plannedFeatures });
      syncPlannedLinesSource();
      updateStatsAndList();
      alert(`Đã nhập ${addedPts} điểm (TBA/nguồn) và ${addedLines} tuyến đường dây từ ${file.name}.`);
    } catch (err) {
      alert("File GeoJSON/KML không hợp lệ: " + err.message);
    }
    e.target.value = "";
  });

  // Filter checkboxes
  const bindChk = (id, key) => {
    document.getElementById(id).addEventListener("change", (e) => {
      state[key] = e.target.checked;
      applyFilters();
    });
  };
  bindChk("chk500", "show500");
  bindChk("chk220", "show220");
  bindChk("chk110", "show110");
  bindChk("chkSubstations", "showSubstations");
  bindChk("chkLines", "showLines");
  bindChk("chkPlantSolar", "showPlantSolar");
  bindChk("chkPlantHydro", "showPlantHydro");
  bindChk("chkPlantWind", "showPlantWind");
  bindChk("chkPlantThermal", "showPlantThermal");
  bindChk("chkPlantBiomass", "showPlantBiomass");
  bindChk("chkProvinces", "showProvinces");
  bindChk("chkPlanned", "showPlanned");

  // Top toolbar panel hide/show (click anywhere on the pill header)
  const bindPanelToggle = (btnId, bodyId) => {
    const btn = document.getElementById(btnId);
    const body = document.getElementById(bodyId);
    if (!btn || !body) return;
    const head = btn.closest(".right-card-head") || btn;
    head.addEventListener("click", () => {
      const hidden = body.classList.toggle("hidden");
      btn.textContent = hidden ? "▾" : "▴";
    });
    btn.textContent = body.classList.contains("hidden") ? "▾" : "▴";
  };
  bindPanelToggle("togglePlanningPanelBtn", "planningPanelBody");
  bindPanelToggle("toggleLayersPanelBtn", "layersPanelBody");
  bindPanelToggle("toggleLegendPanelBtn", "legendPanelBody");

  // Search by Coordinates (Lat, Lon)
  const coordSearchInput = document.getElementById("coordSearchInput");
  const coordSearchBtn = document.getElementById("coordSearchBtn");
  let coordSearchMarker = null;

  const runCoordSearch = () => {
    const raw = coordSearchInput.value.trim();
    const nums = raw.match(/-?\d+(?:\.\d+)?/g);
    if (!nums || nums.length < 2) {
      alert("Nhập đúng dạng tọa độ Lat, Lon (VD: 21.0285, 105.8542)");
      return;
    }
    let lat = parseFloat(nums[0]);
    let lon = parseFloat(nums[1]);
    // Auto-swap if user pasted Lon, Lat for Vietnam
    if (lat > 90 && lon <= 90) [lat, lon] = [lon, lat];
    if (lat < -90 || lat > 90 || lon < -180 || lon > 180) {
      alert("Tọa độ ngoài phạm vi hợp lệ.");
      return;
    }
    const [ux, uy] = wgs84ToUtm48n(lon, lat);
    const nearest = getAllSubstations()
      .map((f) => ({ name: f.properties.name, kv: f.properties.voltage_kv, d: haversineKm(lon, lat, f.geometry.coordinates[0], f.geometry.coordinates[1]) }))
      .sort((a, b) => a.d - b.d)
      .slice(0, 3);
    const nearRows = nearest.map((n) => `<tr><td>${n.kv} kV</td><td>${escapeHtml(n.name)} (<strong>${n.d.toFixed(2)} km</strong>)</td></tr>`).join("");

    if (coordSearchMarker) coordSearchMarker.remove();
    coordSearchMarker = new maplibregl.Marker({ color: "#e11d48" }).setLngLat([lon, lat]).addTo(map);
    map.flyTo({ center: [lon, lat], zoom: Math.max(map.getZoom(), 13), speed: 1.4 });
    if (activePopup) activePopup.remove();
    activePopup = new maplibregl.Popup({ offset: 14 })
      .setLngLat([lon, lat])
      .setHTML(`
        <div class="popup-title">📍 Vị trí tọa độ</div>
        <table class="popup-table">
          <tr><td>WGS84</td><td><code>${lat.toFixed(6)}, ${lon.toFixed(6)}</code></td></tr>
          <tr><td>UTM 48N</td><td><code>${ux.toFixed(1)}, ${uy.toFixed(1)}</code></td></tr>
          <tr><td colspan="2" style="padding-top:6px;font-weight:600;color:#475569;">3 TBA gần nhất:</td></tr>
          ${nearRows}
        </table>
        <div class="popup-links">
          <a href="https://www.google.com/maps?q=${lat.toFixed(6)},${lon.toFixed(6)}&t=k" target="_blank" rel="noopener">Google Maps ↗</a>
          <a href="https://openinframap.org/#15/${lat.toFixed(5)}/${lon.toFixed(5)}" target="_blank" rel="noopener">OpenInfraMap ↗</a>
        </div>
      `)
      .addTo(map);
    activePopup.on("close", () => {
      if (coordSearchMarker) { coordSearchMarker.remove(); coordSearchMarker = null; }
    });
  };
  coordSearchBtn.addEventListener("click", runCoordSearch);
  coordSearchInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      runCoordSearch();
    }
  });

  // Basemap switcher
  document.querySelectorAll(".basemap-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.basemap;
      state.basemap = target;
      document.querySelectorAll(".basemap-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      Object.entries(BASEMAPS).forEach(([k, cfg]) => {
        const vis = k === target ? "visible" : "none";
        map.setLayoutProperty(`basemap-${k}`, "visibility", vis);
        if (cfg.overlayTiles) {
          map.setLayoutProperty(`basemap-${k}-overlay`, "visibility", vis);
        }
      });
    });
  });

  // Add Planned Substation Mode
  const addBtn = document.getElementById("addPlannedSubBtn");
  const hint = document.getElementById("planningHint");
  const modal = document.getElementById("plannedModal");

  const setAddMode = (active) => {
    state.addPlannedMode = active;
    addBtn.classList.toggle("active-mode", active);
    addBtn.textContent = active ? "Đang chọn vị trí trên bản đồ... (Hủy)" : "+ Thêm TBA quy hoạch (Click bản đồ)";
    hint.classList.toggle("hidden", !active);
    map.getCanvas().style.cursor = active ? "crosshair" : "";
  };

  // Helper: auto-collapse "☰ Chỉnh sửa" panel right after picking an editing tool
  const collapsePlanningPanel = () => {
    const body = document.getElementById("planningPanelBody");
    const tBtn = document.getElementById("togglePlanningPanelBtn");
    if (body && !body.classList.contains("hidden")) {
      body.classList.add("hidden");
      if (tBtn) tBtn.textContent = "Hiện";
    }
  };
  ["addPlannedSubBtn", "connectTwoSubsBtn", "drawLineBtn", "dragEditBtn", "renameHintBtn"].forEach((btnId) => {
    document.getElementById(btnId)?.addEventListener("click", () => {
      setTimeout(collapsePlanningPanel, 0);
    });
  });

  // Coordinate inspection via right-click (contextmenu) anywhere on the map
  const coordBar = document.getElementById("coordBar");
  let auditMarker = null;

  const setAuditMode = (active) => {
    state.coordAuditMode = active;
    if (coordBar) coordBar.classList.toggle("hidden", !active);
    if (!active && auditMarker) { auditMarker.remove(); auditMarker = null; }
  };

  const showRightClickCoordPopup = (e) => {
    const { lat, lng } = e.lngLat;
    const [ux, uy] = wgs84ToUtm48n(lng, lat);
    const prov = map.queryRenderedFeatures(e.point, { layers: ["provinces-fill"] })[0]?.properties?.name || "—";
    const nearest = getAllSubstations()
      .map((f) => ({ name: f.properties.name, kv: f.properties.voltage_kv, d: haversineKm(lng, lat, f.geometry.coordinates[0], f.geometry.coordinates[1]) }))
      .sort((a, b) => a.d - b.d)
      .slice(0, 3);
    const nearRows = nearest.map((n) => `<tr><td>${n.kv} kV</td><td>${escapeHtml(n.name)} (<strong>${n.d.toFixed(2)} km</strong>)</td></tr>`).join("");
    const latLonStr = `${lat.toFixed(6)}, ${lng.toFixed(6)}`;

    if (auditMarker) auditMarker.remove();
    auditMarker = new maplibregl.Marker({ color: "#0f766e" }).setLngLat([lng, lat]).addTo(map);
    if (activePopup) activePopup.remove();
    activePopup = new maplibregl.Popup({ offset: 14 })
      .setLngLat([lng, lat])
      .setHTML(`
        <div class="popup-title">📍 Tọa độ điểm (Chuột phải)</div>
        <table class="popup-table">
          <tr><td>Tỉnh / TP</td><td><strong>${escapeHtml(prov)}</strong></td></tr>
          <tr><td>WGS84</td><td><code>${latLonStr}</code></td></tr>
          <tr><td>UTM 48N</td><td><code>${ux.toFixed(1)}, ${uy.toFixed(1)}</code></td></tr>
          <tr><td colspan="2" style="padding-top:6px;font-weight:600;color:#475569;">3 TBA gần nhất:</td></tr>
          ${nearRows}
        </table>
        <button id="copyCoordBtn" class="btn btn-primary btn-sm" style="width:100%;margin-top:8px;">Copy Lat, Lon</button>
        <div class="popup-links">
          <a href="https://www.google.com/maps?q=${lat.toFixed(6)},${lng.toFixed(6)}&t=k" target="_blank" rel="noopener">Google Maps ↗</a>
          <a href="https://openinframap.org/#15/${lat.toFixed(5)}/${lng.toFixed(5)}" target="_blank" rel="noopener">OpenInfraMap ↗</a>
        </div>
      `)
      .addTo(map);
    activePopup.on("close", () => {
      if (auditMarker) { auditMarker.remove(); auditMarker = null; }
    });
    setTimeout(() => {
      const cb = document.getElementById("copyCoordBtn");
      if (cb) cb.addEventListener("click", () => {
        navigator.clipboard?.writeText(latLonStr);
        cb.textContent = "Đã copy: " + latLonStr;
      });
    }, 0);
  };

  map.on("contextmenu", (e) => {
    e.preventDefault();
    // If editing a line and right-clicking an orange corner vertex -> delete that vertex cleanly!
    if (state.dragEditMode && state.selectedEditLine) {
      const vHit = map.queryRenderedFeatures(hitBox(e.point, 12), { layers: ["edit-vertices-circle"] })[0];
      if (vHit && vHit.properties?.isMid !== true) {
        const feat = state.selectedEditLine.feature;
        const coords = feat.geometry?.coordinates;
        if (coords && coords.length > 2) {
          const vIdx = Number(vHit.properties.vIdx);
          cacheBaseFeature(feat);
          pushUndoSnapshot(`xóa đỉnh ĐZ "${feat.properties?.name || ""}"`);
          coords.splice(vIdx, 1);
          feat.properties.length_km = calcLineLengthKm(coords);
          if (state.userPlannedLines.includes(feat)) savePlannedLinesToStorage();
          else if (feat.properties?.id) saveMovedOverride(feat.properties.id, coords);
          syncPlannedLinesSource();
          renderEditVertices();
          updateStatsAndList();
          showCadFeedback(`✓ Đã xóa đỉnh #${vIdx + 1} (Ctrl+Z hoàn tác) · Còn ${coords.length} đỉnh`);
          return;
        }
      }
    }
    showRightClickCoordPopup(e);
  });

  addBtn.addEventListener("click", () => {
    if (state.coordAuditMode) setAuditMode(false);
    if (state.drawLineMode) setDrawLineMode(false);
    setAddMode(!state.addPlannedMode);
  });

  // Draw Planned Transmission Line Mode
  const drawLineBtn = document.getElementById("drawLineBtn");
  const drawLineControls = document.getElementById("drawLineControls");
  const lineModal = document.getElementById("plannedLineModal");

  const renderDraftLine = () => {
    const src = map.getSource("draft-line");
    if (!src) return;
    const feats = state.draftLineCoords.map((c) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: c },
      properties: {},
    }));
    if (state.draftLineCoords.length >= 2) {
      feats.unshift({
        type: "Feature",
        geometry: { type: "LineString", coordinates: state.draftLineCoords },
        properties: {},
      });
    }
    src.setData({ type: "FeatureCollection", features: feats });
  };

  const setDrawLineMode = (active) => {
    state.drawLineMode = active;
    if (!active) {
      state.draftLineCoords = [];
      renderDraftLine();
    }
    drawLineBtn.classList.toggle("active-mode", active);
    drawLineBtn.textContent = active ? "Đang vẽ tuyến ĐZ... (Click các điểm)" : "+ Vẽ tuyến ĐZ quy hoạch (Click các điểm)";
    drawLineControls.classList.toggle("hidden", !active);
    hint.textContent = active
      ? "Click lần lượt các điểm (hoặc TBA) để vẽ tuyến ĐZ, sau đó bấm 'Hoàn tất'. Nhấn Esc để hủy."
      : "Click vào vị trí bất kỳ trên bản đồ để đặt TBA quy hoạch mới. Nhấn Esc để hủy.";
    hint.classList.toggle("hidden", !active && !state.addPlannedMode);
    map.getCanvas().style.cursor = active ? "crosshair" : "";
  };

  drawLineBtn.addEventListener("click", () => {
    if (state.coordAuditMode) setAuditMode(false);
    if (state.addPlannedMode) setAddMode(false);
    setDrawLineMode(!state.drawLineMode);
  });

  document.getElementById("undoVertexBtn").addEventListener("click", () => {
    state.draftLineCoords.pop();
    renderDraftLine();
  });

  document.getElementById("cancelLineBtn").addEventListener("click", () => setDrawLineMode(false));

  document.getElementById("finishLineBtn").addEventListener("click", () => {
    if (state.draftLineCoords.length < 2) {
      alert("Cần click ít nhất 2 điểm trên bản đồ để tạo tuyến đường dây.");
      return;
    }
    document.getElementById("lineLengthPreview").textContent = `${calcLineLengthKm(state.draftLineCoords)} km (${state.draftLineCoords.length} điểm)`;
    lineModal.classList.remove("hidden");
    document.getElementById("lineName").focus();
  });

  document.getElementById("cancelLineModalBtn").addEventListener("click", () => {
    lineModal.classList.add("hidden");
  });

  document.getElementById("plannedLineForm").addEventListener("submit", (e) => {
    e.preventDefault();
    if (state.draftLineCoords.length < 2) return;
    const coords = state.draftLineCoords.map(([lo, la]) => [Number(lo.toFixed(6)), Number(la.toFixed(6))]);
    const name = document.getElementById("lineName").value.trim();
    const lineStatus = document.getElementById("lineStatus")?.value === "existing" ? "existing" : "planned";
    const kv = Number(document.getElementById("lineVoltage").value);
    const circuits = document.getElementById("lineCircuits").value;
    const rawLineStage = document.getElementById("lineStage").value;
    const stage = lineStatus === "existing" ? "Hiện trạng (bổ sung)" : rawLineStage;
    const mid = coords[Math.floor(coords.length / 2)];
    const provHits = map.queryRenderedFeatures(map.project(mid), { layers: ["provinces-fill"] });
    const provName = provHits[0]?.properties?.name || (state.summary?.provinces || []).find((p) => p.slug === state.selectedProvince)?.name || "Chưa xác định";
    const provSlug = provHits[0]?.properties?.slug || (state.selectedProvince !== "all" ? state.selectedProvince : "chua_xac_dinh");

    const feat = {
      type: "Feature",
      geometry: { type: "LineString", coordinates: coords },
      properties: {
        id: `${lineStatus}_line_${Date.now()}`,
        name,
        voltage_kv: kv,
        circuits,
        length_km: calcLineLengthKm(coords),
        province: provName,
        province_slug: provSlug,
        status: lineStatus,
        user_added: true,
        stage,
      },
    };
    pushUndoSnapshot(`thêm ĐZ "${feat.properties.name}"`);
    state.userPlannedLines.push(feat);
    savePlannedLinesToStorage();
    syncPlannedLinesSource();
    recordEditLog({
      action: "add",
      kind: `ĐZ ${kv}kV`,
      id: feat.properties.id,
      name: feat.properties.name,
      detail: `Thêm ĐZ ${kv}kV ${feat.properties.name} (${feat.properties.length_km} km)`,
      province: provName,
      coords: mid,
    });
    lineModal.classList.add("hidden");
    document.getElementById("plannedLineForm").reset();
    setDrawLineMode(false);
    updateStatsAndList();
    showFeaturePopup(feat, { lng: mid[0], lat: mid[1] });
  });

  // Connect 2 Substations / Plants Modal
  const connModal = document.getElementById("connectModal");
  const connList = document.getElementById("connNodesList");
  let connNodeMap = new Map();

  const populateConnectNodes = () => {
    connList.innerHTML = "";
    connNodeMap = new Map();
    const slug = state.selectedProvince;
    const allNodes = [...getAllSubstations(), ...(state.plantsGeo?.features || [])];
    // Sort selected province nodes first for fast selection
    allNodes.sort((a, b) => {
      const aIn = slug !== "all" && a.properties.province_slug === slug ? 0 : 1;
      const bIn = slug !== "all" && b.properties.province_slug === slug ? 0 : 1;
      if (aIn !== bIn) return aIn - bIn;
      return (Number(b.properties.voltage_kv) || 0) - (Number(a.properties.voltage_kv) || 0);
    });
    allNodes.forEach((f) => {
      const p = f.properties;
      const label = `${p.name} (${p.voltage_kv || 110}kV - ${p.province || ""})`;
      if (connNodeMap.has(label)) return;
      connNodeMap.set(label, f);
      const opt = document.createElement("option");
      opt.value = label;
      connList.appendChild(opt);
    });
  };

  document.getElementById("connectTwoSubsBtn")?.addEventListener("click", () => {
    populateConnectNodes();
    connModal.classList.remove("hidden");
    document.getElementById("connFrom").focus();
  });

  document.getElementById("cancelConnectBtn")?.addEventListener("click", () => {
    connModal.classList.add("hidden");
  });

  document.getElementById("connectForm")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const fromVal = document.getElementById("connFrom").value.trim();
    const toVal = document.getElementById("connTo").value.trim();
    const findNode = (val) =>
      connNodeMap.get(val) ||
      [...connNodeMap.entries()].find(([k]) => normalizeVN(k).includes(normalizeVN(val)))?.[1];
    const fA = findNode(fromVal);
    const fB = findNode(toVal);
    if (!fA || !fB || fA === fB) {
      alert("Vui lòng chọn 2 trạm / nguồn khác nhau có trong danh sách.");
      return;
    }
    const connStatus = document.getElementById("connStatus")?.value === "existing" ? "existing" : "planned";
    const kv = Number(document.getElementById("connVoltage").value) || 220;
    const circuits = document.getElementById("connCircuits").value;
    const customName = document.getElementById("connName").value.trim();
    const coords = [fA.geometry.coordinates, fB.geometry.coordinates];
    const feat = {
      type: "Feature",
      geometry: { type: "LineString", coordinates: coords },
      properties: {
        id: `${connStatus}_line_${Date.now()}`,
        name: customName || `ĐZ ${kv}kV ${fA.properties.name} - ${fB.properties.name}`,
        voltage_kv: kv,
        circuits,
        length_km: calcLineLengthKm(coords),
        province: fA.properties.province || "Chưa xác định",
        province_slug: fA.properties.province_slug || (state.selectedProvince !== "all" ? state.selectedProvince : "chua_xac_dinh"),
        status: connStatus,
        user_added: true,
        stage: connStatus === "existing" ? "Hiện trạng (bổ sung)" : "Quy hoạch 2026-2030",
      },
    };
    pushUndoSnapshot(`nối ĐZ "${feat.properties.name}"`);
    state.userPlannedLines.push(feat);
    savePlannedLinesToStorage();
    syncPlannedLinesSource();
    const midConn = [(coords[0][0] + coords[1][0]) / 2, (coords[0][1] + coords[1][1]) / 2];
    recordEditLog({
      action: "add",
      kind: `ĐZ ${kv}kV`,
      id: feat.properties.id,
      name: feat.properties.name,
      detail: `Nối ĐZ ${kv}kV ${feat.properties.name} (${feat.properties.length_km} km)`,
      province: feat.properties.province,
      coords: midConn,
    });
    connModal.classList.add("hidden");
    document.getElementById("connectForm").reset();
    updateStatsAndList();
    const mid = [(coords[0][0] + coords[1][0]) / 2, (coords[0][1] + coords[1][1]) / 2];
    map.fitBounds(
      [[Math.min(coords[0][0], coords[1][0]), Math.min(coords[0][1], coords[1][1])],
       [Math.max(coords[0][0], coords[1][0]), Math.max(coords[0][1], coords[1][1])]],
      { padding: 90, maxZoom: 12, duration: 700 }
    );
    showFeaturePopup(feat, { lng: mid[0], lat: mid[1] });
  });

  // Drag-and-drop edit mode for Substations, Power Plants, and Line Vertices
  const dragEditBtn = document.getElementById("dragEditBtn");
  const renderEditVertices = () => {
    const src = map.getSource("edit-vertices");
    if (!src) return;
    const sel = state.selectedEditLine;
    if (!sel || !state.dragEditMode) {
      src.setData({ type: "FeatureCollection", features: [] });
      return;
    }
    const coords = sel.feature.geometry.coordinates;
    const pts = [];
    coords.forEach((c, idx) => {
      pts.push({ type: "Feature", geometry: { type: "Point", coordinates: c }, properties: { vIdx: idx, isMid: false } });
      if (idx < coords.length - 1) {
        const nxt = coords[idx + 1];
        pts.push({
          type: "Feature",
          geometry: { type: "Point", coordinates: [(c[0] + nxt[0]) / 2, (c[1] + nxt[1]) / 2] },
          properties: { vIdx: idx + 1, isMid: true },
        });
      }
    });
    src.setData({ type: "FeatureCollection", features: pts });
  };

  const setDragEditMode = (active) => {
    state.dragEditMode = active;
    if (!active) state.selectedEditLine = null;
    renderEditVertices();
    dragEditBtn?.classList.toggle("active-mode", active);
    if (dragEditBtn) {
      dragEditBtn.textContent = active ? "✋ Đang kéo thả... (Tắt)" : "✋ Kéo thả TBA / Nguồn / Đỉnh ĐZ";
    }
    hint.textContent = active
      ? "Nhấn giữ & kéo trực tiếp TBA/Nguồn; hoặc click vào Đường dây rồi kéo các chấm đỉnh (Esc để thoát)."
      : "Click vào vị trí bất kỳ trên bản đồ để đặt TBA quy hoạch mới. Nhấn Esc để hủy.";
    hint.classList.toggle("hidden", !active && !state.addPlannedMode && !state.drawLineMode);
    map.getCanvas().style.cursor = active ? "grab" : "";
  };

  dragEditBtn?.addEventListener("click", () => {
    if (state.coordAuditMode) setAuditMode(false);
    if (state.addPlannedMode) setAddMode(false);
    if (state.drawLineMode) setDrawLineMode(false);
    setDragEditMode(!state.dragEditMode);
  });

  window.__startLineVertexEdit = (feat, sourceName) => {
    if (state.coordAuditMode) setAuditMode(false);
    if (state.addPlannedMode) setAddMode(false);
    if (state.drawLineMode) setDrawLineMode(false);
    if (!state.dragEditMode) setDragEditMode(true);
    state.selectedEditLine = { sourceName, feature: feat };
    renderEditVertices();
    showCadFeedback("Đang sửa ĐZ: Kéo chấm cam di đỉnh · Kéo chấm xanh thêm góc · Chuột phải chấm cam xóa đỉnh · Esc xong", true);
  };

  // Live drag handlers (mousedown -> mousemove -> mouseup) when dragEditMode is ON
  let dragTarget = null; // { kind: 'sub'|'plant'|'planned'|'vertex', feature, vIdx }
  const findFeatById = (arr, id) => (arr || []).find((f) => f.properties?.id === id);

  const hitBox = (pt, r = 9) => [[pt.x - r, pt.y - r], [pt.x + r, pt.y + r]];

  map.on("mousedown", (e) => {
    if (!state.dragEditMode || e.originalEvent?.button !== 0) return;
    // 1. Check line vertex / midpoint handle first (generous 24x24px hit box)
    const vHit = map.queryRenderedFeatures(hitBox(e.point, 12), { layers: ["edit-vertices-circle"] })[0];
    if (vHit && state.selectedEditLine) {
      cacheBaseFeature(state.selectedEditLine.feature);
      pushUndoSnapshot(`kéo chỉnh ĐZ "${state.selectedEditLine.feature.properties?.name || ""}"`);
      let vIdx = Number(vHit.properties.vIdx);
      if (vHit.properties.isMid === true) {
        // Insert a new bend vertex right at the midpoint!
        const pt = [Number(e.lngLat.lng.toFixed(6)), Number(e.lngLat.lat.toFixed(6))];
        state.selectedEditLine.feature.geometry.coordinates.splice(vIdx, 0, pt);
      }
      dragTarget = { kind: "vertex", feature: state.selectedEditLine.feature, sourceName: state.selectedEditLine.sourceName, vIdx };
      e.preventDefault();
      map.dragPan.disable();
      map.getCanvas().style.cursor = "grabbing";
      return;
    }
    // 2. Check planned point, substation, or plant
    const ptHit = map.queryRenderedFeatures(hitBox(e.point, 8), { layers: ["planned-circle", "sub-500", "sub-220", "sub-110", "plants-symbol"] })[0];
    if (ptHit) {
      const id = ptHit.properties?.id;
      let kind = "sub", feat = null;
      if (ptHit.layer.id === "planned-circle") { kind = "planned"; feat = findFeatById(state.plannedFeatures, id); }
      else if (ptHit.layer.id === "plants-symbol") { kind = "plant"; feat = findFeatById(state.plantsGeo?.features, id); }
      else { kind = "sub"; feat = findFeatById(state.substationsGeo?.features, id); }
      if (feat) {
        if (kind !== "planned") cacheBaseFeature(feat);
        pushUndoSnapshot(`kéo vị trí "${feat.properties?.name || ""}"`);
        dragTarget = { kind, feature: feat };
        e.preventDefault();
        map.dragPan.disable();
        map.getCanvas().style.cursor = "grabbing";
      }
    }
  });

  let dragRafId = null;
  let pendingDragPt = null;

  const flushDragFrame = () => {
    dragRafId = null;
    if (!dragTarget || !pendingDragPt) return;
    const pt = pendingDragPt;
    if (dragTarget.kind === "vertex") {
      dragTarget.feature.geometry.coordinates[dragTarget.vIdx] = pt;
      if (dragTarget.sourceName === "planned-lines") {
        // Only update lightweight planned-lines source (NEVER re-upload all 9,500+ existing OSM lines!)
        const dashed = getAllPlannedLines().filter((f) => f.properties?.status !== "existing");
        map.getSource("planned-lines")?.setData({ type: "FeatureCollection", features: dashed });
      } else {
        // Preview single dragged existing line on lightweight 1-feature draft-line layer at 60 FPS
        map.getSource("draft-line")?.setData({
          type: "FeatureCollection",
          features: [{ type: "Feature", geometry: dragTarget.feature.geometry, properties: {} }],
        });
      }
      renderEditVertices();
    } else {
      dragTarget.feature.geometry.coordinates = pt;
      if (dragTarget.kind === "planned") map.getSource("planned")?.setData({ type: "FeatureCollection", features: state.plannedFeatures });
      else if (dragTarget.kind === "plant") map.getSource("plants")?.setData(state.plantsGeo);
      else map.getSource("substations")?.setData(state.substationsGeo);
    }
  };

  // === CAD OSNAP (Auto-snap to TBA, Power Plant, or Line Endpoints within 16px; toggle with F3) ===
  const clearSnapVisual = () => {
    state.activeSnap = null;
    map.getSource("snap-ring")?.setData({ type: "FeatureCollection", features: [] });
  };

  const findSnapPoint = (screenPt, excludeLineId = null) => {
    if (!state.osnapEnabled) return null;
    // 1. Priority: Substations & Power Plants (within 16px)
    const ptHits = map.queryRenderedFeatures(hitBox(screenPt, 16), {
      layers: ["planned-circle", "sub-500", "sub-220", "sub-110", "plants-symbol"],
    });
    let best = null, bestPx = 17;
    ptHits.forEach((h) => {
      const c = h.geometry?.coordinates;
      if (!c || typeof c[0] !== "number") return;
      const p = map.project(c);
      const d = Math.hypot(p.x - screenPt.x, p.y - screenPt.y);
      if (d < bestPx) {
        bestPx = d;
        best = { lngLat: [Number(c[0].toFixed(6)), Number(c[1].toFixed(6))], label: h.properties?.name || "Trạm/Nguồn", kind: "node" };
      }
    });
    if (best) return best;

    // 2. Fallback: Line endpoints (within 14px)
    const lnHits = map.queryRenderedFeatures(hitBox(screenPt, 14), {
      layers: ["planned-lines-500", "planned-lines-220", "planned-lines-110", "lines-500", "lines-220", "lines-110"],
    });
    let bestLnPx = 15;
    lnHits.forEach((h) => {
      if (excludeLineId && h.properties?.id === excludeLineId) return;
      const coords = h.geometry?.type === "LineString" ? h.geometry.coordinates : null;
      if (!coords || coords.length < 2) return;
      [coords[0], coords[coords.length - 1]].forEach((c) => {
        const p = map.project(c);
        const d = Math.hypot(p.x - screenPt.x, p.y - screenPt.y);
        if (d < bestLnPx) {
          bestLnPx = d;
          best = { lngLat: [Number(c[0].toFixed(6)), Number(c[1].toFixed(6))], label: `Đầu ĐZ ${h.properties?.name || ""}`.trim(), kind: "endpoint" };
        }
      });
    });
    return best;
  };

  map.on("mousemove", (e) => {
    const needSnap = state.drawLineMode || (dragTarget && dragTarget.kind === "vertex");
    if (needSnap) {
      const exclId = dragTarget?.feature?.properties?.id || null;
      const snap = findSnapPoint(e.point, exclId);
      state.activeSnap = snap;
      map.getSource("snap-ring")?.setData({
        type: "FeatureCollection",
        features: snap ? [{ type: "Feature", geometry: { type: "Point", coordinates: snap.lngLat }, properties: {} }] : [],
      });
      if (snap && !cadBuffer) showCadFeedback(`🧲 OSNAP: ${snap.label} (F3 tắt/bật)`, true);
    } else if (state.activeSnap) {
      clearSnapVisual();
    }
    if (!dragTarget) return;
    pendingDragPt = (dragTarget.kind === "vertex" && state.activeSnap)
      ? state.activeSnap.lngLat
      : [Number(e.lngLat.lng.toFixed(6)), Number(e.lngLat.lat.toFixed(6))];
    if (!dragRafId) dragRafId = requestAnimationFrame(flushDragFrame);
  });

  map.on("mouseup", () => {
    if (!dragTarget) return;
    if (dragRafId) { cancelAnimationFrame(dragRafId); dragRafId = null; }
    if (pendingDragPt) flushDragFrame();
    pendingDragPt = null;
    const movedFeat = dragTarget.feature;
    const mvProps = movedFeat?.properties || {};
    const mvCoords = movedFeat?.geometry?.type === "LineString"
      ? lineMidpoint(movedFeat.geometry.coordinates)
      : movedFeat?.geometry?.coordinates;
    if (dragTarget.kind === "planned") {
      savePlannedToStorage();
    } else if (dragTarget.kind === "vertex") {
      movedFeat.properties.length_km = calcLineLengthKm(movedFeat.geometry.coordinates);
      // Clear 1-feature drag preview and commit final geometry once
      map.getSource("draft-line")?.setData({ type: "FeatureCollection", features: [] });
      syncPlannedLinesSource();
      if (state.userPlannedLines.includes(movedFeat)) {
        savePlannedLinesToStorage();
      } else if (mvProps.id) {
        saveMovedOverride(mvProps.id, movedFeat.geometry.coordinates);
      }
    } else if (mvProps.id) {
      saveMovedOverride(mvProps.id, movedFeat.geometry.coordinates);
    }
    recordEditLog({
      action: "move",
      kind: movedFeat?.geometry?.type === "LineString" ? "ĐZ" : (mvProps.feature_kind === "plant" ? "Nguồn" : "TBA"),
      id: mvProps.id || "",
      name: mvProps.name || "",
      detail: `Di chuyển vị trí ${mvProps.name || "đối tượng"}`,
      province: mvProps.province || "",
      coords: mvCoords,
    });
    dragTarget = null;
    map.dragPan.enable();
    map.getCanvas().style.cursor = state.dragEditMode ? "grab" : "";
    updateStatsAndList();
  });

  document.addEventListener("keydown", (e) => {
    const tag = (document.activeElement?.tagName || "").toLowerCase();
    const isTyping = tag === "input" || tag === "textarea" || tag === "select";
    if ((e.ctrlKey || e.metaKey) && !isTyping) {
      const k = e.key.toLowerCase();
      if (k === "z" && !e.shiftKey) {
        e.preventDefault();
        performUndo();
        return;
      }
      if (k === "c" && !window.getSelection()?.toString() && state.selectedFeature) {
        e.preventDefault();
        copySelectedFeature();
        return;
      }
      if (k === "v" && state.clipboardFeature) {
        e.preventDefault();
        pasteClipboardFeature();
        return;
      }
    }
    if (!isTyping && e.key === "Delete" && state.selectedFeature) {
      e.preventDefault();
      deleteSelectedFeature();
      return;
    }
    if (e.key === "F3") {
      e.preventDefault();
      state.osnapEnabled = !state.osnapEnabled;
      if (!state.osnapEnabled) clearSnapVisual();
      showCadFeedback(`🧲 OSNAP (Bắt điểm): ${state.osnapEnabled ? "BẬT" : "TẮT"} (F3)`);
      return;
    }
    if (e.key === "Escape") {
      clearSnapVisual();
      cropChoiceModal?.classList.add("hidden");
      cadBuffer = "";
      showCadFeedback("Hủy lệnh", false);
      if (cropMode) setCropMode(false);
      state.movePlannedId = null;
      setDragEditMode(false);
      setAddMode(false);
      setDrawLineMode(false);
      setAuditMode(false);
      if (coordSearchMarker) { coordSearchMarker.remove(); coordSearchMarker = null; }
      if (activePopup) { activePopup.remove(); activePopup = null; }
      modal.classList.add("hidden");
      lineModal.classList.add("hidden");
      connModal?.classList.add("hidden");
      document.getElementById("editLogModal")?.classList.add("hidden");
      document.getElementById("importBatchModal")?.classList.add("hidden");
      return;
    }
    // AutoCAD-style keyboard command buffer (letters + Enter/Space)
    if (!isTyping && !e.ctrlKey && !e.metaKey && !e.altKey) {
      if ((e.key === "Enter" || e.key === " ") && (cadBuffer || state.drawLineMode)) {
        e.preventDefault();
        if (cadBuffer) executeCadCommand(cadBuffer);
        else if (state.drawLineMode) {
          document.getElementById("finishLineBtn")?.click();
          showCadFeedback("✓ Hoàn tất vẽ tuyến ĐZ");
        }
        return;
      }
      if (e.key === "Backspace" && cadBuffer) {
        e.preventDefault();
        cadBuffer = cadBuffer.slice(0, -1);
        showCadFeedback(cadBuffer ? `${cadBuffer}  (Space/Enter để chạy)` : "Gõ lệnh CAD (L, M, CO, E, U, C, DI, PDF, DXF, S, Z) + Space/Enter", Boolean(cadBuffer));
        return;
      }
      if (/^[a-zA-Z]$/.test(e.key) && cadBuffer.length < 10) {
        cadBuffer += e.key.toUpperCase();
        showCadFeedback(`${cadBuffer}  (Space/Enter để chạy · Esc hủy)`, true);
      }
    }
  });

  document.getElementById("cancelPlanBtn").addEventListener("click", () => {
    modal.classList.add("hidden");
  });

  document.getElementById("plannedForm").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!state.pendingLngLat) return;
    const status = document.getElementById("planStatus")?.value === "existing" ? "existing" : "planned";
    const kind = document.getElementById("planKind").value;
    const name = document.getElementById("planName").value.trim();
    const rawStage = document.getElementById("planStage").value;
    const stage = status === "existing" ? "Hiện trạng (bổ sung)" : rawStage;
    const capacity = document.getElementById("planCapacity").value.trim();
    const provName = document.getElementById("planProvince").value.trim() || "Chưa xác định";

    const matchedProv = (state.summary?.provinces || []).find(
      (p) => normalizeVN(p.name) === normalizeVN(provName)
    );

    const isPlant = kind.startsWith("plant-");
    const plantType = isPlant ? kind.replace("plant-", "") : null;
    const kv = isPlant ? (Number(document.getElementById("planPlantKv")?.value) || 110) : Number(kind.replace("sub-", ""));

    const feat = {
      type: "Feature",
      geometry: {
        type: "Point",
        coordinates: [Number(state.pendingLngLat.lng.toFixed(6)), Number(state.pendingLngLat.lat.toFixed(6))],
      },
      properties: {
        id: `${status}_${Date.now()}`,
        feature_kind: isPlant ? "plant" : "substation",
        plant_type: plantType,
        plant_label: isPlant ? (PLANT_LABELS[plantType] || "Nguồn điện") : "",
        icon_id: isPlant ? `plant-${plantType}-${kv}-${status}` : `${kind}-${status}`,
        name,
        voltage_kv: kv,
        voltage_label: `${kv} kV`,
        capacity,
        province: matchedProv ? matchedProv.name : provName,
        province_slug: matchedProv ? matchedProv.slug : (state.selectedProvince !== "all" ? state.selectedProvince : "chua_xac_dinh"),
        status,
        user_added: true,
        stage,
      },
    };
    pushUndoSnapshot(`thêm "${feat.properties.name}"`);
    state.plannedFeatures.push(feat);
    savePlannedToStorage();
    recordEditLog({
      action: "add",
      kind: isPlant ? `Nguồn ${kv}kV` : `TBA ${kv}kV`,
      id: feat.properties.id,
      name: feat.properties.name,
      detail: `Thêm ${status === "existing" ? "Hiện trạng" : "Quy hoạch"}: ${feat.properties.name}`,
      province: feat.properties.province,
      coords: feat.geometry.coordinates,
    });
    map.getSource("planned").setData({ type: "FeatureCollection", features: state.plannedFeatures });
    modal.classList.add("hidden");
    document.getElementById("plannedForm").reset();
    setAddMode(false);
    updateStatsAndList();
    showFeaturePopup(feat, state.pendingLngLat);
  });

  // Map click handlers
  const interactiveLayers = ["planned-circle", "sub-500", "sub-220", "sub-110", "plants-symbol", "planned-lines-500", "planned-lines-220", "planned-lines-110", "lines-500", "lines-220", "lines-110"];
  map.on("click", (e) => {
    if (state.dragEditMode) {
      const lnHit = map.queryRenderedFeatures(hitBox(e.point, 12), {
        layers: ["planned-lines-500", "planned-lines-220", "planned-lines-110", "lines-500", "lines-220", "lines-110"],
      })[0];
      if (lnHit) {
        const id = lnHit.properties?.id;
        const isPl = lnHit.layer.id.startsWith("planned-lines-");
        const feat = isPl
          ? findFeatById(getAllPlannedLines(), id)
          : (findFeatById(state.linesGeo?.features, id) || findFeatById(state.userPlannedLines, id));
        if (feat) {
          state.selectedEditLine = { sourceName: isPl ? "planned-lines" : "lines", feature: feat };
          renderEditVertices();
          showCadFeedback(`Đang sửa "${feat.properties?.name || "ĐZ"}": Kéo cam di đỉnh · Kéo xanh thêm góc · Chuột phải cam xóa đỉnh · Esc xong`, true);
        }
      }
      return;
    }

    if (state.movePlannedId) {
      const target = state.plannedFeatures.find((x) => x.properties.id === state.movePlannedId);
      if (target) {
        target.geometry.coordinates = [Number(e.lngLat.lng.toFixed(6)), Number(e.lngLat.lat.toFixed(6))];
        savePlannedToStorage();
        map.getSource("planned").setData({ type: "FeatureCollection", features: state.plannedFeatures });
        showFeaturePopup(target, e.lngLat);
      }
      state.movePlannedId = null;
      map.getCanvas().style.cursor = "";
      document.getElementById("planningHint")?.classList.add("hidden");
      return;
    }

    if (state.drawLineMode) {
      // Use CAD OSNAP if snapped, else fall back to direct click coordinate
      const snap = state.activeSnap || findSnapPoint(e.point);
      const pt = snap ? snap.lngLat : [Number(e.lngLat.lng.toFixed(6)), Number(e.lngLat.lat.toFixed(6))];
      state.draftLineCoords.push([pt[0], pt[1]]);
      renderDraftLine();
      return;
    }

    if (state.addPlannedMode) {
      state.pendingLngLat = e.lngLat;
      document.getElementById("planCoords").textContent = `${e.lngLat.lat.toFixed(5)}, ${e.lngLat.lng.toFixed(5)}`;
      // Auto-detect province under cursor
      const provHits = map.queryRenderedFeatures(e.point, { layers: ["provinces-fill"] });
      document.getElementById("planProvince").value = provHits[0]?.properties?.name || "";
      modal.classList.remove("hidden");
      document.getElementById("planName").focus();
      return;
    }

    // Prioritize substations/plants on tight click, then use generous 16x16px hitbox so thin lines are effortless to click!
    const ptHits = map.queryRenderedFeatures(hitBox(e.point, 6), {
      layers: ["planned-circle", "sub-500", "sub-220", "sub-110", "plants-symbol"],
    });
    if (ptHits.length > 0) {
      showFeaturePopup(ptHits[0], e.lngLat);
      return;
    }
    const lnHits = map.queryRenderedFeatures(hitBox(e.point, 9), {
      layers: ["planned-lines-500", "planned-lines-220", "planned-lines-110", "lines-500", "lines-220", "lines-110"],
    });
    if (lnHits.length > 0) {
      showFeaturePopup(lnHits[0], e.lngLat);
    }
  });

  interactiveLayers.forEach((layerId) => {
    map.on("mouseenter", layerId, () => {
      if (!state.addPlannedMode) map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", layerId, () => {
      if (!state.addPlannedMode) map.getCanvas().style.cursor = "";
    });
  });
}

map.on("load", async () => {
  try {
    registerMapSymbols();
    await fetchData();
    addGridLayers();
    populateProvinceSelect();
    syncEditedProvincesVisuals();
    setupUIEvents();
    applyFilters();
    document.getElementById("dataUpdated").textContent =
      `Dữ liệu OSM/OpenInfraMap · Cập nhật: ${state.summary.updated_at}`;
  } catch (err) {
    console.error(err);
    document.getElementById("dataUpdated").textContent =
      "Lỗi tải dữ liệu. Hãy chạy server cục bộ tại thư mục power_grid_map.";
  }
});

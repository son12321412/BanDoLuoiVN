const KV_KEY = "global_v1";

function jsonRes(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
    },
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/api/edits") {
      if (request.method === "OPTIONS") {
        return jsonRes({ ok: true });
      }
      if (!env.MAP_EDITS) {
        return jsonRes({ ok: false, configured: false, error: "KV binding MAP_EDITS chưa được gắn" }, 503);
      }

      if (request.method === "GET") {
        const raw = await env.MAP_EDITS.get(KV_KEY);
        if (!raw) {
          return jsonRes({
            ok: true,
            configured: true,
            kind: "vn_power_map_edits",
            version: 1,
            updatedAt: null,
            editedProvinces: {},
            nameOverrides: {},
            propOverrides: {},
            movedOverrides: {},
            plannedFeatures: [],
            userPlannedLines: [],
            editLog: [],
            deletedIds: [],
          });
        }
        return new Response(raw, {
          status: 200,
          headers: {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": "no-store",
            "Access-Control-Allow-Origin": "*",
          },
        });
      }

      if (request.method === "POST") {
        const text = await request.text();
        if (text.length > 5 * 1024 * 1024) {
          return jsonRes({ ok: false, error: "Payload quá lớn (>5MB)" }, 413);
        }
        let payload;
        try {
          payload = JSON.parse(text);
        } catch {
          return jsonRes({ ok: false, error: "JSON không hợp lệ" }, 400);
        }
        const now = new Date().toISOString();
        const saved = {
          ok: true,
          configured: true,
          kind: "vn_power_map_edits",
          version: 1,
          updatedAt: now,
          editedProvinces: payload.editedProvinces || {},
          nameOverrides: payload.nameOverrides || {},
          propOverrides: payload.propOverrides || {},
          movedOverrides: payload.movedOverrides || {},
          plannedFeatures: Array.isArray(payload.plannedFeatures) ? payload.plannedFeatures : [],
          userPlannedLines: Array.isArray(payload.userPlannedLines) ? payload.userPlannedLines : [],
          editLog: Array.isArray(payload.editLog) ? payload.editLog.slice(0, 300) : [],
          deletedIds: Array.isArray(payload.deletedIds) ? payload.deletedIds : [],
        };
        await env.MAP_EDITS.put(KV_KEY, JSON.stringify(saved));
        return jsonRes({ ok: true, configured: true, updatedAt: now });
      }

      return jsonRes({ ok: false, error: "Method not allowed" }, 405);
    }

    return env.ASSETS.fetch(request);
  },
};

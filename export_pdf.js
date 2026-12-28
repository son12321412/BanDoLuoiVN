/* High-Resolution A3 Landscape PDF Crop Exporter (auto-zooms to full viewport + 300 DPI canvas, pure JS PDF 1.4) */

function buildA3PdfFromJpeg(jpegBytes, imgW, imgH) {
  // A3 Landscape in PDF points: 420mm x 297mm = 1190.55 x 841.89 pt
  const pw = 1190.55, ph = 841.89;
  const enc = new TextEncoder();
  const parts = [];
  const offsets = [0];
  let byteLen = 0;
  const pushStr = (s) => { const b = enc.encode(s); parts.push(b); byteLen += b.length; };
  const pushBin = (b) => { parts.push(b); byteLen += b.length; };
  const startObj = (n) => { offsets[n] = byteLen; pushStr(`${n} 0 obj\n`); };

  pushStr("%PDF-1.4\n%\xE2\xE3\xCF\xD3\n");
  startObj(1); pushStr("<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");
  startObj(2); pushStr("<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n");
  startObj(3); pushStr(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${pw.toFixed(2)} ${ph.toFixed(2)}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>\nendobj\n`);
  startObj(4);
  pushStr(`<< /Type /XObject /Subtype /Image /Width ${imgW} /Height ${imgH} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpegBytes.length} >>\nstream\n`);
  pushBin(jpegBytes);
  pushStr("\nendstream\nendobj\n");
  const contentStream = `q\n${pw.toFixed(2)} 0 0 ${ph.toFixed(2)} 0 0 cm\n/Im0 Do\nQ\n`;
  startObj(5);
  pushStr(`<< /Length ${contentStream.length} >>\nstream\n${contentStream}endstream\nendobj\n`);

  const xrefPos = byteLen;
  pushStr(`xref\n0 6\n0000000000 65535 f \n`);
  for (let i = 1; i <= 5; i++) {
    pushStr(`${String(offsets[i]).padStart(10, "0")} 00000 n \n`);
  }
  pushStr(`trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xrefPos}\n%%EOF`);
  return new Blob(parts, { type: "application/pdf" });
}

function exportCroppedPdf(pt1, pt2) {
  const minLon = Math.min(pt1.lngLat.lng, pt2.lngLat.lng);
  const maxLon = Math.max(pt1.lngLat.lng, pt2.lngLat.lng);
  const minLat = Math.min(pt1.lngLat.lat, pt2.lngLat.lat);
  const maxLat = Math.max(pt1.lngLat.lat, pt2.lngLat.lat);

  // Save current camera so we can temporarily zoom in to full-viewport high-res tiles & crisp vectors
  const prevCam = {
    center: map.getCenter(),
    zoom: map.getZoom(),
    bearing: map.getBearing(),
    pitch: map.getPitch(),
  };

  const hint = document.getElementById("planningHint");
  if (hint) {
    hint.textContent = "⏳ Đang tải bản đồ độ phân giải cao để xuất PDF A3 sắc nét...";
    hint.classList.remove("hidden");
  }

  let captured = false;
  const doCaptureAndRestore = () => {
    if (captured) return;
    captured = true;
    map.once("render", () => {
      try {
        const mapCanvas = map.getCanvas();
        const rect = mapCanvas.getBoundingClientRect();
        const dprX = mapCanvas.width / rect.width;
        const dprY = mapCanvas.height / rect.height;

        // Project exact cropped WGS84 bounds onto the zoomed-in full-screen canvas
        const pNW = map.project([minLon, maxLat]);
        const pSE = map.project([maxLon, minLat]);
        const sx = Math.max(0, Math.min(pNW.x, pSE.x) * dprX);
        const sy = Math.max(0, Math.min(pNW.y, pSE.y) * dprY);
        const sw = Math.max(20, Math.min(mapCanvas.width - sx, Math.abs(pSE.x - pNW.x) * dprX));
        const sh = Math.max(20, Math.min(mapCanvas.height - sy, Math.abs(pSE.y - pNW.y) * dprY));

        // 300 DPI A3 Landscape canvas (3508 x 2480 px) for razor-sharp text, borders & lines
        const outW = 3508, outH = 2480;
        const c = document.createElement("canvas");
        c.width = outW;
        c.height = outH;
        const ctx = c.getContext("2d");
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = "high";
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, outW, outH);

        const pad = 78, hdrH = 152;
        const mx = pad, my = pad + hdrH, mw = outW - pad * 2, mh = outH - pad * 2 - hdrH;
        ctx.strokeStyle = "#0f172a";
        ctx.lineWidth = 5;
        ctx.strokeRect(32, 32, outW - 64, outH - 64);
        ctx.lineWidth = 2.5;
        ctx.strokeRect(mx, my, mw, mh);

        const scale = Math.min(mw / sw, mh / sh);
        const dw = sw * scale, dh = sh * scale;
        const dx = mx + (mw - dw) / 2, dy = my + (mh - dh) / 2;
        ctx.save();
        ctx.beginPath();
        ctx.rect(mx + 2, my + 2, mw - 4, mh - 4);
        ctx.clip();
        ctx.drawImage(mapCanvas, sx, sy, sw, sh, dx, dy, dw, dh);
        ctx.restore();

        const slug = state.selectedProvince;
        const provObj = (state.summary?.provinces || []).find((p) => p.slug === slug);
        const titleText = slug !== "all" && provObj
          ? `BẢN ĐỒ LƯỚI ĐIỆN TỈNH ${provObj.name.toUpperCase()} (TRÍCH VÙNG)`
          : "BẢN ĐỒ LƯỚI ĐIỆN VIỆT NAM (TRÍCH VÙNG)";
        const spanKm = haversineKm(minLon, minLat, maxLon, minLat);
        const approxScale = Math.max(10000, Math.round((spanKm * 1000) / ((dw / outW) * 0.42) / 5000) * 5000);

        ctx.fillStyle = "#0f172a";
        ctx.font = 'bold 62px "Times New Roman", serif';
        ctx.fillText(titleText, mx, pad + 66);
        ctx.fillStyle = "#334155";
        ctx.font = '32px "Times New Roman", serif';
        ctx.fillText(
          `Tỉ lệ ước tính 1 : ${approxScale.toLocaleString("vi-VN")}  |  Khổ A3 ngang (300 DPI)  |  WGS84: ${minLat.toFixed(4)}°–${maxLat.toFixed(4)}°N, ${minLon.toFixed(4)}°–${maxLon.toFixed(4)}°E`,
          mx,
          pad + 122
        );

        const lx = mx + 32, ly = my + mh - 325, lw = 580, lh = 292;
        ctx.fillStyle = "rgba(255,255,255,0.95)";
        ctx.fillRect(lx, ly, lw, lh);
        ctx.strokeStyle = "#334155";
        ctx.lineWidth = 2.5;
        ctx.strokeRect(lx, ly, lw, lh);
        ctx.fillStyle = "#0f172a";
        ctx.font = 'bold 29px "Times New Roman", serif';
        ctx.fillText("CHÚ THÍCH", lx + 22, ly + 42);
        const lgItems = [
          ["Đường dây 500kV (HT / QH)", "#00b800"],
          ["Đường dây 220kV (HT / QH)", "#ef0000"],
          ["Đường dây 110kV (HT / QH)", "#1d4ed8"],
          ["Trạm biến áp (Đặc: HT | Nửa: QH)", "#0f172a"],
          ["Nhà máy điện (Màu theo cấp ĐA)", "#1d4ed8"],
        ];
        ctx.font = '26px "Times New Roman", serif';
        lgItems.forEach(([txt, col], idx) => {
          const yy = ly + 88 + idx * 44;
          ctx.strokeStyle = col;
          ctx.lineWidth = 6.5;
          ctx.beginPath(); ctx.moveTo(lx + 22, yy - 8); ctx.lineTo(lx + 86, yy - 8); ctx.stroke();
          if (idx < 3) {
            ctx.setLineDash([12, 8]);
            ctx.beginPath(); ctx.moveTo(lx + 96, yy - 8); ctx.lineTo(lx + 154, yy - 8); ctx.stroke();
            ctx.setLineDash([]);
          }
          ctx.fillStyle = "#0f172a";
          ctx.fillText(txt, lx + 170, yy);
        });

        const dataUrl = c.toDataURL("image/jpeg", 0.97);
        const binStr = atob(dataUrl.split(",")[1]);
        const jpegBytes = new Uint8Array(binStr.length);
        for (let i = 0; i < binStr.length; i++) jpegBytes[i] = binStr.charCodeAt(i);
        const pdfBlob = buildA3PdfFromJpeg(jpegBytes, outW, outH);
        const u = URL.createObjectURL(pdfBlob);
        const a = document.createElement("a");
        a.href = u;
        a.download = `ban_do_cat_${slug !== "all" ? slug : "vietnam"}_A3.pdf`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(u), 3000);
      } catch (err) {
        alert("Không chụp được ảnh bản đồ để xuất PDF (có thể nền hiện tại chặn CORS). Hãy thử chuyển sang nền Topo / Sáng / OSM rồi cắt lại.\nChi tiết: " + err.message);
      } finally {
        // Restore user's previous camera cleanly
        map.jumpTo(prevCam);
        if (hint) hint.classList.add("hidden");
      }
    });
    map.triggerRepaint();
  };

  // Zoom tightly into the cropped bounds so tiles & vectors render at maximum crispness
  map.once("idle", doCaptureAndRestore);
  // Safety fallback in case a slow tile stalls idle
  setTimeout(doCaptureAndRestore, 3500);
  map.fitBounds([[minLon, minLat], [maxLon, maxLat]], { padding: 12, animate: false });
}

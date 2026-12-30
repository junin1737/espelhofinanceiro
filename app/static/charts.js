/**
 * Biblioteca de gráficos SVG 100% local (zero CDN externa).
 * Suporta gráficos de linha múltipla e barras com formatação PT-BR.
 */
(function (global) {
  function fmtBRLShort(v) {
    const abs = Math.abs(v);
    const sign = v < 0 ? "-" : "";
    if (abs >= 1e6) return sign + "R$ " + (abs / 1e6).toFixed(1).replace(".", ",") + "M";
    if (abs >= 1e3) return sign + "R$ " + (abs / 1e3).toFixed(1).replace(".", ",") + "k";
    return sign + "R$ " + abs.toFixed(0);
  }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function renderLineChart(container, { labels, series, yFormatter = fmtBRLShort, height = 280 }) {
    if (!container) return;
    const width = Math.max(container.clientWidth || 620, 460);
    const pad = { top: 20, right: 24, bottom: 42, left: 78 };
    const cw = width - pad.left - pad.right;
    const ch = height - pad.top - pad.bottom;

    const allVals = series.flatMap((s) => s.values);
    let minV = Math.min(0, ...allVals);
    let maxV = Math.max(0, ...allVals);
    if (minV === maxV) { maxV = minV + 100; }
    const span = maxV - minV;
    minV -= span * 0.05;
    maxV += span * 0.08;

    const xOf = (i) => pad.left + (labels.length > 1 ? (i / (labels.length - 1)) * cw : cw / 2);
    const yOf = (v) => pad.top + ch - ((v - minV) / (maxV - minV)) * ch;

    let svg = `<svg viewBox="0 0 ${width} ${height}" width="100%" height="${height}" style="display:block">`;

    // Grid horizontal
    const ticks = 5;
    for (let i = 0; i <= ticks; i++) {
      const v = minV + ((maxV - minV) * i) / ticks;
      const y = yOf(v);
      svg += `<line x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}" stroke="#e2e8f0" stroke-width="1"/>`;
      svg += `<text x="${pad.left - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="#64748b">${esc(yFormatter(v))}</text>`;
    }

    // Zero line
    if (minV < 0 && maxV > 0) {
      const y0 = yOf(0);
      svg += `<line x1="${pad.left}" y1="${y0}" x2="${width - pad.right}" y2="${y0}" stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="4 3"/>`;
    }

    // X labels
    const step = Math.max(1, Math.ceil(labels.length / 8));
    labels.forEach((lbl, i) => {
      if (i % step === 0 || i === labels.length - 1) {
        svg += `<text x="${xOf(i)}" y="${height - 12}" text-anchor="middle" font-size="11" fill="#64748b">${esc(lbl)}</text>`;
      }
    });

    // Series
    series.forEach((s) => {
      const pts = s.values.map((v, i) => `${xOf(i).toFixed(1)},${yOf(v).toFixed(1)}`).join(" ");
      const dash = s.dashed ? ' stroke-dasharray="6 4"' : "";
      svg += `<polyline fill="none" stroke="${s.color}" stroke-width="2.5"${dash} points="${pts}"/>`;
      s.values.forEach((v, i) => {
        svg += `<circle cx="${xOf(i).toFixed(1)}" cy="${yOf(v).toFixed(1)}" r="3.5" fill="${s.color}"><title>${esc(s.name)} (${esc(labels[i])}): ${esc(yFormatter(v))}</title></circle>`;
      });
    });

    svg += `</svg>`;
    const legend = `<div class="chart-legend">${series.map((s) => `<span><i class="legend-dot" style="background:${s.color}"></i>${esc(s.name)}</span>`).join("")}</div>`;
    container.innerHTML = svg + legend;
  }

  function renderBarChart(container, { labels, values, color = "#1d4ed8", yFormatter = fmtBRLShort, valueFormatter = null, height = 260 }) {
    if (!container) return;
    const width = Math.max(container.clientWidth || 560, 420);
    const pad = { top: 24, right: 20, bottom: 42, left: 72 };
    const cw = width - pad.left - pad.right;
    const ch = height - pad.top - pad.bottom;

    const maxV = Math.max(1, ...values.map((v) => Math.max(0, v))) * 1.12;
    const yOf = (v) => pad.top + ch - (Math.max(0, v) / maxV) * ch;
    const slotW = cw / Math.max(labels.length, 1);
    const barW = Math.min(48, slotW * 0.62);

    let svg = `<svg viewBox="0 0 ${width} ${height}" width="100%" height="${height}" style="display:block">`;
    for (let i = 0; i <= 4; i++) {
      const v = (maxV * i) / 4;
      const y = yOf(v);
      svg += `<line x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}" stroke="#e2e8f0" stroke-width="1"/>`;
      svg += `<text x="${pad.left - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="#64748b">${esc(yFormatter(v))}</text>`;
    }

    labels.forEach((lbl, i) => {
      const v = values[i] || 0;
      const x = pad.left + i * slotW + (slotW - barW) / 2;
      const y = yOf(v);
      const bh = Math.max(0, pad.top + ch - y);
      const txtVal = valueFormatter ? valueFormatter(v) : yFormatter(v);
      svg += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${bh.toFixed(1)}" rx="4" fill="${color}"><title>${esc(lbl)}: ${esc(txtVal)}</title></rect>`;
      svg += `<text x="${(x + barW / 2).toFixed(1)}" y="${(y - 5).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="600" fill="#0f172a">${esc(txtVal)}</text>`;
      svg += `<text x="${(x + barW / 2).toFixed(1)}" y="${height - 12}" text-anchor="middle" font-size="11" fill="#64748b">${esc(lbl)}</text>`;
    });

    svg += `</svg>`;
    container.innerHTML = svg;
  }

  global.LocalCharts = { renderLineChart, renderBarChart, fmtBRLShort };
})(window);

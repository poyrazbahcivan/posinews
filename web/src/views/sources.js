import { esc, cap, pct, safeExternalUrl } from "../ui.js";

function sourceMapSvg(sources) {
  const pts = sources.filter((s) => s.measured_lean != null && s.loaded_rate != null && s.measured_n > 0);
  if (!pts.length) return `<p class="muted">No measured outlets available yet.</p>`;

  const W = 820, H = 400, padL = 96, padR = 64, padT = 32, padB = 56;
  const maxAbs = Math.max(0.035, ...pts.map((p) => Math.abs(p.measured_lean))) * 1.25;
  const minLoad = Math.max(0.10, Math.min(...pts.map((p) => p.loaded_rate)) - 0.06);
  const maxLoad = Math.min(0.90, Math.max(...pts.map((p) => p.loaded_rate)) + 0.06);
  const sx = (v) => padL + ((v + maxAbs) / (2 * maxAbs)) * (W - padL - padR);
  const sy = (v) => H - padB - ((v - minLoad) / Math.max(maxLoad - minLoad, 0.1)) * (H - padT - padB);

  // Place non-overlapping labels using greedy vertical/horizontal clearance
  const placed = [];
  const labelFor = (p, x, y) => {
    const short = p.name.replace(/^The /, "").replace("Washington ", "Wash. ").replace("National ", "Nat. ");
    const estW = short.length * 6.1;
    const offsets = [
      [8, 4, "start"],
      [-8, 4, "end"],
      [0, -10, "middle"],
      [0, 16, "middle"],
    ];
    for (const [dx, dy, anchor] of offsets) {
      const lx = anchor === "start" ? x + dx : anchor === "end" ? x + dx - estW : x - estW / 2;
      const ly = y + dy;
      if (lx < padL + 2 || lx + estW > W - padR - 2 || ly < padT + 10 || ly > H - padB - 4) continue;
      const hit = placed.some((r) => !(lx + estW + 4 < r.x || lx > r.x + r.w + 4 || ly < r.y - 12 || ly - 12 > r.y));
      if (!hit) {
        placed.push({ x: lx, y: ly, w: estW });
        return `<text x="${(x + dx).toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="${anchor}" class="svg-lbl">${esc(short)}</text>`;
      }
    }
    return "";
  };

  // Label extreme outlets first so the most informative names always win space
  const ordered = [...pts].sort((a, b) => (Math.abs(b.measured_lean) + b.loaded_rate * 0.08) - (Math.abs(a.measured_lean) + a.loaded_rate * 0.08));
  const labels = {};
  for (const p of ordered) {
    labels[p.id] = labelFor(p, sx(p.measured_lean), sy(p.loaded_rate));
  }

  const circles = pts.map((p) => {
    const x = sx(p.measured_lean);
    const y = sy(p.loaded_rate);
    const color = p.side === "left" ? "var(--cov-l)" : p.side === "right" ? "var(--cov-r)" : "var(--accent)";
    const title = `${p.name}: measured lean ${p.measured_lean >= 0 ? "+" : ""}${p.measured_lean.toFixed(3)}, loaded ${pct(p.loaded_rate)}, n=${p.measured_n}`;
    return `
      <g>
        <circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="6" fill="${color}" stroke="var(--card)" stroke-width="1.5">
          <title>${esc(title)}</title>
        </circle>
        ${labels[p.id]}
      </g>
    `;
  }).join("");

  const midX = sx(0).toFixed(1);
  return `
    <svg class="source-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Two-axis map of outlet measured lean versus loaded language rate">
      <rect x="${padL}" y="${padT}" width="${W - padL - padR}" height="${H - padT - padB}" fill="var(--surface)" stroke="var(--line)" stroke-width="1"/>
      <line x1="${midX}" y1="${padT}" x2="${midX}" y2="${H - padB}" stroke="var(--line)" stroke-dasharray="4 4"/>
      <text x="${padL}" y="${H - 22}" class="svg-axis">Left-leaning (${(-maxAbs).toFixed(2)})</text>
      <text x="${midX}" y="${H - 22}" text-anchor="middle" class="svg-axis">Sample median (0.00)</text>
      <text x="${W - padR}" y="${H - 22}" text-anchor="end" class="svg-axis">Right-leaning (+${maxAbs.toFixed(2)})</text>
      <text x="${padL - 10}" y="${padT + 10}" text-anchor="end" class="svg-axis">More loaded</text>
      <text x="${padL - 10}" y="${padT + 26}" text-anchor="end" class="svg-axis">(${pct(maxLoad)})</text>
      <text x="${padL - 10}" y="${H - padB - 14}" text-anchor="end" class="svg-axis">Calmer</text>
      <text x="${padL - 10}" y="${H - padB}" text-anchor="end" class="svg-axis">(${pct(minLoad)})</text>
      ${circles}
    </svg>
  `;
}

function shortNote(note) {
  if (!note) return "";
  if (note.length <= 74) return note;
  const cut = note.slice(0, 74);
  const sp = cut.lastIndexOf(" ");
  return (sp > 40 ? cut.slice(0, sp) : cut).replace(/[.,;:]+$/, "") + "...";
}

export async function renderSources(sources) {
  const rowsHtml = sources.map((s) => `
    <tr>
      <td><strong>${esc(s.name)}</strong><div class="cell-sub">${esc(s.domain)} / ${esc(s.country)}</div></td>
      <td class="nowrap">${cap(s.kind)}</td>
      <td>${s.owner ? `<a href="${safeExternalUrl(s.owner_url)}" target="_blank" rel="noopener noreferrer">${esc(s.owner)}</a>` : `<span class="muted">Unlisted</span>`}</td>
      <td class="mono nowrap">${s.measured_lean != null ? `${s.measured_lean >= 0 ? "+" : ""}${s.measured_lean.toFixed(3)}` : "N/A"}<div class="cell-sub">${s.side ? cap(s.side) : ""} (n=${s.measured_n ?? s.lean_n ?? 0})</div></td>
      <td>${s.ref_lean ? cap(s.ref_lean) : `<span class="muted">N/A</span>`}${s.ref_lean_note ? `<div class="cell-sub">${esc(shortNote(s.ref_lean_note))}</div>` : ""}</td>
      <td class="mono nowrap">${pct(s.uplift_rate)}</td>
      <td class="mono nowrap">${pct(s.loaded_rate)}</td>
    </tr>
  `).join("");

  return `
    <section class="page-head">
      <h1>Sources, ownership &amp; framing map</h1>
      <p class="page-sub">Every outlet in our ${sources.length}-feed sample, plotting model-measured lean against loaded-language rate. Published reference placements are shown strictly for comparison and are never fed into our model.</p>
    </section>

    <section class="panel">
      <h2>Two-axis map: measured lean vs loaded wording</h2>
      ${sourceMapSvg(sources)}
      <p class="panel-note">General news desks are centered relative to the sample median. Specialist science and constructive desks appear in the table below without a political comparison axis.</p>
    </section>

    <section class="panel">
      <h2>All ${sources.length} outlets</h2>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Outlet</th>
              <th>Desk</th>
              <th>Owner</th>
              <th>Measured lean</th>
              <th>Reference chart</th>
              <th>Uplifting</th>
              <th>Loaded</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </section>
  `;
}

import { esc, cap, pct, safeExternalUrl } from "../ui.js";

function leanForest(sources, validation) {
  const pts = sources
    .filter((s) => s.kind === "general" && s.measured_lean != null && s.lean_interval)
    .sort((a, b) => a.measured_lean - b.measured_lean);
  if (!pts.length) return `<p class="muted">Not enough articles yet to measure outlet lean.</p>`;
  const lo = Math.min(...pts.map((p) => p.lean_interval[0]));
  const hi = Math.max(...pts.map((p) => p.lean_interval[1]));
  const pad = (hi - lo) * 0.06 || 0.1;
  const min = lo - pad, max = hi + pad;
  const x = (v) => (((v - min) / (max - min)) * 100).toFixed(2);
  const vals = pts.map((p) => p.measured_lean).sort((a, b) => a - b);
  const median = vals[Math.floor(vals.length / 2)];
  const rows = pts.map((p) => {
    const [l, h] = p.lean_interval;
    const side = ["left", "center", "right"].includes(p.side) ? p.side : "unrated";
    const label = side === "unrated" ? `Unrated, ${p.measured_n} articles` : `${cap(side)}, ${p.measured_n} articles`;
    return `
      <li class="forest-row" data-side="${esc(side)}">
        <span class="forest-name">${esc(p.name)}</span>
        <span class="forest-track" role="img" aria-label="${esc(p.name)}: ${esc(label)}, lean ${p.measured_lean.toFixed(2)}, 95 percent interval ${l.toFixed(2)} to ${h.toFixed(2)}">
          <span class="forest-ci" style="left:${x(l)}%;width:${(x(h) - x(l)).toFixed(2)}%"></span>
          <span class="forest-dot" style="left:${x(p.measured_lean)}%"></span>
        </span>
        <span class="forest-side">${side === "unrated" ? `Unrated <span class="cell-sub">n=${p.measured_n}</span>` : esc(cap(side))}</span>
      </li>`;
  }).join("");
  return `
    <div class="forest-axis" aria-hidden="true">
      <span>More left-coded wording</span><span>More right-coded wording</span>
    </div>
    <ol class="forest" style="--median:${x(median)}%">${rows}</ol>
    <p class="panel-note">Each bar is a 95% bootstrap interval over the outlet's last 30 days of articles. An outlet gets a side only with at least ${validation.min_n} articles and an interval that clears the panel median; otherwise it shows as Center or Unrated.${validation.spearman != null ? ` Live check against published consensus placements (AllSides, Ad Fontes, MBFC; never used for training), recomputed on every update: Spearman ${validation.spearman.toFixed(2)} across ${validation.n} outlets${validation.sides_called ? `, and ${validation.sides_match} of ${validation.sides_called} called sides agree in direction` : ""}.` : ""}</p>`;
}

function sourceMapSvg(sources) {
  const pts = sources.filter((s) => s.kind === "general" && s.measured_lean != null && s.loaded_rate != null && s.measured_n > 0);
  if (!pts.length) return `<p class="muted">No measured outlets available yet.</p>`;

  const W = 820, H = 480, padL = 96, padR = 64, padT = 32, padB = 56;
  const med = [...pts].map((p) => p.measured_lean).sort((a, b) => a - b)[Math.floor(pts.length / 2)];
  pts.forEach((p) => { p._x = p.measured_lean - med; });
  const maxAbs = Math.max(0.05, ...pts.map((p) => Math.abs(p._x))) * 1.15;
  const minLoad = Math.max(0.10, Math.min(...pts.map((p) => p.loaded_rate)) - 0.06);
  const maxLoad = Math.min(0.90, Math.max(...pts.map((p) => p.loaded_rate)) + 0.06);
  const sx = (v) => padL + ((v + maxAbs) / (2 * maxAbs)) * (W - padL - padR);
  const sy = (v) => H - padB - ((v - minLoad) / Math.max(maxLoad - minLoad, 0.1)) * (H - padT - padB);

  // Greedy label placement: every dot is an obstacle, labels try eight
  // positions around their dot and are dropped (tooltip only) if none fit.
  const placed = pts.map((p) => ({ x: sx(p._x) - 6, y: sy(p.loaded_rate) + 6, w: 12, h: 12 }));
  const labelFor = (p, x, y) => {
    const short = p.name.replace(/^The /, "").replace("Washington ", "Wash. ").replace("National ", "Nat. ");
    const estW = short.length * 6.3, lh = 13;
    const offsets = [
      [10, 5, "start"], [-10, 5, "end"], [0, -12, "middle"], [0, 22, "middle"],
      [9, -9, "start"], [-9, -9, "end"], [9, 19, "start"], [-9, 19, "end"],
    ];
    for (const [dx, dy, anchor] of offsets) {
      const lx = anchor === "start" ? x + dx : anchor === "end" ? x + dx - estW : x - estW / 2;
      const ly = y + dy;
      if (lx < padL + 2 || lx + estW > W - padR - 2 || ly - lh < padT || ly > H - padB - 2) continue;
      const hit = placed.some((r) => !(lx + estW + 3 < r.x || lx > r.x + r.w + 3 || ly + 2 < r.y - r.h || ly - lh > r.y + 2));
      if (!hit) {
        placed.push({ x: lx, y: ly, w: estW, h: lh });
        return `<text x="${(x + dx).toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="${anchor}" class="svg-lbl">${esc(short)}</text>`;
      }
    }
    return "";
  };

  // Label extreme outlets first so the most informative names always win space
  const ordered = [...pts].sort((a, b) => (Math.abs(b._x) + b.loaded_rate * 0.08) - (Math.abs(a._x) + a.loaded_rate * 0.08));
  const labels = {};
  for (const p of ordered) {
    labels[p.id] = labelFor(p, sx(p._x), sy(p.loaded_rate));
  }

  const circles = pts.map((p) => {
    const x = sx(p._x);
    const y = sy(p.loaded_rate);
    const color = p.side === "left" ? "var(--cov-l)" : p.side === "right" ? "var(--cov-r)" : p.side === "center" ? "var(--accent)" : "var(--muted)";
    const title = `${p.name}: ${["left", "center", "right"].includes(p.side) ? cap(p.side) : "Unrated"}, loaded wording ${pct(p.loaded_rate)}, ${p.measured_n} articles`;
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
      <text x="${padL}" y="${H - 22}" class="svg-axis">More left-coded</text>
      <text x="${midX}" y="${H - 22}" text-anchor="middle" class="svg-axis">Panel median</text>
      <text x="${W - padR}" y="${H - 22}" text-anchor="end" class="svg-axis">More right-coded</text>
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

export async function renderSources(sources, validation = {}) {
  const rowsHtml = sources.map((s) => `
    <tr>
      <td><strong>${esc(s.name)}</strong><div class="cell-sub">${esc(s.domain)} / ${esc(s.country)}</div></td>
      <td class="nowrap">${cap(s.kind)}</td>
      <td>${s.owner ? `<a href="${safeExternalUrl(s.owner_url)}" target="_blank" rel="noopener noreferrer">${esc(s.owner)}</a>` : `<span class="muted">Unlisted</span>`}</td>
      <td class="nowrap">${s.side && s.side !== "unknown" ? cap(s.side) : "Unrated"}<div class="cell-sub">${s.measured_n ?? 0} articles</div></td>
      <td>${s.ref_lean ? cap(s.ref_lean) : `<span class="muted">N/A</span>`}${s.ref_lean_note ? `<div class="cell-sub">${esc(shortNote(s.ref_lean_note))}</div>` : ""}</td>
      <td class="mono nowrap">${pct(s.uplift_rate)}</td>
      <td class="mono nowrap">${pct(s.loaded_rate)}</td>
    </tr>
  `).join("");

  return `
    <section class="page-head">
      <h1>Sources, ownership &amp; framing map</h1>
      <p class="page-sub">Who owns each outlet, how its wording leans, and how often it uses loaded language. Lean is measured by our own model from the outlet's articles. It says nothing about accuracy.</p>
    </section>

    <section class="panel">
      <h2>Measured lean of general news desks</h2>
      ${leanForest(sources, validation)}
    </section>

    <section class="panel">
      <h2>Direction versus temperature</h2>
      ${sourceMapSvg(sources)}
      <p class="panel-note">Horizontal: measured lean relative to the panel median. Vertical: share of headlines with loaded wording. Calm reporting and outrage can lean the same way; this view keeps them apart.</p>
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
              <th>Measured side</th>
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

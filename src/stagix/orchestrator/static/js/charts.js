// Small charts drawn by hand. One series each, so there is no legend: the card's
// title says what is plotted. Marks are thin, grid lines are hairlines, and the
// same numbers are always available in the Spend table.
import { html, useState, useWidth, money } from "/static/js/lib.js";

// A ranked list of horizontal bars. Each value is printed at the end of its bar.
export function BarList({ rows, empty = "Nothing spent yet." }) {
  const visible = rows.filter((row) => Number(row.value) > 0).sort((a, b) => b.value - a.value).slice(0, 8);
  if (!visible.length) return html`<p class="empty">${empty}</p>`;
  const max = Math.max(...visible.map((row) => row.value));
  return html`
    <div class="barlist">
      ${visible.map((row) => html`
        <div class="barlist-row" tabindex="0" title=${`${row.label}: ${money(row.value, { exact: true })}`}>
          <div class="barlist-label">${row.label}${row.sub && html`<span class="muted"> · ${row.sub}</span>`}</div>
          <div class="barlist-bar"><div style=${`width:${Math.max(1, (row.value / max) * 100)}%`}></div></div>
          <div class="barlist-value">${money(row.value)}</div>
        </div>`)}
    </div>`;
}

// Spend for each day of a month, as thin columns from a single baseline.
export function DayColumns({ days, month }) {
  const [hover, setHover] = useState(null);
  const [ref, measured] = useWidth();
  const [year, monthNumber] = month.split("-").map(Number);
  const length = new Date(year, monthNumber, 0).getDate();
  const byDay = Object.fromEntries(days.map((d) => [Number(d.day.slice(8, 10)), Number(d.cost_usd)]));
  const values = Array.from({ length }, (_, i) => byDay[i + 1] || 0);
  const max = Math.max(...values);
  if (max === 0) return html`<p class="empty">Nothing spent in this month.</p>`;

  // Drawn at the card's real size, so a pixel in the drawing is a pixel on screen and bars keep their thickness.
  const width = Math.max(280, measured || 640), height = 200, left = 52, right = 8, top = 10, bottom = 26;
  const plotW = width - left - right, plotH = height - top - bottom;
  const slot = plotW / length;
  const barW = Math.min(24, Math.max(3, slot - 4));
  const niceMax = niceCeil(max);
  const y = (value) => top + plotH - (value / niceMax) * plotH;
  const ticks = [0, niceMax / 2, niceMax];
  const dayLabel = (day) => new Date(year, monthNumber - 1, day).toLocaleDateString([], { day: "numeric", month: "short" });
  const labelled = [1, Math.round(length / 2), length];

  return html`
    <div class="chart" ref=${ref} onPointerLeave=${() => setHover(null)}>
      <svg viewBox=${`0 0 ${width} ${height}`} width=${width} height=${height} role="img" aria-label="Spend for each day of the month">
        ${ticks.map((tick) => html`
          <g>
            <line x1=${left} x2=${width - right} y1=${y(tick)} y2=${y(tick)} class="grid" />
            <text x=${left - 8} y=${y(tick) + 4} class="tick" text-anchor="end">${money(tick)}</text>
          </g>`)}
        ${values.map((value, index) => {
          const x = left + index * slot + (slot - barW) / 2;
          const h = value > 0 ? Math.max(2, (value / niceMax) * plotH) : 0;
          const r = Math.min(4, barW / 2, h);
          const path = h === 0 ? "" :
            `M${x},${top + plotH} V${top + plotH - h + r} Q${x},${top + plotH - h} ${x + r},${top + plotH - h} H${x + barW - r} Q${x + barW},${top + plotH - h} ${x + barW},${top + plotH - h + r} V${top + plotH} Z`;
          return html`
            <g>
              ${h > 0 && html`<path d=${path} class=${`column ${hover === index ? "lit" : ""}`} />`}
              <rect x=${left + index * slot} y=${top} width=${slot} height=${plotH} fill="transparent" tabindex=${value > 0 ? 0 : -1}
                onPointerEnter=${() => setHover(index)} onFocus=${() => setHover(index)} onBlur=${() => setHover(null)}
                aria-label=${`${dayLabel(index + 1)}: ${money(value, { exact: true })}`} />
            </g>`;
        })}
        ${labelled.map((day) => html`
          <text x=${left + (day - 0.5) * slot} y=${height - 6} class="tick" text-anchor="middle">${dayLabel(day)}</text>`)}
      </svg>
      ${hover !== null && html`
        <div class="tooltip" style=${`left:${((left + (hover + 0.5) * slot) / width) * 100}%`}>
          <strong>${money(values[hover], { exact: true })}</strong><span>${dayLabel(hover + 1)}</span>
        </div>`}
    </div>`;
}

function niceCeil(value) {
  const power = Math.pow(10, Math.floor(Math.log10(value)));
  const scaled = value / power;
  const step = scaled <= 1 ? 1 : scaled <= 2 ? 2 : scaled <= 5 ? 5 : 10;
  return step * power;
}

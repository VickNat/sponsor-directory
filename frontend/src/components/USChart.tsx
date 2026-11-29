import type { USVolume } from "@/lib/api";
import { formatCompact, formatNumber } from "@/lib/format";

/** A clean axis step that gives about four gridlines. */
function niceStep(max: number): number {
  if (max <= 4) return 1;
  const rough = max / 4;
  const mag = 10 ** Math.floor(Math.log10(rough));
  for (const m of [1, 2, 5, 10]) if (m * mag >= rough) return m * mag;
  return 10 * mag;
}

const tipAlign = (i: number, n: number) =>
  i === 0 ? "left-0" : i === n - 1 ? "right-0" : "left-1/2 -translate-x-1/2";

/**
 * Columns of US new-hire H-1B approvals per fiscal year. Plain HTML, rendered on the server: text
 * keeps its size at any width (an SVG viewBox would shrink it on phones) and the hover/focus
 * readout is CSS only. One series, so the heading names it and there is no legend. Selective direct
 * labels: the latest year and the peak. The full numbers are in the table below the chart.
 */
export function USChart({ years }: { years: USVolume[] }) {
  if (!years.length) return null;
  const values = years.map((y) => y.approvals_new);
  const max = Math.max(...values, 0);
  const step = niceStep(max);
  const top = max > 0 ? Math.ceil(max / step) * step : step;
  const ticks: number[] = [];
  for (let t = 0; t <= top; t += step) ticks.push(t);
  const tick = top >= 10_000 ? formatCompact : formatNumber;
  const pct = (v: number) => (v / top) * 100;
  const labelled = new Set([years.length - 1, values.indexOf(max)]);

  return (
    <figure className="mt-8">
      <div className="relative h-60 sm:h-72">
        <div className="absolute bottom-0 left-12 right-0 top-6">
          {ticks.map((t) => (
            <div key={t} className="absolute inset-x-0 border-t border-border" style={{ bottom: `${pct(t)}%` }} aria-hidden="true">
              <span className="absolute right-full mr-2 -translate-y-1/2 text-[11px] tabular-nums text-muted">{tick(t)}</span>
            </div>
          ))}
          <ol className="absolute inset-0 flex">
            {years.map((y, i) => {
              const v = y.approvals_new;
              return (
                <li
                  key={y.year}
                  tabIndex={0}
                  aria-label={`FY${y.year}: ${formatNumber(v)} new-hire approvals`}
                  className="group relative h-full flex-1 rounded-lg outline-none focus-visible:bg-subtle/70"
                >
                  <div className="absolute inset-x-0 bottom-0 flex justify-center" style={{ height: `${pct(v)}%` }}>
                    <div className="h-full w-3/5 max-w-6 rounded-t-[4px] bg-chart transition-opacity group-hover:opacity-75 group-focus-visible:opacity-75" />
                  </div>
                  {labelled.has(i) && v > 0 && (
                    <span
                      className="absolute inset-x-0 text-center text-xs font-semibold tabular-nums text-fg group-hover:invisible group-focus-visible:invisible"
                      style={{ bottom: `calc(${pct(v)}% + 4px)` }}
                      aria-hidden="true"
                    >
                      {formatNumber(v)}
                    </span>
                  )}
                  <div
                    role="tooltip"
                    className={`pointer-events-none absolute z-10 w-max max-w-64 rounded-xl border border-border bg-surface px-3 py-2 text-xs opacity-0 shadow-[0_12px_28px_-10px_rgba(0,0,0,0.3)] transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100 ${tipAlign(i, years.length)}`}
                    style={{ bottom: `calc(${Math.min(pct(v), 55)}% + 10px)` }}
                  >
                    <div className="text-base font-semibold tabular-nums text-fg">{formatNumber(v)}</div>
                    <div className="text-muted">new-hire approvals, FY{y.year}</div>
                    <div className="mt-0.5 tabular-nums text-muted">
                      {formatNumber(y.approvals_total)} approvals in all · {formatNumber(y.denials_total)} denied
                    </div>
                  </div>
                </li>
              );
            })}
          </ol>
        </div>
      </div>
      <ol className="ml-12 mt-1.5 flex text-[11px] tabular-nums text-muted" aria-hidden="true">
        {years.map((y) => (
          <li key={y.year} className="flex-1 text-center">
            FY{String(y.year).slice(2)}
          </li>
        ))}
      </ol>
    </figure>
  );
}

// Minimal dependency-free SVG line chart used for both price history and
// backtest equity curves. Deliberately simple: no external chart library.
export default function LineChart({ series, height = 220, yFormat = (v) => v.toFixed(2) }) {
  const width = 900;
  const padding = { top: 10, right: 10, bottom: 20, left: 55 };
  const innerW = width - padding.left - padding.right;
  const innerH = height - padding.top - padding.bottom;

  const allValues = series.flatMap((s) => s.values).filter((v) => Number.isFinite(v));
  if (allValues.length === 0) return null;
  const min = Math.min(...allValues);
  const max = Math.max(...allValues);
  const range = max - min || 1;

  const n = Math.max(...series.map((s) => s.values.length));
  const xStep = n > 1 ? innerW / (n - 1) : 0;

  const toPoints = (values) =>
    values
      .map((v, i) => {
        if (!Number.isFinite(v)) return null;
        const x = padding.left + i * xStep;
        const y = padding.top + innerH - ((v - min) / range) * innerH;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .filter(Boolean)
      .join(" ");

  return (
    <div className="kompass-chart-wrap">
      <svg width={width} height={height} role="img">
        <line
          x1={padding.left}
          y1={padding.top}
          x2={padding.left}
          y2={padding.top + innerH}
          stroke="var(--kompass-border)"
        />
        <line
          x1={padding.left}
          y1={padding.top + innerH}
          x2={width - padding.right}
          y2={padding.top + innerH}
          stroke="var(--kompass-border)"
        />
        <text x={4} y={padding.top + 8} fontSize="10" fill="var(--kompass-text-dim)">
          {yFormat(max)}
        </text>
        <text x={4} y={padding.top + innerH} fontSize="10" fill="var(--kompass-text-dim)">
          {yFormat(min)}
        </text>
        {series.map((s) => (
          <polyline
            key={s.label}
            fill="none"
            stroke={s.color}
            strokeWidth="1.75"
            points={toPoints(s.values)}
          />
        ))}
      </svg>
      <div className="kompass-legend">
        {series.map((s) => (
          <span key={s.label}>
            <span className="kompass-legend-dot" style={{ background: s.color }} />
            {s.label}
          </span>
        ))}
      </div>
    </div>
  );
}

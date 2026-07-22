const SOURCE_LABELS = {
  regression: "beregnet via regresjon mot indeks",
  override: "manuelt satt",
  historical_dps_cagr: "beregnet fra historisk utbyttevekst",
  fallback_default: "konservativ standardverdi (ikke selskapsspesifikk)",
};

function Slider({ label, value, min, max, step, format, onChange, sourceLabel }) {
  return (
    <div className="kompass-slider-block">
      <div className="kompass-slider-label">
        <span>{label}</span>
        <span>{format(value)}</span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
      />
      {sourceLabel && <div className="kompass-slider-source">Kilde: {sourceLabel}</div>}
    </div>
  );
}

const pct = (v) => `${(v * 100).toFixed(2)}%`;

export default function AssumptionSliders({ assumptions, onChange }) {
  const { riskFreeRate, equityRiskPremium, beta, growthRate, betaSource, growthSource } = assumptions;

  return (
    <div>
      <Slider
        label="Risikofri rente (Rf)"
        value={riskFreeRate}
        min={0}
        max={0.1}
        step={0.001}
        format={pct}
        onChange={(v) => onChange("riskFreeRate", v)}
      />
      <Slider
        label="Aksjerisikopremie (ERP)"
        value={equityRiskPremium}
        min={0}
        max={0.12}
        step={0.001}
        format={pct}
        onChange={(v) => onChange("equityRiskPremium", v)}
      />
      <Slider
        label="Beta (β)"
        value={beta}
        min={-1}
        max={3}
        step={0.01}
        format={(v) => v.toFixed(2)}
        onChange={(v) => onChange("beta", v)}
        sourceLabel={SOURCE_LABELS[betaSource]}
      />
      <Slider
        label="Vekstrate (g) for DDM"
        value={growthRate}
        min={-0.05}
        max={0.08}
        step={0.001}
        format={pct}
        onChange={(v) => onChange("growthRate", v)}
        sourceLabel={SOURCE_LABELS[growthSource]}
      />
    </div>
  );
}

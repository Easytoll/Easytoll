import { useMemo, useState } from "react";
import AssumptionSliders from "./AssumptionSliders.jsx";
import StepByStepCalc from "./StepByStepCalc.jsx";
import { capmDiscountRate, epvPerShare, ddmGordonGrowth } from "../lib/valuation.js";

export default function ValuationPanel({ analysis }) {
  const { assumptions: initial, valuation } = analysis;

  const [epsMode, setEpsMode] = useState(initial.eps_mode);
  const [assumptions, setAssumptions] = useState({
    riskFreeRate: initial.risk_free_rate,
    equityRiskPremium: initial.equity_risk_premium,
    beta: initial.beta,
    betaSource: initial.beta_source,
    growthRate: initial.growth_rate,
    growthSource: initial.growth_rate_source,
  });

  function updateAssumption(key, value) {
    setAssumptions((prev) => ({
      ...prev,
      [key]: value,
      ...(key === "beta" ? { betaSource: "override" } : {}),
      ...(key === "growthRate" ? { growthSource: "override" } : {}),
    }));
  }

  const epsUsed = epsMode === "normalized" ? valuation.eps_normalized : valuation.eps_latest;

  const { r, epv, ddm } = useMemo(() => {
    const rate = capmDiscountRate(assumptions.riskFreeRate, assumptions.beta, assumptions.equityRiskPremium);
    return {
      r: rate,
      epv: epvPerShare(epsUsed, rate),
      ddm: ddmGordonGrowth(valuation.dps_latest, assumptions.growthRate, rate),
    };
  }, [assumptions, epsUsed, valuation.dps_latest]);

  return (
    <div className="kompass-grid">
      <div>
        <div className="kompass-panel">
          <div className="kompass-panel-title">Fair value</div>
          <div className="kompass-metric-grid">
            <div className="kompass-metric">
              <div className="kompass-metric-label">Sist omsatt</div>
              <div className="kompass-metric-value">
                {analysis.last_price != null ? `${analysis.last_price.toFixed(2)} ${analysis.currency}` : "N/A"}
              </div>
            </div>
            <div className="kompass-metric">
              <div className="kompass-metric-label">EPV / aksje</div>
              <div className="kompass-metric-value gold">
                {epv != null ? `${epv.toFixed(2)} ${analysis.currency}` : "N/A"}
              </div>
            </div>
            <div className="kompass-metric">
              <div className="kompass-metric-label">DDM / aksje</div>
              <div className="kompass-metric-value gold">
                {ddm != null ? `${ddm.toFixed(2)} ${analysis.currency}` : "N/A"}
              </div>
            </div>
            <div className="kompass-metric">
              <div className="kompass-metric-label">Diskonteringsrente</div>
              <div className="kompass-metric-value">{(r * 100).toFixed(2)}%</div>
            </div>
          </div>

          <div className="kompass-toggle-row">
            <div
              className={`kompass-toggle ${epsMode === "latest" ? "active" : ""}`}
              onClick={() => setEpsMode("latest")}
            >
              Siste års EPS
            </div>
            <div
              className={`kompass-toggle ${epsMode === "normalized" ? "active" : ""}`}
              onClick={() => setEpsMode("normalized")}
            >
              {initial.normalize_years_used}-års normalisert EPS
            </div>
          </div>

          {valuation.warnings.map((w) => (
            <div className="kompass-warning" key={w}>
              {w}
            </div>
          ))}
        </div>

        <div className="kompass-panel">
          <div className="kompass-panel-title">CAPM-forutsetninger</div>
          <AssumptionSliders assumptions={assumptions} onChange={updateAssumption} />
        </div>
      </div>

      <div className="kompass-panel">
        <div className="kompass-panel-title">Regnestykket, steg for steg</div>
        <StepByStepCalc
          assumptions={assumptions}
          epsUsed={epsUsed}
          epsMode={epsMode}
          dpsLatest={valuation.dps_latest}
          currency={analysis.currency}
        />
      </div>
    </div>
  );
}

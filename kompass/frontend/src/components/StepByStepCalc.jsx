import { capmDiscountRate, epvPerShare, ddmGordonGrowth } from "../lib/valuation.js";

const fmtPct = (v) => `${(v * 100).toFixed(2)}%`;
const fmtNum = (v, currency) => (v == null ? "N/A" : `${v.toFixed(2)} ${currency}`);

export default function StepByStepCalc({ assumptions, epsUsed, epsMode, dpsLatest, currency }) {
  const { riskFreeRate, equityRiskPremium, beta, growthRate } = assumptions;

  // Same three formulas as backend/app/valuation.py -- recomputed live here
  // so the numbers below track the sliders instantly.
  const r = capmDiscountRate(riskFreeRate, beta, equityRiskPremium);
  const epv = epvPerShare(epsUsed, r);
  const ddm = ddmGordonGrowth(dpsLatest, growthRate, r);

  return (
    <div>
      <div className="kompass-step">
        <div className="kompass-step-label">1. CAPM-diskonteringsrente</div>
        <div className="kompass-step-formula">r = Rf + β × ERP</div>
        <div className="kompass-step-formula">
          r = {fmtPct(riskFreeRate)} + {beta.toFixed(2)} × {fmtPct(equityRiskPremium)}
        </div>
        <div className="kompass-step-result">r = {fmtPct(r)}</div>
      </div>

      <div className="kompass-step">
        <div className="kompass-step-label">
          2. EPS brukt i beregningen ({epsMode === "normalized" ? "10-års normalisert" : "siste år"})
        </div>
        <div className="kompass-step-formula">EPS_brukt = {fmtNum(epsUsed, currency)}</div>
      </div>

      <div className="kompass-step">
        <div className="kompass-step-label">3. Earnings Power Value (EPV)</div>
        <div className="kompass-step-formula">EPV = EPS_brukt / r</div>
        <div className="kompass-step-formula">
          EPV = {epsUsed?.toFixed(2) ?? "N/A"} / {fmtPct(r)}
        </div>
        <div className="kompass-step-result">EPV = {fmtNum(epv, currency)}</div>
        {epv == null && <div className="kompass-step-note">EPS mangler for valgt modus.</div>}
        {epv != null && epsUsed <= 0 && (
          <div className="kompass-step-note">
            EPS er negativ -- EPV forutsetter bærekraftig positiv inntjening. Tallet vises kun for
            gjennomsiktighet, ikke som en reell verdivurdering.
          </div>
        )}
      </div>

      <div className="kompass-step">
        <div className="kompass-step-label">4. Gordon Growth / Dividend Discount Model (DDM)</div>
        <div className="kompass-step-formula">V0 = D0 × (1 + g) / (r - g)</div>
        <div className="kompass-step-formula">
          D0 = {fmtNum(dpsLatest, currency)}, g = {fmtPct(growthRate)}
        </div>
        <div className="kompass-step-result">DDM = {fmtNum(ddm, currency)}</div>
        {ddm == null && (
          <div className="kompass-step-note">
            {dpsLatest ? "r må være høyere enn g." : "Selskapet betaler ikke utbytte -- DDM er ikke anvendelig."}
          </div>
        )}
      </div>
    </div>
  );
}

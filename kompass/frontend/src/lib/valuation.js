// Mirrors backend/app/valuation.py exactly, so slider drags recompute
// instantly client-side without a round trip. Keep in sync with the Python
// module -- it is the source of truth; this file must never diverge from it.

// CAPM: r = Rf + beta x ERP
export function capmDiscountRate(riskFreeRate, beta, equityRiskPremium) {
  return riskFreeRate + beta * equityRiskPremium;
}

// Earnings Power Value (Greenwald), no-growth case: EPV = EPS / r
export function epvPerShare(eps, discountRate) {
  if (eps == null || discountRate <= 0) return null;
  return eps / discountRate;
}

// Gordon Growth / single-stage DDM: V0 = D0 x (1 + g) / (r - g), requires r > g
export function ddmGordonGrowth(dpsLatest, growthRate, discountRate) {
  if (dpsLatest == null || dpsLatest <= 0) return null;
  if (discountRate <= growthRate) return null;
  return (dpsLatest * (1 + growthRate)) / (discountRate - growthRate);
}

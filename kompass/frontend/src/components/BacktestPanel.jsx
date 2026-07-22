import { useState } from "react";
import LineChart from "./LineChart.jsx";
import { fetchBacktest } from "../lib/api.js";

const STRATEGIES = [
  { value: "momentum", label: "Momentum (12-1 mnd)" },
  { value: "mean_reversion", label: "Mean reversion (z-score)" },
];

function StatRow({ label, value }) {
  return (
    <div className="kompass-metric">
      <div className="kompass-metric-label">{label}</div>
      <div className="kompass-metric-value">{value}</div>
    </div>
  );
}

const pct = (v) => (v == null ? "N/A" : `${(v * 100).toFixed(1)}%`);
const num = (v) => (v == null ? "N/A" : v.toFixed(2));

export default function BacktestPanel({ ticker }) {
  const [strategy, setStrategy] = useState("momentum");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  async function run() {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchBacktest(ticker, { strategy, years: 10 });
      setResult(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="kompass-panel">
      <div className="kompass-panel-title">Backtest ({ticker})</div>
      <div className="kompass-search-row">
        <select
          className="kompass-input"
          value={strategy}
          onChange={(e) => setStrategy(e.target.value)}
        >
          {STRATEGIES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
        <button className="kompass-button secondary" onClick={run} disabled={loading}>
          {loading ? "Kjører..." : "Kjør backtest"}
        </button>
      </div>

      {error && <div className="kompass-warning">{error}</div>}

      {result && (
        <>
          <LineChart
            series={[
              { label: "Strategi", values: result.equity_curve_strategy, color: "#c7a652" },
              { label: "Kjøp-og-hold", values: result.equity_curve_buy_hold, color: "#5f7a8a" },
            ]}
          />
          <div className="kompass-metric-grid" style={{ marginTop: "1rem" }}>
            <StatRow label="CAGR (strategi)" value={pct(result.strategy_stats.cagr)} />
            <StatRow label="CAGR (kjøp/hold)" value={pct(result.buy_hold_stats.cagr)} />
            <StatRow label="Sharpe (strategi)" value={num(result.strategy_stats.sharpe_ratio)} />
            <StatRow label="Maks drawdown (strategi)" value={pct(result.strategy_stats.max_drawdown)} />
            <StatRow label="Andel tid investert" value={pct(result.strategy_stats.time_in_market)} />
            <StatRow label="Antall handler" value={result.strategy_stats.n_trades} />
          </div>
        </>
      )}
    </div>
  );
}

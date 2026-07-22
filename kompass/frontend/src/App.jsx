import { useState } from "react";
import TickerSearch from "./components/TickerSearch.jsx";
import ValuationPanel from "./components/ValuationPanel.jsx";
import BacktestPanel from "./components/BacktestPanel.jsx";
import LineChart from "./components/LineChart.jsx";
import { fetchAnalyze, fetchHistorical } from "./lib/api.js";

export default function App() {
  const [ticker, setTicker] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [historical, setHistorical] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  async function handleSearch(nextTicker) {
    setLoading(true);
    setError(null);
    setAnalysis(null);
    setHistorical(null);
    try {
      const [analyzeResult, historicalResult] = await Promise.all([
        fetchAnalyze(nextTicker, { eps_mode: "latest", normalize_years: 10 }),
        fetchHistorical(nextTicker, 10),
      ]);
      setAnalysis(analyzeResult);
      setHistorical(historicalResult);
      setTicker(nextTicker);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="kompass-app">
      <header className="kompass-header">
        <div>
          <h1 className="kompass-title">Kompass</h1>
          <div className="kompass-subtitle">Kvantitativ analyse — Oslo Børs</div>
        </div>
      </header>

      <div className="kompass-panel">
        <div className="kompass-panel-title">Søk</div>
        <TickerSearch onSearch={handleSearch} loading={loading} />
      </div>

      {error && (
        <div className="kompass-panel kompass-error-panel">
          <div className="kompass-panel-title">Feil</div>
          <div className="kompass-warning">{error}</div>
        </div>
      )}

      {loading && <div className="kompass-loading">Henter data...</div>}

      {analysis && (
        <>
          <div className="kompass-panel">
            <div className="kompass-panel-title">
              {analysis.company_name} ({analysis.ticker}) — {analysis.exchange}
            </div>
            {historical && (
              <LineChart
                series={[
                  {
                    label: `Sluttkurs (${historical.years_available} år)`,
                    values: historical.points.map((p) => p.adjusted_close),
                    color: "#c7a652",
                  },
                ]}
              />
            )}
          </div>

          <ValuationPanel analysis={analysis} />
          <BacktestPanel ticker={analysis.ticker} />
        </>
      )}
    </div>
  );
}

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function getJson(path, params = {}) {
  const url = new URL(API_BASE + path);
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null) url.searchParams.set(key, value);
  });
  const resp = await fetch(url);
  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const body = await resp.json();
      detail = body.detail || detail;
    } catch {
      // response had no JSON body
    }
    throw new Error(detail);
  }
  return resp.json();
}

export function fetchAnalyze(ticker, params) {
  return getJson(`/analyze/${encodeURIComponent(ticker)}`, params);
}

export function fetchHistorical(ticker, years = 10) {
  return getJson(`/historical/${encodeURIComponent(ticker)}`, { years });
}

export function fetchBacktest(ticker, params) {
  return getJson(`/backtest/${encodeURIComponent(ticker)}`, params);
}

export function fetchTickers() {
  return getJson("/tickers");
}

import { useState } from "react";

export default function TickerSearch({ onSearch, loading }) {
  const [value, setValue] = useState("EQNR.OL");

  function submit(e) {
    e.preventDefault();
    if (value.trim()) onSearch(value.trim().toUpperCase());
  }

  return (
    <form className="kompass-search-row" onSubmit={submit}>
      <input
        className="kompass-input"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder="TICKER, F.EKS. EQNR.OL"
      />
      <button className="kompass-button" type="submit" disabled={loading}>
        {loading ? "Analyserer..." : "Analyser"}
      </button>
    </form>
  );
}

import { useEffect, useMemo, useRef, useState } from "react";
import { fetchTickers } from "../lib/api.js";

export default function TickerSearch({ onSearch, loading }) {
  const [value, setValue] = useState("EQNR.OL");
  const [allTickers, setAllTickers] = useState([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const containerRef = useRef(null);

  useEffect(() => {
    fetchTickers()
      .then(setAllTickers)
      .catch(() => setAllTickers([])); // autocomplete is a convenience -- typing a ticker still works without it
  }, []);

  useEffect(() => {
    function onClickOutside(e) {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setShowSuggestions(false);
      }
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  const suggestions = useMemo(() => {
    const q = value.trim().toLowerCase();
    if (!q) return [];
    return allTickers
      .filter((t) => t.symbol.toLowerCase().includes(q) || t.name.toLowerCase().includes(q))
      .slice(0, 8);
  }, [value, allTickers]);

  function submit(e) {
    e.preventDefault();
    if (value.trim()) {
      onSearch(value.trim().toUpperCase());
      setShowSuggestions(false);
    }
  }

  function pick(entry) {
    setValue(entry.ticker);
    setShowSuggestions(false);
    onSearch(entry.ticker);
  }

  return (
    <div ref={containerRef} style={{ position: "relative" }}>
      <form className="kompass-search-row" onSubmit={submit}>
        <input
          className="kompass-input"
          value={value}
          onChange={(e) => {
            setValue(e.target.value);
            setShowSuggestions(true);
          }}
          onFocus={() => setShowSuggestions(true)}
          placeholder={`TICKER ELLER SELSKAPSNAVN (${allTickers.length || "..."} PÅ OSLO BØRS)`}
          autoComplete="off"
        />
        <button className="kompass-button" type="submit" disabled={loading}>
          {loading ? "Analyserer..." : "Analyser"}
        </button>
      </form>

      {showSuggestions && suggestions.length > 0 && (
        <div className="kompass-suggestions">
          {suggestions.map((entry) => (
            <div key={entry.ticker} className="kompass-suggestion" onClick={() => pick(entry)}>
              <span className="kompass-suggestion-ticker">{entry.ticker}</span>
              <span className="kompass-suggestion-name">{entry.name}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

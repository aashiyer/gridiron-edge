import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import { useSport } from "../lib/SportContext";
import { usePolling } from "../lib/usePolling";
import type { NewsTickerItem } from "../lib/types";

type TickerFilter = "all" | "nfl" | "nba";

function timeAgo(iso: string): string {
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return "";
  const mins = Math.max(0, Math.floor((Date.now() - ts) / 60_000));
  if (mins < 1) return "now";
  if (mins < 60) return `${mins}m`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h`;
  return `${Math.floor(hrs / 24)}d`;
}

export function NewsTicker() {
  const { sport } = useSport();
  const [filter, setFilter] = useState<TickerFilter>(sport);
  const [items, setItems] = useState<NewsTickerItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    setFilter(sport);
  }, [sport]);

  const fetchNews = useCallback(async () => {
    try {
      const res = await api.newsTicker(filter, 20);
      setItems(res.items);
    } catch {
      // Keep previous items on transient errors
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    fetchNews();
  }, [fetchNews]);

  usePolling(fetchNews, 60_000, true);

  const durationSeconds = Math.max(40, items.length * 6.5);

  return (
    <div className="sticky top-12 md:top-0 z-10 h-9 border-b border-[var(--border)] bg-[var(--bg)] flex items-center text-[11px] sm:text-[12px] select-none">
      <div className="flex items-center gap-1.5 sm:gap-2 pl-2.5 sm:pl-3 pr-2 sm:pr-2.5 border-r border-[var(--border)] shrink-0 h-full bg-[var(--card)]">
        <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
        <div className="flex items-center gap-0.5" role="tablist" aria-label="News ticker sport filter">
          {(["all", "nfl", "nba"] as const).map((opt) => (
            <button
              key={opt}
              type="button"
              role="tab"
              aria-selected={filter === opt}
              onClick={() => setFilter(opt)}
              className={`px-2 py-1 sm:px-1.5 sm:py-0.5 text-[10px] font-semibold uppercase tracking-[0.12em] transition-colors cursor-pointer ${
                filter === opt
                  ? "bg-[var(--accent)] text-[var(--accent-text)]"
                  : "text-[var(--text-faint)] hover:text-[var(--text)]"
              }`}
            >
              {opt}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => setPaused((p) => !p)}
          aria-label={paused ? "Resume news ticker" : "Pause news ticker"}
          title={paused ? "Resume" : "Pause"}
          className="px-1.5 py-1 text-[10px] text-[var(--text-faint)] hover:text-[var(--text)] transition-colors cursor-pointer"
        >
          {paused ? "▶" : "❚❚"}
        </button>
      </div>

      <div className="ticker-wrap flex-1 overflow-hidden h-full flex items-center">
        {loading && items.length === 0 ? (
          <span className="px-3 sm:px-4 text-[11px] text-[var(--text-faint)]">Loading breaking news...</span>
        ) : items.length === 0 ? (
          <span className="px-3 sm:px-4 text-[11px] text-[var(--text-faint)]">No recent alerts available.</span>
        ) : (
          <div
            className="ticker-track items-center"
            style={
              {
                "--ticker-duration": `${durationSeconds}s`,
                animationPlayState: paused ? "paused" : undefined,
              } as React.CSSProperties
            }
          >
            {[0, 1].map((dup) => (
              <div key={dup} className="flex items-center shrink-0" aria-hidden={dup === 1}>
                {items.map((item) => {
                  const ago = timeAgo(item.created_at);
                  return (
                    <a
                      key={`${dup}-${item.id}`}
                      href={item.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 sm:gap-2 px-3 sm:px-4 text-[var(--text-muted)] hover:text-[var(--text)] active:text-[var(--text)] transition-colors whitespace-nowrap"
                    >
                      <span className="text-[10px] font-semibold uppercase tracking-[0.12em] px-1 py-0.2 border border-[var(--border)] text-[var(--text-faint)]">
                        {item.sport}
                      </span>
                      {ago && <span className="text-[10px] text-[var(--text-faint)] tabular-nums">{ago}</span>}
                      <span className="text-[11px] sm:text-[12px] text-[var(--text)]">{item.text}</span>
                      <span className="text-[var(--text-faint)] pl-1.5 sm:pl-2">•</span>
                    </a>
                  );
                })}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

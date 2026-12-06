import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useSport } from "../lib/SportContext";
import { usePolling } from "../lib/usePolling";
import type { NewsTickerItem } from "../lib/types";

type NewsFilter = "all" | "nfl" | "nba" | "soccer";

function formatTimestamp(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function timeAgo(iso: string): string {
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return "";
  const mins = Math.max(0, Math.floor((Date.now() - ts) / 60_000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

export function NewsPage() {
  const { sport } = useSport();
  const [searchParams, setSearchParams] = useSearchParams();
  const paramSport = searchParams.get("sport");
  const initialFilter: NewsFilter =
    paramSport === "nfl" || paramSport === "nba" || paramSport === "soccer" || paramSport === "all" ? paramSport : sport;

  const [filter, setFilter] = useState<NewsFilter>(initialFilter);
  const [items, setItems] = useState<NewsTickerItem[]>([]);
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchNews = useCallback(async (activeFilter: NewsFilter) => {
    try {
      const res = await api.newsTicker(activeFilter, 40);
      setItems(res.items);
      setUpdatedAt(res.updated_at);
    } catch {
      // Keep previous items on transient errors
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setItems([]);
    setLoading(true);
    fetchNews(filter);
  }, [filter, fetchNews]);

  usePolling(() => fetchNews(filter), 60_000, true);

  function selectFilter(next: NewsFilter) {
    setFilter(next);
    setSearchParams({ sport: next }, { replace: true });
  }

  return (
    <div className="max-w-3xl mx-auto px-4 py-6 sm:py-8 flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[var(--text)]">Breaking News &amp; Injuries</h1>
          <p className="text-xs text-[var(--text-muted)] mt-1">
            Off-field news, transactions, and injury updates only
            {updatedAt ? ` · Updated ${formatTimestamp(updatedAt)}` : ""}
          </p>
        </div>

        <div className="flex items-center gap-1 p-1 rounded-lg border border-[var(--border)] bg-[var(--card)]" role="tablist">
          {(["all", "nfl", "nba", "soccer"] as const).map((opt) => (
            <button
              key={opt}
              type="button"
              role="tab"
              aria-selected={filter === opt}
              onClick={() => selectFilter(opt)}
              className={`px-3 py-1 text-xs font-semibold uppercase tracking-wider transition-colors cursor-pointer ${
                filter === opt
                  ? "bg-[var(--accent)] text-[var(--accent-text)]"
                  : "text-[var(--text-muted)] hover:text-[var(--text)]"
              }`}
            >
              {opt}
            </button>
          ))}
        </div>
      </div>

      <div className="rounded-xl border border-[var(--border)] bg-[var(--card)] divide-y divide-[var(--border)]">
        {loading && items.length === 0 ? (
          <div className="p-6 text-sm text-[var(--text-faint)]">Loading news &amp; injury updates...</div>
        ) : items.length === 0 ? (
          <div className="p-6 text-sm text-[var(--text-faint)]">No recent news or injury updates found.</div>
        ) : (
          <ul className="divide-y divide-[var(--border)]">
            {items.map((item) => (
              <li key={item.id} className="px-4 py-3.5 hover:bg-[var(--surface)] transition-colors">
                <div className="flex items-start gap-2.5">
                  <span className="text-[var(--text-faint)] mt-0.5 select-none">•</span>
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 mb-1">
                      <span className="text-[10px] font-semibold uppercase tracking-[0.12em] px-1.5 py-0.5 border border-[var(--border)] text-[var(--text-faint)]">
                        {item.sport}
                      </span>
                      <time className="text-[11px] font-medium text-[var(--text-muted)] tabular-nums">
                        {formatTimestamp(item.created_at)}
                      </time>
                      <span className="text-[11px] text-[var(--text-faint)]">
                        ({timeAgo(item.created_at)})
                      </span>
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="ml-auto text-[11px] text-[var(--text-faint)] hover:text-[var(--text)] transition-colors"
                      >
                        Source ↗
                      </a>
                    </div>
                    <p className="text-[13px] sm:text-sm text-[var(--text)] leading-relaxed">{item.text}</p>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

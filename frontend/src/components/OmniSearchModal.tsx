"use client";

import { useEffect, useRef, useState } from "react";
import { Search, X, ArrowRight } from "lucide-react";
import { apiFetch, soundFX } from "@/lib/api";
import type { SearchResultItem, ViewId } from "@/types/nexus";

interface OmniSearchModalProps {
  open: boolean;
  onClose: () => void;
  onNavigate: (view: ViewId) => void;
}

const CATEGORIES = [
  { id: "all", label: "All" },
  { id: "clients", label: "Clients" },
  { id: "projects", label: "Projects" },
  { id: "tasks", label: "Tasks" },
  { id: "bugs", label: "Bugs" },
  { id: "employees", label: "Staff" },
];

export function OmniSearchModal({ open, onClose, onNavigate }: OmniSearchModalProps) {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      setTimeout(() => inputRef.current?.focus(), 60);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const trimmed = query.trim();
    if (!trimmed) {
      setResults([]);
      setError("");
      return;
    }

    const timer = setTimeout(async () => {
      setLoading(true);
      setError("");
      try {
        let data = await apiFetch<{ results: SearchResultItem[] }>(
          `/api/search?q=${encodeURIComponent(trimmed)}&entity=${category}`
        );
        let list = data.results || [];
        if (list.length === 0) {
          data = await apiFetch<{ results: SearchResultItem[] }>(
            `/api/search?q=${encodeURIComponent(trimmed)}&entity=${category}&fuzzy=true`
          );
          list = data.results || [];
        }
        setResults(list);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Search failed");
      } finally {
        setLoading(false);
      }
    }, 220);

    return () => clearTimeout(timer);
  }, [query, category, open]);

  if (!open) return null;

  function handleSelect(item: SearchResultItem) {
    soundFX.playClick();
    const map: Record<string, ViewId> = {
      client: "view-clients",
      project: "view-projects",
      task: "view-projects",
      bug: "view-bugs",
      employee: "view-time-tracking",
    };
    onNavigate(map[item.entity_type] || "view-overview");
    onClose();
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-20 px-4 bg-black/70 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="glass-panel rounded-2xl w-full max-w-2xl overflow-hidden shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Input Row */}
        <div className="flex items-center gap-3 px-4 py-3.5 border-b border-white/10 bg-slate-950/60">
          <Search className="w-5 h-5 text-sky-400 shrink-0" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search across all 27 entities: clients, projects, tasks, bugs, staff..."
            className="flex-1 bg-transparent text-white text-sm focus:outline-none placeholder:text-slate-500"
          />
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-white/10"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Category Filter Pills */}
        <div className="flex flex-wrap gap-2 px-4 py-2.5 border-b border-white/10 bg-slate-900/50">
          {CATEGORIES.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => {
                soundFX.playClick();
                setCategory(c.id);
              }}
              className={`px-3 py-1 rounded-full text-xs font-medium transition ${
                category === c.id
                  ? "bg-sky-500/20 text-sky-300 border border-sky-400/50"
                  : "bg-white/5 text-slate-400 border border-white/10 hover:text-white"
              }`}
            >
              {c.label}
            </button>
          ))}
        </div>

        {/* Results */}
        <div className="max-h-96 overflow-y-auto p-4 space-y-2">
          {!query.trim() && (
            <div className="text-center text-xs text-slate-400 py-8">
              Type a query to search with PostgreSQL <code className="text-sky-400">pg_trgm</code> fuzzy matching...
            </div>
          )}
          {loading && (
            <div className="text-center text-xs text-slate-400 py-8">
              Searching across 27 relational entities...
            </div>
          )}
          {error && (
            <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-300 text-xs">
              {error}
            </div>
          )}
          {!loading && query.trim() && results.length === 0 && !error && (
            <div className="text-center text-xs text-slate-400 py-8">
              Zero matches found for &quot;{query}&quot;.
            </div>
          )}
          {!loading &&
            results.map((r) => (
              <button
                key={`${r.entity_type}-${r.id}`}
                type="button"
                onClick={() => handleSelect(r)}
                className="w-full text-left p-3 rounded-xl bg-white/[0.03] hover:bg-sky-500/10 border border-white/10 hover:border-sky-400/40 flex items-center justify-between gap-4 transition"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-sky-500/20 text-sky-300 border border-sky-400/30">
                      {r.entity_type}
                    </span>
                    {r.status && (
                      <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/15 text-emerald-300 border border-emerald-400/30">
                        {r.status}
                      </span>
                    )}
                    <span className="text-sm font-semibold text-white">{r.title}</span>
                  </div>
                  <div className="text-xs text-slate-400 mt-1">{r.subtitle}</div>
                </div>
                <span className="flex items-center gap-1 text-xs text-sky-400 shrink-0">
                  View <ArrowRight className="w-3.5 h-3.5" />
                </span>
              </button>
            ))}
        </div>
      </div>
    </div>
  );
}

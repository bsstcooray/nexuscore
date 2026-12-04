"use client";

import { useEffect, useState } from "react";
import { GitBranch, Play } from "lucide-react";
import { apiFetch, soundFX } from "@/lib/api";

interface StagedEvent {
  staging_id?: number;
  id?: number;
  repo_name?: string;
  event_type?: string;
  title?: string;
  sync_status?: string;
  status?: string;
}

export function GithubSyncView() {
  const [staged, setStaged] = useState<StagedEvent[]>([]);
  const [msg, setMsg] = useState("");

  async function loadStaged() {
    try {
      const data = await apiFetch<{ staged_events?: StagedEvent[]; items?: StagedEvent[] } | StagedEvent[]>(
        "/api/github/staging"
      );
      if (Array.isArray(data)) setStaged(data);
      else setStaged(data.staged_events || data.items || []);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadStaged();
  }, []);

  async function runSync() {
    soundFX.playClick();
    try {
      const res = await apiFetch<{ message?: string; upserted_bugs?: number }>(
        "/api/db/procedures/run/sp_sync_github_staging",
        { method: "POST" }
      );
      soundFX.playSuccess();
      setMsg(res.message || `sp_sync_github_staging promoted ${res.upserted_bugs ?? 0} staged issues into BUG.`);
      await loadStaged();
    } catch (err) {
      soundFX.playWarning();
      setMsg(err instanceof Error ? err.message : "Sync failed");
    }
  }

  return (
    <div className="glass-panel rounded-2xl p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-bold text-white flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-sky-400" /> GitHub Webhook Staging Queue (FR-46..FR-48)
          </h3>
          <p className="text-xs text-slate-400">
            Decoupled staging isolation buffer promoting verified payloads into BUG via sp_sync_github_staging
          </p>
        </div>
        <button
          type="button"
          onClick={runSync}
          className="px-3.5 py-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold flex items-center gap-1.5"
        >
          <Play className="w-3.5 h-3.5" /> Run Staging Sync
        </button>
      </div>

      {msg && (
        <div className="p-3 rounded-xl bg-sky-500/15 border border-sky-400/30 text-sky-200 text-xs">{msg}</div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="text-slate-400 border-b border-white/10">
            <tr>
              <th className="py-2 pr-3">Staging ID</th>
              <th className="py-2 pr-3">Repository / Event</th>
              <th className="py-2 pr-3">Summary</th>
              <th className="py-2">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {staged.map((s, idx) => (
              <tr key={s.staging_id ?? s.id ?? idx}>
                <td className="py-3 pr-3 font-mono text-sky-400">GH-{s.staging_id ?? s.id ?? idx + 1}</td>
                <td className="py-3 pr-3 text-white">{s.repo_name || s.event_type || "HelaNexus/nexus-core-mono"}</td>
                <td className="py-3 pr-3 text-slate-300">{s.title || "Webhook issue payload"}</td>
                <td className="py-3">
                  <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 text-[10px] font-bold uppercase">
                    {s.sync_status || s.status || "STAGED"}
                  </span>
                </td>
              </tr>
            ))}
            {staged.length === 0 && (
              <tr>
                <td colSpan={4} className="py-6 text-center text-slate-400">
                  No pending webhook payloads in GITHUB_STAGING.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

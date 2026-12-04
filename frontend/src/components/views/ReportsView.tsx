"use client";

import { useEffect, useState } from "react";
import { BarChart3, Download, RefreshCw } from "lucide-react";
import { apiFetch, getApiBase, soundFX } from "@/lib/api";

interface SprintBurndownRow {
  project_code: string;
  project_name: string;
  sprint_number: number;
  total_tasks: number;
  completed_tasks: number;
  total_estimated_hours: number;
  total_actual_hours: number;
  completion_percentage: number;
}

interface ClientSummaryRow {
  client_id: number;
  company_name: string;
  billing_tier: string;
  total_projects: number;
  active_projects: number;
  total_allocated_budget: number;
  total_spent_budget: number;
  avg_health_score: number;
}

export function ReportsView() {
  const [burndown, setBurndown] = useState<SprintBurndownRow[]>([]);
  const [clientSummary, setClientSummary] = useState<ClientSummaryRow[]>([]);
  const [msg, setMsg] = useState("");

  async function loadReports() {
    try {
      const [bd, cs] = await Promise.all([
        apiFetch<{ records: SprintBurndownRow[] }>("/api/reports/materialized-views/sprint-burndown"),
        apiFetch<{ records: ClientSummaryRow[] }>("/api/reports/materialized-views/client-summary"),
      ]);
      setBurndown(bd.records || []);
      setClientSummary(cs.records || []);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadReports();
  }, []);

  async function refreshViews() {
    soundFX.playClick();
    try {
      await apiFetch("/api/db/procedures/run/sp_refresh_all_materialized_views", { method: "POST" });
      soundFX.playSuccess();
      setMsg("Materialized views refreshed: mv_sprint_burndown and mv_client_project_summary.");
      await loadReports();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Refresh failed");
    }
  }

  return (
    <div className="space-y-6">
      <div className="glass-panel rounded-2xl p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-purple-400" /> Materialized Views & BI Reports (FR-55..FR-60)
            </h3>
            <p className="text-xs text-slate-400">
              High-speed analytical caching with CSV & JSON streaming exports
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={refreshViews}
              className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs text-slate-200 flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Refresh Views
            </button>
            <a
              href={`${getApiBase()}/api/reports/export?report_type=projects&format=csv`}
              target="_blank"
              rel="noreferrer"
              className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs text-slate-200 flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" /> Projects CSV
            </a>
            <a
              href={`${getApiBase()}/api/reports/export?report_type=weekly-progress&format=json`}
              target="_blank"
              rel="noreferrer"
              className="px-3 py-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" /> Export JSON
            </a>
          </div>
        </div>

        {msg && (
          <div className="p-3 rounded-xl bg-emerald-500/15 border border-emerald-400/30 text-emerald-200 text-xs">
            {msg}
          </div>
        )}

        {/* MV 1 */}
        <div className="space-y-2">
          <h4 className="text-xs font-bold text-sky-400 uppercase tracking-wider">
            1. mv_sprint_burndown
          </h4>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-white/10">
                <tr>
                  <th className="py-2 pr-3">Code</th>
                  <th className="py-2 pr-3">Project</th>
                  <th className="py-2 pr-3">Tasks</th>
                  <th className="py-2 pr-3">Completed</th>
                  <th className="py-2 pr-3">Est Hours</th>
                  <th className="py-2">Completion</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {burndown.map((r, i) => (
                  <tr key={i}>
                    <td className="py-2.5 pr-3 font-mono text-sky-400">{r.project_code}</td>
                    <td className="py-2.5 pr-3 font-semibold text-white">{r.project_name}</td>
                    <td className="py-2.5 pr-3">{r.total_tasks}</td>
                    <td className="py-2.5 pr-3 text-emerald-400 font-bold">{r.completed_tasks}</td>
                    <td className="py-2.5 pr-3">{r.total_estimated_hours}h</td>
                    <td className="py-2.5">
                      <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 font-semibold">
                        {r.completion_percentage}%
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* MV 2 */}
        <div className="space-y-2">
          <h4 className="text-xs font-bold text-emerald-400 uppercase tracking-wider">
            2. mv_client_project_summary
          </h4>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-white/10">
                <tr>
                  <th className="py-2 pr-3">Client</th>
                  <th className="py-2 pr-3">Tier</th>
                  <th className="py-2 pr-3">Projects</th>
                  <th className="py-2 pr-3">Allocated</th>
                  <th className="py-2">Avg Health</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {clientSummary.map((r) => (
                  <tr key={r.client_id}>
                    <td className="py-2.5 pr-3 font-semibold text-white">{r.company_name}</td>
                    <td className="py-2.5 pr-3 uppercase text-purple-300">{r.billing_tier}</td>
                    <td className="py-2.5 pr-3">{r.total_projects}</td>
                    <td className="py-2.5 pr-3 text-emerald-400 font-semibold">
                      ${Number(r.total_allocated_budget || 0).toLocaleString()}
                    </td>
                    <td className="py-2.5 text-sky-300 font-semibold">{r.avg_health_score}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}

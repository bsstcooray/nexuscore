"use client";

import { useEffect, useState } from "react";
import { Database, Play, Terminal } from "lucide-react";
import { apiFetch, soundFX } from "@/lib/api";

interface EntityColumn {
  name: string;
  type: string;
  constraint: string;
  index: string;
}

interface EntityMeta {
  group: string;
  rows: string;
  norm: string;
  columns: EntityColumn[];
}

export function DatabaseView() {
  const [meta, setMeta] = useState<Record<string, EntityMeta>>({});
  const [selectedEntity, setSelectedEntity] = useState<string>("CLIENT");
  const [sql, setSql] = useState("SELECT client_id, company_name, billing_tier FROM client LIMIT 10");
  const [sqlOutput, setSqlOutput] = useState<string>("");
  const [procOutput, setProcOutput] = useState<string>("");

  useEffect(() => {
    apiFetch<{ meta: Record<string, EntityMeta> }>("/api/db/schema/entities")
      .then((d) => setMeta(d.meta || {}))
      .catch(() => {});
  }, []);

  async function runSql(e: React.FormEvent) {
    e.preventDefault();
    soundFX.playClick();
    try {
      const res = await apiFetch<unknown>("/api/db/sql/execute", {
        method: "POST",
        body: JSON.stringify({ query: sql }),
      });
      soundFX.playSuccess();
      setSqlOutput(JSON.stringify(res, null, 2));
    } catch (err) {
      soundFX.playWarning();
      setSqlOutput(`Error: ${err instanceof Error ? err.message : "Query rejected"}`);
    }
  }

  async function runProcedure(proc: string) {
    soundFX.playClick();
    try {
      const res = await apiFetch<unknown>(`/api/db/procedures/run/${proc}`, { method: "POST" });
      soundFX.playSuccess();
      setProcOutput(JSON.stringify(res, null, 2));
    } catch (err) {
      soundFX.playWarning();
      setProcOutput(`Error: ${err instanceof Error ? err.message : "Failed"}`);
    }
  }

  const activeMeta = meta[selectedEntity];

  return (
    <div className="space-y-6">
      {/* Schema Inspector */}
      <div className="glass-panel rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <Database className="w-4 h-4 text-sky-400" /> 27-Entity 3NF/BCNF Schema Inspector
            </h3>
            <p className="text-xs text-slate-400">PostgreSQL 16+ Relational Architecture & Stored Procedures</p>
          </div>
          <span className="px-3 py-1 rounded-full bg-emerald-500/15 text-emerald-300 text-xs font-semibold">
            3NF / BCNF Verified
          </span>
        </div>

        <div className="flex flex-wrap gap-2">
          {Object.keys(meta).map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => setSelectedEntity(k)}
              className={`px-3 py-1 rounded-lg text-xs font-mono border transition ${
                selectedEntity === k
                  ? "bg-sky-500/20 border-sky-400/50 text-sky-300"
                  : "bg-white/5 border-white/10 text-slate-400 hover:text-white"
              }`}
            >
              {k}
            </button>
          ))}
        </div>

        {activeMeta && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-white/10">
                <tr>
                  <th className="py-2 pr-3">Column</th>
                  <th className="py-2 pr-3">Data Type</th>
                  <th className="py-2 pr-3">Constraint</th>
                  <th className="py-2">Index</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5 font-mono">
                {activeMeta.columns.map((c) => (
                  <tr key={c.name}>
                    <td className="py-2 pr-3 text-white font-semibold">{c.name}</td>
                    <td className="py-2 pr-3 text-sky-300">{c.type}</td>
                    <td className="py-2 pr-3 text-amber-300">{c.constraint}</td>
                    <td className="py-2 text-emerald-300">{c.index}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Stored Procedure Runner + Safe SQL Console */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <h4 className="text-sm font-bold text-white flex items-center gap-2">
            <Play className="w-4 h-4 text-emerald-400" /> Live Stored Procedure Runner
          </h4>
          <div className="grid grid-cols-2 gap-2">
            {[
              "sp_assign_task_smart",
              "sp_sync_github_staging",
              "sp_refresh_project_metrics",
              "sp_verify_audit_hash_chain",
            ].map((proc) => (
              <button
                key={proc}
                type="button"
                onClick={() => runProcedure(proc)}
                className="p-2.5 rounded-xl bg-white/5 hover:bg-sky-500/15 border border-white/10 text-left text-xs font-mono text-sky-300"
              >
                {proc}()
              </button>
            ))}
          </div>
          {procOutput && (
            <pre className="p-3 rounded-xl bg-black/70 border border-white/10 text-[11px] font-mono text-emerald-300 overflow-x-auto max-h-52">
              {procOutput}
            </pre>
          )}
        </div>

        <div className="glass-panel rounded-2xl p-5 space-y-3">
          <h4 className="text-sm font-bold text-white flex items-center gap-2">
            <Terminal className="w-4 h-4 text-sky-400" /> Read-Only SQL Console (ceo_admin only)
          </h4>
          <form onSubmit={runSql} className="space-y-2">
            <textarea
              value={sql}
              onChange={(e) => setSql(e.target.value)}
              rows={3}
              className="w-full bg-slate-950/80 border border-white/15 rounded-xl p-3 text-xs font-mono text-sky-200 focus:outline-none focus:border-sky-400"
            />
            <button
              type="submit"
              className="px-4 py-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold"
            >
              Execute SELECT Query
            </button>
          </form>
          {sqlOutput && (
            <pre className="p-3 rounded-xl bg-black/70 border border-white/10 text-[11px] font-mono text-slate-200 overflow-x-auto max-h-52">
              {sqlOutput}
            </pre>
          )}
        </div>
      </div>
    </div>
  );
}

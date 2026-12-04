"use client";

import { useEffect, useState } from "react";
import { Sparkles, Lock } from "lucide-react";
import { apiFetch, soundFX } from "@/lib/api";
import type { CandidateRecord } from "@/types/nexus";

export function SmartAssignView() {
  const [taskId, setTaskId] = useState(1);
  const [candidates, setCandidates] = useState<CandidateRecord[]>([]);
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(false);

  async function loadCandidates(tId = taskId) {
    try {
      const data = await apiFetch<CandidateRecord[]>(`/api/smart-assign/candidates?task_id=${tId}`);
      setCandidates(data);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadCandidates();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function allocateAtomic() {
    setLoading(true);
    setMsg("");
    try {
      const res = await apiFetch<{ assigned_developer?: string; message: string }>(
        "/api/smart-assign/allocate",
        {
          method: "POST",
          body: JSON.stringify({ task_id: taskId, prefer_skill: "PostgreSQL" }),
        }
      );
      soundFX.playSuccess();
      setMsg(res.message);
      await loadCandidates(taskId);
    } catch (err) {
      soundFX.playWarning();
      setMsg(err instanceof Error ? err.message : "Allocation failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="glass-panel rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-emerald-400" /> Smart Assignee Engine (FR-43..FR-45)
            </h3>
            <p className="text-xs text-slate-400">
              Weighted Scoring: (Skill × 0.45) + (Capacity × 0.35) + (Dept × 0.20) with SELECT FOR UPDATE
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={taskId}
              onChange={(e) => {
                const id = Number(e.target.value);
                setTaskId(id);
                loadCandidates(id);
              }}
              className="bg-slate-950/70 border border-white/15 rounded-xl px-3 py-1.5 text-xs text-white"
            >
              <option value={1}>Task #1 — pg_trgm Fuzzy Matching</option>
              <option value={2}>Task #2 — WAL Archiving & PITR</option>
              <option value={3}>Task #3 — SELECT FOR UPDATE Lock</option>
            </select>
            <button
              type="button"
              disabled={loading}
              onClick={allocateAtomic}
              className="px-3.5 py-1.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
            >
              <Lock className="w-3.5 h-3.5" /> {loading ? "Locking..." : "1-Click ACID Allocate"}
            </button>
          </div>
        </div>

        {msg && (
          <div className="p-3 rounded-xl bg-emerald-500/15 border border-emerald-400/30 text-emerald-200 text-xs">
            {msg}
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {candidates.map((c, idx) => (
            <div key={c.employee_id} className="p-4 rounded-xl bg-white/[0.03] border border-white/10 space-y-2">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-xs font-mono text-sky-400 mr-2">#{idx + 1}</span>
                  <span className="font-bold text-white text-sm">{c.name}</span>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 text-xs font-bold">
                  {c.total_score}% Match
                </span>
              </div>
              <div className="text-xs text-slate-400">
                {c.designation} • Top Skill: <span className="text-sky-300">{c.top_skill}</span>
              </div>
              <div className="grid grid-cols-2 gap-2 pt-1 text-[11px]">
                <div className="p-2 rounded-lg bg-slate-950/60">
                  <span className="text-slate-400">Skill Match:</span>{" "}
                  <strong className="text-white">{c.skill_match_percentage}%</strong>
                </div>
                <div className="p-2 rounded-lg bg-slate-950/60">
                  <span className="text-slate-400">Free Capacity:</span>{" "}
                  <strong className="text-emerald-300">{c.workload_capacity_percentage}%</strong>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

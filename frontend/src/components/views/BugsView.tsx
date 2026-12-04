"use client";

import { useEffect, useState } from "react";
import { Bug, CheckCircle2, Plus, X } from "lucide-react";
import { apiFetch, soundFX } from "@/lib/api";
import type { BugRecord } from "@/types/nexus";

export function BugsView() {
  const [bugs, setBugs] = useState<BugRecord[]>([]);
  const [sevFilter, setSevFilter] = useState<string>("all");
  const [showReport, setShowReport] = useState(false);
  const [title, setTitle] = useState("");
  const [severity, setSeverity] = useState("high");
  const [steps, setSteps] = useState("");

  async function loadBugs() {
    try {
      const data = await apiFetch<{ bugs: BugRecord[] }>("/api/bugs");
      setBugs(data.bugs || []);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadBugs();
  }, []);

  async function resolveBug(bugId: number) {
    soundFX.playClick();
    try {
      await apiFetch(`/api/bugs/${bugId}/status`, {
        method: "PUT",
        body: JSON.stringify({ status: "resolved" }),
      });
      soundFX.playSuccess();
      await loadBugs();
    } catch {
      soundFX.playWarning();
    }
  }

  async function handleReport(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/api/bugs", {
        method: "POST",
        body: JSON.stringify({
          project_id: 1,
          title: title.trim(),
          severity,
          steps_to_reproduce: steps.trim(),
          assigned_to: 2,
        }),
      });
      soundFX.playSuccess();
      setShowReport(false);
      setTitle("");
      setSteps("");
      await loadBugs();
    } catch {
      soundFX.playWarning();
    }
  }

  const filtered = sevFilter === "all" ? bugs : bugs.filter((b) => b.severity === sevFilter);

  return (
    <div className="space-y-5">
      <div className="glass-panel rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <Bug className="w-4 h-4 text-rose-400" /> Defect Tracking & QA Lifecycle (FR-33..FR-39)
            </h3>
            <p className="text-xs text-slate-400">Severity triage, reproduction context, and developer resolution</p>
          </div>
          <button
            type="button"
            onClick={() => setShowReport(true)}
            className="px-3 py-1.5 rounded-xl bg-rose-500 hover:bg-rose-400 text-white text-xs font-semibold flex items-center gap-1.5"
          >
            <Plus className="w-3.5 h-3.5" /> Report Defect
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          {["all", "critical", "high", "medium", "low"].map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => setSevFilter(s)}
              className={`px-3 py-1 rounded-full text-xs font-medium capitalize border transition ${
                sevFilter === s
                  ? "bg-sky-500/20 border-sky-400/50 text-sky-300"
                  : "bg-white/5 border-white/10 text-slate-400 hover:text-white"
              }`}
            >
              {s} ({s === "all" ? bugs.length : bugs.filter((b) => b.severity === s).length})
            </button>
          ))}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-slate-400 border-b border-white/10">
              <tr>
                <th className="py-2.5 pr-3">ID</th>
                <th className="py-2.5 pr-3">Defect & Steps</th>
                <th className="py-2.5 pr-3">Severity</th>
                <th className="py-2.5 pr-3">Assignee</th>
                <th className="py-2.5 pr-3">Status</th>
                <th className="py-2.5">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {filtered.map((b) => (
                <tr key={b.bug_id} className="hover:bg-white/[0.02]">
                  <td className="py-3 pr-3 font-mono text-rose-400">BUG-{b.bug_id}</td>
                  <td className="py-3 pr-3">
                    <div className="font-semibold text-white">{b.title}</div>
                    <div className="text-[11px] text-slate-400">{b.steps_to_reproduce}</div>
                  </td>
                  <td className="py-3 pr-3 uppercase font-semibold text-amber-300">{b.severity}</td>
                  <td className="py-3 pr-3 text-sky-300">{b.assignee_name || "Unassigned"}</td>
                  <td className="py-3 pr-3">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                        b.status === "resolved"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : "bg-amber-500/20 text-amber-300"
                      }`}
                    >
                      {b.status}
                    </span>
                  </td>
                  <td className="py-3">
                    {b.status !== "resolved" ? (
                      <button
                        type="button"
                        onClick={() => resolveBug(b.bug_id)}
                        className="px-2.5 py-1 rounded-lg bg-emerald-500/15 border border-emerald-400/40 text-emerald-300 text-[11px] flex items-center gap-1"
                      >
                        <CheckCircle2 className="w-3 h-3" /> Resolve
                      </button>
                    ) : (
                      <span className="text-emerald-400 text-[11px]">Verified</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {showReport && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <form onSubmit={handleReport} className="glass-panel rounded-2xl p-6 w-full max-w-md space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="font-bold text-white text-sm">Report QA Defect</h4>
              <button type="button" onClick={() => setShowReport(false)} className="text-slate-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Defect summary *"
              required
              className="w-full bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
            />
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="w-full bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
            >
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
            <textarea
              value={steps}
              onChange={(e) => setSteps(e.target.value)}
              placeholder="Steps to reproduce *"
              required
              rows={3}
              className="w-full bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowReport(false)} className="px-3 py-1.5 rounded-lg text-xs text-slate-300">
                Cancel
              </button>
              <button type="submit" className="px-4 py-1.5 rounded-lg bg-rose-500 text-white text-xs font-semibold">
                Submit Defect
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

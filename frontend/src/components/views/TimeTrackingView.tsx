"use client";

import { useEffect, useState } from "react";
import { Clock, Plus, X } from "lucide-react";
import { apiFetch, soundFX } from "@/lib/api";
import type { EmployeeRecord, TimeLogRecord } from "@/types/nexus";

interface TimeSummary {
  total_hours: number;
  billable_hours: number;
  billable_percentage: number;
}

export function TimeTrackingView() {
  const [summary, setSummary] = useState<TimeSummary>({
    total_hours: 0,
    billable_hours: 0,
    billable_percentage: 0,
  });
  const [employees, setEmployees] = useState<EmployeeRecord[]>([]);
  const [logs, setLogs] = useState<TimeLogRecord[]>([]);
  const [showLogModal, setShowLogModal] = useState(false);

  const [taskId, setTaskId] = useState("1");
  const [hours, setHours] = useState("4");
  const [workSummary, setWorkSummary] = useState("");
  const [billable, setBillable] = useState(true);

  async function loadAll() {
    try {
      const [sRes, eRes, lRes] = await Promise.all([
        apiFetch<TimeSummary>("/api/time-logs/summary"),
        apiFetch<EmployeeRecord[]>("/api/employees"),
        apiFetch<{ time_logs: TimeLogRecord[] }>("/api/time-logs"),
      ]);
      setSummary(sRes);
      setEmployees(eRes);
      setLogs(lRes.time_logs || []);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleLogSubmit(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/api/time-logs", {
        method: "POST",
        body: JSON.stringify({
          task_id: Number(taskId),
          hours_spent: parseFloat(hours) || 1,
          logged_date: new Date().toISOString().split("T")[0],
          work_summary: workSummary.trim() || "Sprint task implementation",
          is_billable: billable,
        }),
      });
      soundFX.playSuccess();
      setShowLogModal(false);
      setWorkSummary("");
      await loadAll();
    } catch {
      soundFX.playWarning();
    }
  }

  return (
    <div className="space-y-6">
      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="glass-panel rounded-2xl p-4">
          <div className="text-xs text-slate-400">Total Logged Hours</div>
          <div className="text-2xl font-bold text-white mt-1">{summary.total_hours} hrs</div>
        </div>
        <div className="glass-panel rounded-2xl p-4">
          <div className="text-xs text-slate-400">Billable Utilization</div>
          <div className="text-2xl font-bold text-emerald-400 mt-1">{summary.billable_percentage}%</div>
        </div>
        <div className="glass-panel rounded-2xl p-4">
          <div className="text-xs text-slate-400">Billable Hours</div>
          <div className="text-2xl font-bold text-sky-400 mt-1">{summary.billable_hours} hrs</div>
        </div>
        <div className="glass-panel rounded-2xl p-4">
          <div className="text-xs text-slate-400">Active Staff</div>
          <div className="text-2xl font-bold text-purple-400 mt-1">{employees.length}</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Capacity Utilization */}
        <div className="glass-panel rounded-2xl p-5 space-y-4">
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <Clock className="w-4 h-4 text-amber-400" /> Staff Weekly Capacity Utilization (FR-57)
          </h3>
          <div className="space-y-3">
            {employees.map((e) => {
              const hrs = e.active_workload_hours ?? 16;
              const cap = e.weekly_capacity_hours ?? 40;
              const pct = Math.min(100, Math.round((hrs / cap) * 100));
              const barColor = pct >= 90 ? "bg-rose-500" : pct >= 70 ? "bg-amber-400" : "bg-emerald-400";
              return (
                <div key={e.employee_id} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="font-semibold text-white">
                      {e.full_name} <span className="text-slate-400 font-normal">({e.designation})</span>
                    </span>
                    <span className="text-slate-300 font-mono">
                      {hrs}h / {cap}h ({pct}%)
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-white/10 overflow-hidden">
                    <div className={`h-full ${barColor} transition-all`} style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Timesheet Logs */}
        <div className="glass-panel rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white">Recent Timesheet Entries (FR-40..FR-42)</h3>
            <button
              type="button"
              onClick={() => setShowLogModal(true)}
              className="px-3 py-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" /> Log Hours
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-white/10">
                <tr>
                  <th className="py-2 pr-2">Task</th>
                  <th className="py-2 pr-2">Hours</th>
                  <th className="py-2 pr-2">Date</th>
                  <th className="py-2 pr-2">Billable</th>
                  <th className="py-2">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {logs.map((l) => (
                  <tr key={l.log_id}>
                    <td className="py-2.5 pr-2 font-mono text-sky-400">TSK-{l.task_id}</td>
                    <td className="py-2.5 pr-2 font-bold text-white">{l.hours_spent}h</td>
                    <td className="py-2.5 pr-2 text-slate-400">{l.logged_date}</td>
                    <td className="py-2.5 pr-2">
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                          l.is_billable ? "bg-emerald-500/20 text-emerald-300" : "bg-amber-500/20 text-amber-300"
                        }`}
                      >
                        {l.is_billable ? "Billable" : "Internal"}
                      </span>
                    </td>
                    <td className="py-2.5 text-slate-300">{l.work_summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {showLogModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <form onSubmit={handleLogSubmit} className="glass-panel rounded-2xl p-6 w-full max-w-md space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="font-bold text-white text-sm">Log Task Work Hours</h4>
              <button type="button" onClick={() => setShowLogModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Task ID</label>
                <input
                  type="number"
                  value={taskId}
                  onChange={(e) => setTaskId(e.target.value)}
                  min="1"
                  className="w-full bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Hours Spent</label>
                <input
                  type="number"
                  step="0.5"
                  value={hours}
                  onChange={(e) => setHours(e.target.value)}
                  min="0.5"
                  className="w-full bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
                />
              </div>
            </div>
            <textarea
              value={workSummary}
              onChange={(e) => setWorkSummary(e.target.value)}
              placeholder="Work summary..."
              rows={3}
              className="w-full bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
            />
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input type="checkbox" checked={billable} onChange={(e) => setBillable(e.target.checked)} />
              Billable Client Delivery Hours
            </label>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowLogModal(false)} className="px-3 py-1.5 rounded-lg text-xs text-slate-300">
                Cancel
              </button>
              <button type="submit" className="px-4 py-1.5 rounded-lg bg-sky-500 text-white text-xs font-semibold">
                Save Entry
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

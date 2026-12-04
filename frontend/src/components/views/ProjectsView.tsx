"use client";

import { useEffect, useState } from "react";
import { Plus, RefreshCw, ArrowRightCircle } from "lucide-react";
import { apiFetch, soundFX } from "@/lib/api";
import type { ProjectRecord, TaskRecord, UserRole } from "@/types/nexus";

const KANBAN_COLS = [
  { id: "todo", label: "To Do", badge: "bg-slate-500/20 text-slate-300" },
  { id: "in_progress", label: "In Progress", badge: "bg-sky-500/20 text-sky-300" },
  { id: "review", label: "In Review", badge: "bg-amber-500/20 text-amber-300" },
  { id: "completed", label: "Completed", badge: "bg-emerald-500/20 text-emerald-300" },
];

export function ProjectsView({ role }: { role: UserRole }) {
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<number>(1);
  const [tasks, setTasks] = useState<TaskRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [showNewTask, setShowNewTask] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newPriority, setNewPriority] = useState("high");
  const [newHours, setNewHours] = useState("6");
  const [msg, setMsg] = useState("");

  async function loadAll(projId = selectedProjectId) {
    setLoading(true);
    try {
      const pRes = await apiFetch<{ projects: ProjectRecord[] } | ProjectRecord[]>("/api/projects");
      const pList = Array.isArray(pRes) ? pRes : pRes.projects || [];
      setProjects(pList);
      const activeId = pList.some((p) => p.project_id === projId)
        ? projId
        : pList[0]?.project_id || 1;
      setSelectedProjectId(activeId);

      const kRes = await apiFetch<{ columns?: Record<string, TaskRecord[]>; tasks?: TaskRecord[] }>(
        `/api/projects/${activeId}/kanban`
      );
      if (kRes.columns) {
        setTasks(Object.values(kRes.columns).flat());
      } else {
        setTasks(kRes.tasks || []);
      }
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed to load projects");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function moveTaskStatus(taskId: number, nextStatus: string) {
    soundFX.playClick();
    try {
      await apiFetch(`/api/projects/tasks/${taskId}/status`, {
        method: "PUT",
        body: JSON.stringify({ status: nextStatus }),
      });
      soundFX.playSuccess();
      await loadAll(selectedProjectId);
    } catch (err) {
      soundFX.playWarning();
      setMsg(err instanceof Error ? err.message : "Failed to update task");
    }
  }

  async function createTask(e: React.FormEvent) {
    e.preventDefault();
    if (!newTitle.trim()) return;
    try {
      await apiFetch(`/api/projects/${selectedProjectId}/tasks`, {
        method: "POST",
        body: JSON.stringify({
          title: newTitle.trim(),
          priority: newPriority,
          estimated_hours: parseFloat(newHours) || 4,
          status: "todo",
        }),
      });
      soundFX.playSuccess();
      setNewTitle("");
      setShowNewTask(false);
      await loadAll(selectedProjectId);
    } catch (err) {
      soundFX.playWarning();
      setMsg(err instanceof Error ? err.message : "Failed to create task");
    }
  }

  async function refreshProjectMetrics() {
    try {
      await apiFetch(`/api/projects/${selectedProjectId}/refresh-metrics`, { method: "POST" });
      soundFX.playSuccess();
      setMsg("Project metrics recalculated via sp_refresh_project_metrics.");
      await loadAll(selectedProjectId);
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed to refresh metrics");
    }
  }

  const hideFinance = role === "developer_qa" || role === "client";

  return (
    <div className="space-y-6">
      {/* Project Portfolio Strip */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {projects.map((p) => (
          <button
            key={p.project_id}
            type="button"
            onClick={() => {
              soundFX.playClick();
              setSelectedProjectId(p.project_id);
              loadAll(p.project_id);
            }}
            className={`glass-panel rounded-2xl p-4 text-left transition ${
              selectedProjectId === p.project_id ? "border-sky-400/70 ring-1 ring-sky-400/30" : ""
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="px-2 py-0.5 rounded text-[11px] font-mono bg-sky-500/20 text-sky-300">
                {p.code}
              </span>
              <span className="text-xs font-semibold text-emerald-400">Health: {p.health_score}%</span>
            </div>
            <div className="font-bold text-white mt-2 text-sm">{p.name}</div>
            <div className="text-xs text-slate-400 mt-1 flex items-center justify-between">
              <span>Status: {p.status}</span>
              {!hideFinance && p.budget_allocated != null && (
                <span className="text-emerald-300 font-semibold">
                  ${Number(p.budget_allocated).toLocaleString()}
                </span>
              )}
            </div>
          </button>
        ))}
      </div>

      {msg && (
        <div className="p-3 rounded-xl bg-sky-500/15 border border-sky-400/30 text-sky-200 text-xs flex justify-between items-center">
          <span>{msg}</span>
          <button type="button" onClick={() => setMsg("")} className="underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Kanban Controls */}
      <div className="glass-panel rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-white">Sprint Kanban Pipeline</h3>
            <p className="text-xs text-slate-400">
              {loading ? "Syncing tasks..." : `${tasks.length} tasks in active sprint`}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={refreshProjectMetrics}
              className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs text-slate-200 flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Refresh Metrics
            </button>
            <button
              type="button"
              onClick={() => setShowNewTask((v) => !v)}
              className="px-3 py-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" /> New Task
            </button>
          </div>
        </div>

        {showNewTask && (
          <form onSubmit={createTask} className="p-4 rounded-xl bg-slate-950/70 border border-white/10 grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              type="text"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Task title (FR-25)..."
              required
              className="md:col-span-2 bg-slate-900 border border-white/15 rounded-lg px-3 py-2 text-xs text-white"
            />
            <select
              value={newPriority}
              onChange={(e) => setNewPriority(e.target.value)}
              className="bg-slate-900 border border-white/15 rounded-lg px-3 py-2 text-xs text-white"
            >
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
            <div className="flex gap-2">
              <input
                type="number"
                value={newHours}
                onChange={(e) => setNewHours(e.target.value)}
                min="1"
                max="40"
                className="w-20 bg-slate-900 border border-white/15 rounded-lg px-2 py-2 text-xs text-white"
              />
              <button
                type="submit"
                className="flex-1 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs"
              >
                Create
              </button>
            </div>
          </form>
        )}

        {/* Kanban Columns */}
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
          {KANBAN_COLS.map((col, colIdx) => {
            const colTasks = tasks.filter((t) => t.status === col.id);
            const nextCol = KANBAN_COLS[colIdx + 1];
            return (
              <div key={col.id} className="rounded-xl bg-slate-950/50 border border-white/10 p-3 space-y-3">
                <div className="flex items-center justify-between">
                  <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${col.badge}`}>
                    {col.label}
                  </span>
                  <span className="text-xs text-slate-400">{colTasks.length}</span>
                </div>
                <div className="space-y-2.5">
                  {colTasks.map((t) => (
                    <div key={t.task_id} className="p-3 rounded-xl bg-slate-900/80 border border-white/10 space-y-2">
                      <div className="flex items-center justify-between text-[11px]">
                        <span className="font-mono text-sky-400">TSK-{t.task_id}</span>
                        <span className="uppercase font-semibold text-amber-300">{t.priority}</span>
                      </div>
                      <div className="text-xs font-semibold text-white">{t.title}</div>
                      <div className="flex items-center justify-between text-[11px] text-slate-400">
                        <span>{t.estimated_hours}h est</span>
                        {nextCol && (
                          <button
                            type="button"
                            onClick={() => moveTaskStatus(t.task_id, nextCol.id)}
                            className="flex items-center gap-1 text-sky-400 hover:text-sky-300 font-medium"
                          >
                            Move <ArrowRightCircle className="w-3 h-3" />
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                  {colTasks.length === 0 && (
                    <div className="text-[11px] text-slate-500 text-center py-4">Empty</div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

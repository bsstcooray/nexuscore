"use client";

import { useEffect, useState } from "react";
import {
  LayoutDashboard,
  FolderKanban,
  Users,
  Bug,
  Clock,
  Sparkles,
  GitBranch,
  BarChart3,
  MonitorCheck,
  ShieldCheck,
  HardDriveDownload,
  Database,
  Search,
  Volume2,
  VolumeX,
  LogOut,
  Menu,
  X,
} from "lucide-react";
import { getStoredSession, saveStoredSession, soundFX } from "@/lib/api";
import type { ParticleTheme, UserRole, UserSession, ViewId } from "@/types/nexus";
import { ParticleBackground } from "@/components/ParticleBackground";
import { LoginView } from "@/components/LoginView";
import { OmniSearchModal } from "@/components/OmniSearchModal";
import { GeminiAssistantWidget } from "@/components/GeminiAssistantWidget";
import { OverviewView } from "@/components/views/OverviewView";
import { ProjectsView } from "@/components/views/ProjectsView";
import { ClientsView } from "@/components/views/ClientsView";
import { BugsView } from "@/components/views/BugsView";
import { TimeTrackingView } from "@/components/views/TimeTrackingView";
import { SmartAssignView } from "@/components/views/SmartAssignView";
import { GithubSyncView } from "@/components/views/GithubSyncView";
import { ReportsView } from "@/components/views/ReportsView";
import { TelemetryView } from "@/components/views/TelemetryView";
import { SecurityAuditView } from "@/components/views/SecurityAuditView";
import { BackupAdminView } from "@/components/views/BackupAdminView";
import { DatabaseView } from "@/components/views/DatabaseView";

interface NavItem {
  id: ViewId;
  label: string;
  section: "core" | "devops" | "db";
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
}

const NAV_ITEMS: NavItem[] = [
  { id: "view-overview", label: "Executive Overview", section: "core", icon: LayoutDashboard, badge: "Live" },
  { id: "view-projects", label: "Projects & Sprints", section: "core", icon: FolderKanban },
  { id: "view-clients", label: "Clients & CRM", section: "core", icon: Users },
  { id: "view-bugs", label: "Defect & Bug Tracker", section: "core", icon: Bug },
  { id: "view-time-tracking", label: "Timesheets & Capacity", section: "core", icon: Clock },
  { id: "view-smart-assign", label: "Smart Assignee", section: "core", icon: Sparkles, badge: "ACID" },
  { id: "view-github-sync", label: "GitHub Staging", section: "devops", icon: GitBranch },
  { id: "view-reports", label: "BI Reports & MVs", section: "devops", icon: BarChart3 },
  { id: "view-telemetry", label: "Work Telemetry", section: "devops", icon: MonitorCheck, badge: "PDPA" },
  { id: "view-security-audit", label: "Security & Audit", section: "db", icon: ShieldCheck },
  { id: "view-backup-admin", label: "Backup & PITR", section: "db", icon: HardDriveDownload },
  { id: "view-database", label: "Schema & 27 Entities", section: "db", icon: Database },
];

function isTabVisibleForRole(tabId: ViewId, role: UserRole): boolean {
  if (role === "client") {
    return !["view-telemetry", "view-security-audit", "view-database", "view-backup-admin", "view-time-tracking"].includes(tabId);
  }
  if (role === "developer_qa") {
    return tabId !== "view-backup-admin";
  }
  if (role === "project_manager") {
    return tabId !== "view-backup-admin";
  }
  return true;
}

function defaultViewForRole(role: UserRole): ViewId {
  if (role === "client" || role === "project_manager") return "view-projects";
  if (role === "developer_qa") return "view-bugs";
  return "view-overview";
}

export default function HomePage() {
  const [session, setSession] = useState<UserSession | null>(null);
  const [hydrated, setHydrated] = useState(false);
  const [theme, setTheme] = useState<ParticleTheme>("mesh");
  const [activeView, setActiveView] = useState<ViewId>("view-overview");
  const [searchOpen, setSearchOpen] = useState(false);
  const [muted, setMuted] = useState(false);
  const [mobileMenu, setMobileMenu] = useState(false);

  useEffect(() => {
    const stored = getStoredSession();
    if (stored) {
      setSession(stored);
      setActiveView(defaultViewForRole(stored.role));
    }
    setHydrated(true);
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  function handleLoginSuccess(user: UserSession) {
    setSession(user);
    setActiveView(defaultViewForRole(user.role));
  }

  function handleLogout() {
    soundFX.playClick();
    saveStoredSession(null);
    setSession(null);
  }

  if (!hydrated) {
    return <div className="min-h-screen bg-[#060913]" />;
  }

  if (!session) {
    return (
      <>
        <ParticleBackground theme={theme} />
        <LoginView
          theme={theme}
          onThemeChange={setTheme}
          onLoginSuccess={handleLoginSuccess}
        />
        <GeminiAssistantWidget />
      </>
    );
  }

  const visibleTabs = NAV_ITEMS.filter((item) => isTabVisibleForRole(item.id, session.role));
  const activeNav = NAV_ITEMS.find((n) => n.id === activeView);

  return (
    <>
      <ParticleBackground theme={theme} />
      <div className="relative z-10 min-h-screen flex">

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 glass-panel border-r border-white/10 flex flex-col transition-transform lg:static lg:translate-x-0 ${
          mobileMenu ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="p-5 border-b border-white/10 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-sky-500 to-blue-600 flex items-center justify-center">
              <Sparkles className="w-4 h-4 text-white" />
            </div>
            <div>
              <div className="font-bold text-sm text-white">NexusCore</div>
              <div className="text-[10px] text-slate-400">Next.js • TypeScript • Tailwind</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileMenu(false)}
            className="lg:hidden text-slate-400 hover:text-white"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-5">
          {(
            [
              { key: "core", title: "Core Operations" },
              { key: "devops", title: "DevOps & BI" },
              { key: "db", title: "Database & Security" },
            ] as const
          ).map((sec) => {
            const items = visibleTabs.filter((t) => t.section === sec.key);
            if (items.length === 0) return null;
            return (
              <div key={sec.key} className="space-y-1">
                <div className="px-3 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  {sec.title}
                </div>
                {items.map((item) => {
                  const Icon = item.icon;
                  const active = activeView === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        soundFX.playClick();
                        setActiveView(item.id);
                        setMobileMenu(false);
                      }}
                      className={`w-full flex items-center justify-between px-3 py-2 rounded-xl text-xs font-medium transition ${
                        active
                          ? "bg-sky-500/20 text-sky-300 border border-sky-400/40"
                          : "text-slate-300 hover:bg-white/5 hover:text-white border border-transparent"
                      }`}
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon className="w-4 h-4 shrink-0" />
                        <span>{item.label}</span>
                      </span>
                      {item.badge && (
                        <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-sky-500/20 text-sky-300">
                          {item.badge}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </nav>

        <div className="p-3 border-t border-white/10">
          <div className="p-3 rounded-xl bg-slate-950/60 border border-white/10 text-[11px] space-y-1">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-emerald-400 font-semibold">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                PostgreSQL 16+
              </span>
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300">
                WAL ACTIVE
              </span>
            </div>
            <div className="text-slate-400 flex justify-between">
              <span>Hit Ratio: 99.4%</span>
              <span>P99: 1.4ms</span>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Header */}
        <header className="glass-panel border-b border-white/10 px-4 lg:px-6 py-3 flex flex-wrap items-center justify-between gap-3 sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenu(true)}
              className="lg:hidden p-2 rounded-xl bg-white/5 text-slate-300"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div>
              <h1 className="text-base font-bold text-white">{activeNav?.label || "NexusCore"}</h1>
              <p className="text-[11px] text-slate-400">
                HelaNexus Software Solutions • CS304.3 Database-Centric Platform
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Particle Theme Switcher */}
            <div className="hidden md:flex items-center gap-1 bg-slate-950/50 p-1 rounded-xl border border-white/10">
              {(["mesh", "nasa", "snow"] as ParticleTheme[]).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => {
                    soundFX.playClick();
                    setTheme(t);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition ${
                    theme === t ? "bg-sky-500/25 text-sky-300" : "text-slate-400 hover:text-white"
                  }`}
                >
                  {t === "mesh" ? "⚡ Mesh" : t === "nasa" ? "🌌 NASA" : "🎄 Snow"}
                </button>
              ))}
            </div>

            {/* Omni-Search Trigger */}
            <button
              type="button"
              onClick={() => {
                soundFX.playClick();
                setSearchOpen(true);
              }}
              className="px-3 py-1.5 rounded-xl bg-slate-950/60 border border-sky-400/30 text-sky-300 text-xs flex items-center gap-2 hover:bg-sky-500/10"
            >
              <Search className="w-3.5 h-3.5" />
              <span>Search (Ctrl+K)</span>
            </button>

            {/* Sound Mute Toggle */}
            <button
              type="button"
              onClick={() => setMuted(soundFX.toggleMute())}
              className="p-2 rounded-xl bg-white/5 border border-white/10 text-slate-300 hover:text-white"
              title="Toggle Web Audio SFX"
            >
              {muted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
            </button>

            {/* User & Logout */}
            <div className="flex items-center gap-2 pl-2 border-l border-white/10">
              <div className="text-right hidden sm:block">
                <div className="text-xs font-semibold text-white">{session.full_name}</div>
                <div className="text-[10px] text-sky-400 uppercase font-mono">{session.role}</div>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                className="p-2 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-400/30 text-rose-300"
                title="Logout"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          </div>
        </header>

        {/* Active View Panel */}
        <main className="flex-1 p-4 lg:p-6 max-w-7xl w-full mx-auto">
          {activeView === "view-overview" && <OverviewView />}
          {activeView === "view-projects" && <ProjectsView role={session.role} />}
          {activeView === "view-clients" && <ClientsView role={session.role} />}
          {activeView === "view-bugs" && <BugsView />}
          {activeView === "view-time-tracking" && <TimeTrackingView />}
          {activeView === "view-smart-assign" && <SmartAssignView />}
          {activeView === "view-github-sync" && <GithubSyncView />}
          {activeView === "view-reports" && <ReportsView />}
          {activeView === "view-telemetry" && <TelemetryView />}
          {activeView === "view-security-audit" && <SecurityAuditView />}
          {activeView === "view-backup-admin" && <BackupAdminView />}
          {activeView === "view-database" && <DatabaseView />}
        </main>
      </div>

      <OmniSearchModal
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        onNavigate={(v) => setActiveView(v)}
      />
      <GeminiAssistantWidget />
      </div>
    </>
  );
}

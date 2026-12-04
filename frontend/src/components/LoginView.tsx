"use client";

import { useState } from "react";
import { Eye, EyeOff, Lock, ShieldCheck, User, Sparkles } from "lucide-react";
import { apiFetch, saveStoredSession, soundFX } from "@/lib/api";
import type { ParticleTheme, UserSession } from "@/types/nexus";

interface LoginViewProps {
  theme: ParticleTheme;
  onThemeChange: (t: ParticleTheme) => void;
  onLoginSuccess: (session: UserSession) => void;
}

const DEMO_ACCOUNTS = [
  { label: "CEO / Admin", username: "kavindu", badge: "Full Access" },
  { label: "Project Manager", username: "dilshan", badge: "Sprint & Assign" },
  { label: "Developer / QA", username: "bimsari", badge: "FR-05 Redacted" },
  { label: "Client Partner", username: "client", badge: "Portal View" },
];

export function LoginView({ theme, onThemeChange, onLoginSuccess }: LoginViewProps) {
  const [username, setUsername] = useState("kavindu");
  const [password, setPassword] = useState("Password123!");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const data = await apiFetch<UserSession>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username: username.trim(), password }),
      });
      saveStoredSession(data);
      soundFX.playSuccess();
      onLoginSuccess(data);
    } catch (err) {
      soundFX.playWarning();
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="relative z-10 min-h-screen flex flex-col justify-between p-6">
      {/* Top Bar */}
      <header className="flex flex-wrap items-center justify-between gap-4 max-w-7xl w-full mx-auto">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-sky-500 to-blue-600 flex items-center justify-center shadow-lg shadow-sky-500/25">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="font-bold text-lg tracking-tight text-white">NexusCore</div>
            <div className="text-xs text-slate-400">HelaNexus Software Solutions</div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {(["mesh", "nasa", "snow"] as ParticleTheme[]).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => {
                soundFX.playClick();
                onThemeChange(t);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
                theme === t
                  ? "bg-sky-500/20 border-sky-400/50 text-sky-300"
                  : "bg-slate-900/60 border-white/10 text-slate-400 hover:text-white"
              }`}
            >
              {t === "mesh" ? "⚡ Tech Mesh" : t === "nasa" ? "🌌 NASA Nebula" : "🎄 Snow"}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-medium">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
          PostgreSQL 16+ • Argon2id • RFC 7519 JWT
        </div>
      </header>

      {/* Center Card */}
      <main className="flex-1 flex items-center justify-center py-8">
        <div className="glass-panel rounded-2xl p-8 w-full max-w-md space-y-6">
          <div className="text-center space-y-2">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-sky-500/10 border border-sky-400/30 text-sky-300 text-xs font-semibold">
              <ShieldCheck className="w-3.5 h-3.5" />
              CS304.3 Database-Centric Platform
            </div>
            <h1 className="text-2xl font-bold text-white tracking-tight">Sign in to NexusCore</h1>
            <p className="text-xs text-slate-400">
              Select a role preset or enter your Argon2id-verified credentials
            </p>
          </div>

          {/* Quick Role Fill Pills */}
          <div className="grid grid-cols-2 gap-2">
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.username}
                type="button"
                onClick={() => {
                  soundFX.playClick();
                  setUsername(acc.username);
                  setPassword("Password123!");
                }}
                className={`p-2.5 rounded-xl border text-left transition ${
                  username === acc.username
                    ? "bg-sky-500/15 border-sky-400/50 text-white"
                    : "bg-slate-900/50 border-white/10 text-slate-300 hover:border-white/25"
                }`}
              >
                <div className="text-xs font-semibold">{acc.label}</div>
                <div className="text-[11px] text-sky-400 font-mono">{acc.username} • {acc.badge}</div>
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">Username</label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                  className="w-full bg-slate-950/70 border border-white/15 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white focus:outline-none focus:border-sky-400"
                  placeholder="kavindu, dilshan, bimsari, client"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                <input
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  className="w-full bg-slate-950/70 border border-white/15 rounded-xl pl-10 pr-10 py-2.5 text-sm text-white focus:outline-none focus:border-sky-400"
                  placeholder="Password123!"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-3 top-2.5 text-slate-400 hover:text-white"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            {error && (
              <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-300 text-xs">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 hover:from-sky-400 hover:to-blue-500 text-white font-semibold text-sm shadow-lg shadow-sky-500/25 transition disabled:opacity-50"
            >
              {loading ? "Verifying Argon2id & Issuing JWT..." : "Authenticate & Enter Workspace"}
            </button>
          </form>
        </div>
      </main>

      <footer className="text-center text-xs text-slate-500">
        Group AC • Next.js 16 + TypeScript + Tailwind CSS • FastAPI + PostgreSQL 16+
      </footer>
    </div>
  );
}

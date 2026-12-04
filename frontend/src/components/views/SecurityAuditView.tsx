"use client";

import { useEffect, useState } from "react";
import { ShieldCheck, ShieldAlert, Zap } from "lucide-react";
import { apiFetch, soundFX } from "@/lib/api";
import type { AuditLogRecord } from "@/types/nexus";

interface VerifyResponse {
  status: string;
  is_chain_healthy: boolean;
  total_records: number;
  valid_records: number;
  tampered_records: number;
  message: string;
  verification_engine?: string;
}

export function SecurityAuditView() {
  const [logs, setLogs] = useState<AuditLogRecord[]>([]);
  const [verify, setVerify] = useState<VerifyResponse | null>(null);

  async function loadAll() {
    try {
      const [lData, vData] = await Promise.all([
        apiFetch<AuditLogRecord[]>("/api/audit/logs"),
        apiFetch<VerifyResponse>("/api/audit/verify-chain"),
      ]);
      setLogs(lData);
      setVerify(vData);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function verifyChain() {
    soundFX.playClick();
    try {
      const v = await apiFetch<VerifyResponse>("/api/audit/verify-chain");
      setVerify(v);
      if (v.is_chain_healthy) soundFX.playSuccess();
      else soundFX.playWarning();
    } catch {
      soundFX.playWarning();
    }
  }

  async function simulateTamper() {
    soundFX.playWarning();
    try {
      await apiFetch("/api/audit/simulate-tamper", {
        method: "POST",
        body: JSON.stringify({ audit_id: logs[0]?.audit_id || 1 }),
      });
      await loadAll();
    } catch {
      // ignore
    }
  }

  return (
    <div className="space-y-5">
      <div className="glass-panel rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              {verify?.is_chain_healthy !== false ? (
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
              ) : (
                <ShieldAlert className="w-4 h-4 text-rose-400" />
              )}
              Cryptographic Hash-Chained Audit Ledger (FR-61..FR-67)
            </h3>
            <p className="text-xs text-slate-400">
              Append-only SHA-256 chain computed in PostgreSQL trigger with pg_advisory_xact_lock
            </p>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={simulateTamper}
              className="px-3 py-1.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-400/40 text-rose-300 text-xs font-semibold flex items-center gap-1"
            >
              <Zap className="w-3.5 h-3.5" /> Simulate Tamper
            </button>
            <button
              type="button"
              onClick={verifyChain}
              className="px-3.5 py-1.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold"
            >
              Verify Hash Integrity
            </button>
          </div>
        </div>

        {verify && (
          <div
            className={`p-3.5 rounded-xl border text-xs flex flex-wrap items-center justify-between gap-2 ${
              verify.is_chain_healthy
                ? "bg-emerald-500/10 border-emerald-400/40 text-emerald-200"
                : "bg-rose-500/15 border-rose-400/50 text-rose-200"
            }`}
          >
            <div>
              <strong>{verify.message}</strong>{" "}
              <span className="text-slate-400">({verify.verification_engine})</span>
            </div>
            <div className="font-mono">
              Total: {verify.total_records} | Valid: {verify.valid_records} | Tampered: {verify.tampered_records}
            </div>
          </div>
        )}

        <div className="space-y-2.5 max-h-96 overflow-y-auto">
          {logs.map((a) => (
            <div key={a.audit_id} className="p-3 rounded-xl bg-slate-950/60 border border-white/10 text-xs space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-bold text-sky-400">
                  Block #{a.audit_id} • {a.table_name} ({a.action})
                </span>
                <span className="text-slate-400">Actor: {a.changed_by}</span>
              </div>
              <div className="font-mono text-[11px] text-slate-400 truncate">
                prev: {a.prev_hash}
              </div>
              <div className="font-mono text-[11px] text-emerald-400 truncate">
                curr: {a.current_hash}
              </div>
            </div>
          ))}
          {logs.length === 0 && (
            <div className="text-center text-xs text-slate-400 py-8">
              Ledger is currently at genesis state (0 blocks). Perform a write operation to append a block.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

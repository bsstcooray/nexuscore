"use client";

import { useEffect, useState } from "react";
import { Plus, Search, GitMerge, AlertTriangle, X } from "lucide-react";
import { apiFetch, soundFX } from "@/lib/api";
import type { ClientRecord, DuplicateClientPair, UserRole } from "@/types/nexus";

export function ClientsView({ role }: { role: UserRole }) {
  const [clients, setClients] = useState<ClientRecord[]>([]);
  const [filter, setFilter] = useState("");
  const [duplicates, setDuplicates] = useState<DuplicateClientPair[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [showMerge, setShowMerge] = useState(false);
  const [primaryId, setPrimaryId] = useState<number>(1);
  const [dupId, setDupId] = useState<number>(2);
  const [msg, setMsg] = useState("");

  // Add client form
  const [companyName, setCompanyName] = useState("");
  const [code, setCode] = useState("");
  const [industry, setIndustry] = useState("Healthcare");
  const [email, setEmail] = useState("");
  const [tier, setTier] = useState("enterprise");
  const [budget, setBudget] = useState("100000");

  async function loadClients() {
    try {
      const data = await apiFetch<{ clients: ClientRecord[] }>("/api/clients");
      const list = data.clients || [];
      setClients(list);
      if (list.length >= 2) {
        setPrimaryId(list[0].client_id);
        setDupId(list[1].client_id);
      }
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed to load clients");
    }
  }

  useEffect(() => {
    loadClients();
  }, []);

  async function detectDuplicates() {
    soundFX.playClick();
    try {
      const data = await apiFetch<{ potential_duplicates: DuplicateClientPair[] }>(
        "/api/clients/duplicates/detect"
      );
      const dups = data.potential_duplicates || [];
      setDuplicates(dups);
      if (dups.length === 0) {
        setMsg("Zero duplicate clients detected via pg_trgm fuzzy matching.");
      } else {
        soundFX.playWarning();
      }
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Duplicate detection failed");
    }
  }

  async function handleAddClient(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/api/clients", {
        method: "POST",
        body: JSON.stringify({
          company_name: companyName.trim(),
          code: code.trim().toUpperCase(),
          industry: industry.trim(),
          contact_email: email.trim(),
          billing_tier: tier,
          contract_budget: parseFloat(budget) || 0,
        }),
      });
      soundFX.playSuccess();
      setShowAdd(false);
      setCompanyName("");
      setCode("");
      setEmail("");
      await loadClients();
    } catch (err) {
      soundFX.playWarning();
      setMsg(err instanceof Error ? err.message : "Failed to create client");
    }
  }

  async function handleMerge(e: React.FormEvent) {
    e.preventDefault();
    if (primaryId === dupId) {
      setMsg("Please choose two different clients to merge.");
      return;
    }
    try {
      await apiFetch("/api/clients/merge", {
        method: "POST",
        body: JSON.stringify({ primary_client_id: primaryId, duplicate_client_id: dupId }),
      });
      soundFX.playSuccess();
      setShowMerge(false);
      setDuplicates([]);
      setMsg("Relational client merge completed via sp_merge_duplicate_clients.");
      await loadClients();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Merge failed");
    }
  }

  const isRedacted = role === "developer_qa";
  const filtered = clients.filter((c) => {
    const cname = (c.company_name || c.name || "").toLowerCase();
    const ind = (c.industry || "").toLowerCase();
    const ctier = (c.billing_tier || c.tier || "").toLowerCase();
    const q = filter.toLowerCase();
    return cname.includes(q) || ind.includes(q) || ctier.includes(q);
  });

  return (
    <div className="space-y-5">
      <div className="glass-panel rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-white">Client Directory & CRM (FR-06..FR-12)</h3>
            <p className="text-xs text-slate-400">
              Trigram deduplication, interaction logging, and FR-05 billing redaction
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={detectDuplicates}
              className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs text-slate-200 flex items-center gap-1.5"
            >
              <Search className="w-3.5 h-3.5 text-amber-400" /> Trigram Deduplication
            </button>
            <button
              type="button"
              onClick={() => setShowAdd(true)}
              className="px-3 py-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" /> Add New Client
            </button>
          </div>
        </div>

        {msg && (
          <div className="p-3 rounded-xl bg-sky-500/15 border border-sky-400/30 text-sky-200 text-xs flex justify-between">
            <span>{msg}</span>
            <button type="button" onClick={() => setMsg("")} className="underline">Close</button>
          </div>
        )}

        {duplicates.length > 0 && (
          <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-400/40 flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-amber-200 space-y-1">
              <div className="font-bold flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4 text-amber-400" /> Potential Duplicates Detected
              </div>
              {duplicates.map((d, i) => (
                <div key={i}>
                  • <strong>{d.client_1_name}</strong> vs <strong>{d.client_2_name}</strong> (
                  {(d.similarity_score * 100).toFixed(1)}% match)
                </div>
              ))}
            </div>
            <button
              type="button"
              onClick={() => setShowMerge(true)}
              className="px-3 py-1.5 rounded-xl bg-amber-500/20 border border-amber-400/50 text-amber-300 text-xs font-semibold flex items-center gap-1.5"
            >
              <GitMerge className="w-3.5 h-3.5" /> Merge Records
            </button>
          </div>
        )}

        <div className="flex items-center justify-between gap-4">
          <input
            type="text"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter clients by name, industry, or SLA tier..."
            className="w-full max-w-sm bg-slate-950/60 border border-white/10 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-sky-400"
          />
          <span className="text-xs text-slate-400">
            Total: <strong className="text-sky-400">{filtered.length}</strong>
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-slate-400 border-b border-white/10">
              <tr>
                <th className="py-2.5 pr-3">Code</th>
                <th className="py-2.5 pr-3">Company Name</th>
                <th className="py-2.5 pr-3">Industry</th>
                <th className="py-2.5 pr-3">SLA Tier</th>
                <th className="py-2.5 pr-3">Email</th>
                <th className="py-2.5 pr-3">Contract Budget</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {filtered.map((c) => {
                const displayName = c.company_name || c.name || `Client #${c.client_id}`;
                const displayTier = c.billing_tier || c.tier || "standard";
                return (
                  <tr key={c.client_id} className="hover:bg-white/[0.02]">
                    <td className="py-3 pr-3 font-mono text-sky-400">{c.code || `CLI-${c.client_id}`}</td>
                    <td className="py-3 pr-3 font-semibold text-white">{displayName}</td>
                    <td className="py-3 pr-3 text-slate-300">{c.industry || "Enterprise"}</td>
                    <td className="py-3 pr-3">
                      <span className="px-2 py-0.5 rounded bg-purple-500/20 text-purple-300 uppercase text-[10px] font-semibold">
                        {displayTier}
                      </span>
                    </td>
                    <td className="py-3 pr-3 text-slate-400">{c.contact_email || "—"}</td>
                    <td className="py-3 pr-3">
                      {isRedacted ? (
                        <span className="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 text-[10px] font-semibold">
                          [REDACTED FR-05]
                        </span>
                      ) : (
                        <span className="text-emerald-400 font-semibold">
                          {c.sla_response_hours ? `${c.sla_response_hours}h SLA` : `$${(c.contract_budget || 0).toLocaleString()}`}
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Client Modal */}
      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <form
            onSubmit={handleAddClient}
            className="glass-panel rounded-2xl p-6 w-full max-w-md space-y-4"
          >
            <div className="flex items-center justify-between">
              <h4 className="font-bold text-white text-sm">Add Enterprise Client</h4>
              <button type="button" onClick={() => setShowAdd(false)} className="text-slate-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <input
              type="text"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              placeholder="Company Name *"
              required
              className="w-full bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
            />
            <div className="grid grid-cols-2 gap-3">
              <input
                type="text"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="Code (e.g. ACME) *"
                required
                className="bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
              />
              <input
                type="text"
                value={industry}
                onChange={(e) => setIndustry(e.target.value)}
                placeholder="Industry"
                className="bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
              />
            </div>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Contact Email *"
              required
              className="w-full bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
            />
            <div className="grid grid-cols-2 gap-3">
              <select
                value={tier}
                onChange={(e) => setTier(e.target.value)}
                className="bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
              >
                <option value="enterprise">Enterprise</option>
                <option value="premium">Premium</option>
                <option value="standard">Standard</option>
              </select>
              <input
                type="number"
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                placeholder="Budget ($)"
                className="bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowAdd(false)} className="px-3 py-1.5 rounded-lg text-xs text-slate-300">
                Cancel
              </button>
              <button type="submit" className="px-4 py-1.5 rounded-lg bg-sky-500 text-white text-xs font-semibold">
                Save Client
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Merge Modal */}
      {showMerge && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <form onSubmit={handleMerge} className="glass-panel rounded-2xl p-6 w-full max-w-md space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="font-bold text-white text-sm">Merge Duplicate Clients</h4>
              <button type="button" onClick={() => setShowMerge(false)} className="text-slate-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Primary Surviving Client</label>
              <select
                value={primaryId}
                onChange={(e) => setPrimaryId(Number(e.target.value))}
                className="w-full bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
              >
                {clients.map((c) => (
                  <option key={c.client_id} value={c.client_id}>{c.company_name || c.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Duplicate Target (Merged & Removed)</label>
              <select
                value={dupId}
                onChange={(e) => setDupId(Number(e.target.value))}
                className="w-full bg-slate-950/70 border border-white/15 rounded-xl px-3 py-2 text-xs text-white"
              >
                {clients.map((c) => (
                  <option key={c.client_id} value={c.client_id}>{c.company_name || c.name}</option>
                ))}
              </select>
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowMerge(false)} className="px-3 py-1.5 rounded-lg text-xs text-slate-300">
                Cancel
              </button>
              <button type="submit" className="px-4 py-1.5 rounded-lg bg-amber-500 text-slate-950 text-xs font-bold">
                Execute Atomic Merge
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

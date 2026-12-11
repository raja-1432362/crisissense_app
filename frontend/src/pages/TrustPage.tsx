import { Play, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { PageShell } from '../components/PageShell';
import { StaffLoginCard } from '../components/StaffLoginCard';
import { apiFetch, getAuth } from '../lib/api';

interface QualitySummary {
  efficiency: Record<string, number | null>;
  security: { audit_chain: { ok: boolean; checked: number }; media_pending_scan: number; demo_mode: boolean; default_secret_in_use: boolean };
  google_services: { gemini_configured: boolean; model: string | null };
  testing: { last_simulation: Record<string, unknown> | null; last_simulation_at: string | null };
  release_gate: { checks: Record<string, boolean>; ready: boolean };
}

interface AuditItem {
  id: number;
  actor: string;
  action: string;
  entity_type: string;
  entity_id: string;
  reason: string | null;
  hash: string;
  at: string;
}

interface TrustEval {
  dataset: string;
  critical_recall: number;
  critical_precision: number;
  category_accuracy: number;
  confusion_matrix: Record<string, Record<string, number>>;
  per_language: Record<string, { total: number; exact: number }>;
  pii_leaks: number;
  injection_bypasses: number;
  unsafe_merges: number;
  p50_ms: number;
  p95_ms: number;
}

export default function TrustPage() {
  const [auth, setAuth] = useState(getAuth());
  const [quality, setQuality] = useState<QualitySummary | null>(null);
  const [audit, setAudit] = useState<{ items: AuditItem[]; chain: { ok: boolean; checked: number } } | null>(null);
  const [users, setUsers] = useState<{ username: string; role: string; scope_region: string | null; mfa_enrolled: boolean; active: boolean }[]>([]);
  const [trustEval, setTrustEval] = useState<TrustEval | null>(null);
  const [evalSplit, setEvalSplit] = useState<'heldout' | 'dev' | 'all'>('heldout');
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState('');

  const load = async (splitOverride?: 'heldout' | 'dev' | 'all') => {
    const activeSplit = splitOverride || evalSplit;
    setErr('');
    try {
      const [q, a, ev] = await Promise.all([
        apiFetch<QualitySummary>('/quality/summary'),
        apiFetch<{ items: AuditItem[]; chain: { ok: boolean; checked: number } }>('/audit-events?limit=50'),
        apiFetch<TrustEval>(`/trust/evaluate?split=${activeSplit}`),
      ]);
      setQuality(q);
      setAudit(a);
      setTrustEval(ev);
      if (auth.role === 'admin' || auth.role === 'auditor') {
        const u = await apiFetch<{ items: typeof users }>('/admin/users');
        setUsers(u.items);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Admin or Auditor role required to view Trust Center.');
    }
  };

  useEffect(() => {
    if (auth.token) load();
  }, [auth.token]);

  return (
    <PageShell
      tag="[ QUALITY_&_RELIABILITY_CENTER ]"
      title="Trust & Governance"
      subtitle="Release readiness gates, Disaster Scenario Simulator (synthetic), hash-chained audit trail, and access review."
    >
      {!auth.token ? (
        <StaffLoginCard onSuccess={() => setAuth(getAuth())} />
      ) : err ? (
        <div className="border border-white/20 p-6 font-manrope text-[13px] text-white/70">{err}</div>
      ) : (
        <div className="space-y-8">
          {quality && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div className="border border-[#AFDDFF]/50 p-6 bg-black">
                <div className="flex items-center justify-between mb-4">
                  <span className="font-manrope text-[#AFDDFF] text-[13px]">[ RELEASE_GATE ]</span>
                  <span className={`px-2 py-0.5 text-[11px] font-manrope ${quality.release_gate.ready ? 'bg-[#AFDDFF] text-black' : 'border border-white/30 text-white'}`}>
                    {quality.release_gate.ready ? 'READY' : 'BLOCKED'}
                  </span>
                </div>
                <ul className="space-y-1.5 font-manrope text-[12px]">
                  {Object.entries(quality.release_gate.checks).map(([k, v]) => (
                    <li key={k} className="flex justify-between border-b border-white/10 pb-1">
                      <span className="text-white/70">{k.replace(/_/g, ' ')}</span>
                      <span className={v ? 'text-[#AFDDFF]' : 'text-red-400'}>{v ? 'PASS' : 'FAIL'}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="border border-white/20 p-6 bg-black">
                <div className="flex items-center justify-between mb-4">
                  <span className="font-manrope text-[#AFDDFF] text-[13px]">[ DISASTER_SIMULATOR ]</span>
                  {auth.role === 'admin' && (
                    <button
                      type="button"
                      disabled={running}
                      onClick={async () => {
                        setRunning(true);
                        try {
                          await apiFetch('/simulation/run', { method: 'POST' });
                          await load();
                        } finally {
                          setRunning(false);
                        }
                      }}
                      className="bg-[#AFDDFF] text-black px-3 py-1 text-[12px] flex items-center gap-1"
                    >
                      <Play className="w-3 h-3" /> {running ? 'Running…' : 'Run'}
                    </button>
                  )}
                </div>
                {quality.testing.last_simulation ? (
                  <ul className="space-y-1.5 font-manrope text-[12px]">
                    {Object.entries(quality.testing.last_simulation).map(([k, v]) => (
                      <li key={k} className="flex justify-between gap-2 border-b border-white/10 pb-1">
                        <span className="text-white/60">{k}</span>
                        <span className="text-white text-right">{String(v)}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="font-manrope text-[12px] text-white/50">No simulation run recorded yet.</p>
                )}
              </div>

              <div className="border border-white/20 p-6 bg-black">
                <span className="font-manrope text-[#AFDDFF] text-[13px] block mb-4">[ SECURITY_&_AI ]</span>
                <ul className="space-y-1.5 font-manrope text-[12px]">
                  <li className="flex justify-between border-b border-white/10 pb-1">
                    <span className="text-white/60">Audit chain</span>
                    <span className="text-[#AFDDFF]">{quality.security.audit_chain.ok ? `INTACT (${quality.security.audit_chain.checked})` : 'BROKEN'}</span>
                  </li>
                  <li className="flex justify-between border-b border-white/10 pb-1">
                    <span className="text-white/60">Gemini API</span>
                    <span>{quality.google_services.gemini_configured ? quality.google_services.model : 'Rules fallback'}</span>
                  </li>
                  <li className="flex justify-between border-b border-white/10 pb-1">
                    <span className="text-white/60">Avg persist ms</span>
                    <span>{quality.efficiency.avg_persist_ms ?? 'n/a'}</span>
                  </li>
                  <li className="flex justify-between border-b border-white/10 pb-1">
                    <span className="text-white/60">Reports total</span>
                    <span>{quality.efficiency.reports_total ?? 0}</span>
                  </li>
                </ul>
              </div>
            </div>
          )}

          {trustEval && (
            <div className="border border-white/20 p-6 bg-black space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-manrope text-[#AFDDFF] text-[13px]">[ MULTILINGUAL_CONFUSION_MATRIX // {trustEval.dataset} ]</span>
                <div className="flex flex-wrap gap-1.5">
                  {([
                    { id: 'heldout', label: 'Held-Out (54)' },
                    { id: 'dev', label: 'Dev (50)' },
                    { id: 'all', label: 'All (104)' },
                  ] as const).map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => {
                        setEvalSplit(s.id);
                        load(s.id);
                      }}
                      className={`px-3 py-1 text-[11px] border ${
                        evalSplit === s.id
                          ? 'bg-[#AFDDFF] text-black border-[#AFDDFF]'
                          : 'border-white/25 text-white/70 hover:border-[#AFDDFF]'
                      }`}
                    >
                      {s.label}
                    </button>
                  ))}
                  <button
                    type="button"
                    onClick={() => load()}
                    className="border border-[#AFDDFF] text-[#AFDDFF] px-3 py-1 text-[11px] uppercase hover:bg-[#AFDDFF] hover:text-black transition-colors"
                  >
                    Re-run Eval
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
                <div className="border border-white/15 p-3">
                  <span className="text-[11px] text-white/50 block">Critical Recall</span>
                  <strong className="text-[20px] text-[#AFDDFF]">{(trustEval.critical_recall * 100).toFixed(1)}%</strong>
                </div>
                <div className="border border-white/15 p-3">
                  <span className="text-[11px] text-white/50 block">Critical Precision</span>
                  <strong className="text-[20px] text-[#AFDDFF]">{(trustEval.critical_precision * 100).toFixed(1)}%</strong>
                </div>
                <div className="border border-white/15 p-3">
                  <span className="text-[11px] text-white/50 block">Category Acc</span>
                  <strong className="text-[20px] text-white">{(trustEval.category_accuracy * 100).toFixed(1)}%</strong>
                </div>
                <div className="border border-white/15 p-3">
                  <span className="text-[11px] text-white/50 block">PII Leaks</span>
                  <strong className="text-[20px] text-[#AFDDFF]">{trustEval.pii_leaks}</strong>
                </div>
                <div className="border border-white/15 p-3">
                  <span className="text-[11px] text-white/50 block">Injection Guard</span>
                  <strong className="text-[20px] text-[#AFDDFF]">{trustEval.injection_bypasses === 0 ? '100%' : 'FAIL'}</strong>
                </div>
                <div className="border border-white/15 p-3">
                  <span className="text-[11px] text-white/50 block">p95 Latency</span>
                  <strong className="text-[20px] text-white">{trustEval.p95_ms} ms</strong>
                </div>
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="overflow-x-auto">
                  <table className="w-full text-left font-manrope text-[12px] border border-white/15">
                    <thead className="bg-white/[0.04] text-white/70">
                      <tr>
                        <th className="p-2">Expected \ Predicted</th>
                        <th className="p-2">critical</th>
                        <th className="p-2">high</th>
                        <th className="p-2">medium</th>
                        <th className="p-2">low</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(trustEval.confusion_matrix).map(([exp, row]) => (
                        <tr key={exp} className="border-t border-white/10">
                          <td className="p-2 text-[#AFDDFF]">{exp}</td>
                          {(['critical', 'high', 'medium', 'low'] as const).map((p) => (
                            <td key={p} className="p-2">{row[p]}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="space-y-2">
                  <span className="font-manrope text-[12px] text-white/70 block">Per-Language Exact Triage Accuracy</span>
                  {Object.entries(trustEval.per_language).map(([lg, st]) => (
                    <div key={lg} className="border border-white/15 p-2.5 flex justify-between font-manrope text-[12px]">
                      <span className="text-white">{lg}</span>
                      <span className="text-[#AFDDFF]">{st.exact} / {st.total}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {users.length > 0 && (
            <div className="border border-white/20 p-6 bg-black">
              <span className="font-manrope text-[#AFDDFF] text-[13px] block mb-3">[ ACCESS_REVIEW_REPORT ]</span>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {users.map((u) => (
                  <div key={u.username} className="border border-white/15 p-3 font-manrope text-[12px]">
                    <div className="text-white font-medium">{u.username}</div>
                    <div className="text-white/60">
                      role: {u.role} · scope: {u.scope_region || '*'} · MFA: {u.mfa_enrolled ? 'yes' : 'no'}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {audit && (
            <div className="border border-white/20 p-6 bg-black">
              <div className="flex items-center justify-between mb-4">
                <span className="font-manrope text-[#AFDDFF] text-[13px]">[ TAMPER_EVIDENT_AUDIT_LOG ]</span>
                <span className="font-manrope text-[12px] text-[#AFDDFF] flex items-center gap-1">
                  <ShieldCheck className="w-4 h-4" />
                  {audit.chain.ok ? `Hash chain verified (${audit.chain.checked} events)` : 'CHAIN BROKEN'}
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left font-manrope text-[12px] border border-white/15">
                  <thead className="bg-white/[0.04] text-white/70">
                    <tr>
                      <th className="p-2">#</th>
                      <th className="p-2">Actor</th>
                      <th className="p-2">Action</th>
                      <th className="p-2">Entity</th>
                      <th className="p-2">Reason</th>
                      <th className="p-2">Hash</th>
                    </tr>
                  </thead>
                  <tbody>
                    {audit.items.map((e) => (
                      <tr key={e.id} className="border-t border-white/10">
                        <td className="p-2">{e.id}</td>
                        <td className="p-2">{e.actor}</td>
                        <td className="p-2 text-[#AFDDFF]">{e.action}</td>
                        <td className="p-2">{e.entity_type} {e.entity_id.slice(0, 8)}</td>
                        <td className="p-2 text-white/60">{e.reason || '–'}</td>
                        <td className="p-2 font-mono text-white/40">{e.hash}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </PageShell>
  );
}

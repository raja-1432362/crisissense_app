import { CheckCircle2, CloudRain, FileText, LogOut, MessageSquare, Send, ShieldAlert } from 'lucide-react';
import { useEffect, useState } from 'react';
import { PageShell } from '../components/PageShell';
import { IncidentAssignments } from '../components/IncidentAssignments';
import { StaffLoginCard } from '../components/StaffLoginCard';
import { TeamsPanel } from '../components/TeamsPanel';
import { apiFetch, clearAuth, getAuth } from '../lib/api';
import type { Assignment } from '../lib/teams';

interface IncidentItem {
  id: string;
  report_id: string;
  category: string;
  priority: string;
  sla_window?: string;
  status: string;
  region: string | null;
  claimed_by: string | null;
  received_at: string;
  version: number;
  is_simulated: boolean;
  needs_human_verification: boolean;
  snippet: string;
  verification: string;
  location: { label: string | null; status: string; lat: number | null; lon: number | null } | null;
}

interface IncidentDetail extends IncidentItem {
  original_text: string | null;
  for_other: boolean;
  stages: Record<string, string>;
  persist_ms: number | null;
  extraction: Record<string, unknown> | null;
  locations: { role: string; label: string | null; status: string; method: string; precise: boolean; radius_m: number | null; confidence: number }[];
  priority_history: { proposed: string; final: string; rules: string[]; actor: string; reason: string | null; at: string }[];
  duplicates: { id: string; incident_id: string; score: number; status: string; rationale: { distance_m?: number; text_similarity?: number } }[];
  verification_runs: { status: string; operator_status: string | null; operator_reason: string | null; claims: unknown[]; findings: unknown[]; error: string | null }[];
  updates: { id: string; kind: string; text: string; at: string }[];
  pending_approvals: { id: string; action: string; proposed_value: string | null; requested_by: string; reason: string }[];
  timeline: { at: string; kind: string; actor: string; text: string }[];
  assignments?: Assignment[];
  allowed_next_statuses?: string[];
}

interface ApprovalItem {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string;
  requested_by: string;
  proposed_value: string | null;
  reason: string;
  status: string;
}

interface HandoverItem {
  id: string;
  shift: string;
  from_account: string;
  summary: string;
  open_critical_ids: string[];
  acknowledged_by: string | null;
}

export default function ControlPage() {
  const [auth, setAuthState] = useState(getAuth());
  const [tab, setTab] = useState<'queue' | 'analytics' | 'advisories' | 'evacuation' | 'copilot' | 'sms' | 'approvals' | 'handovers' | 'resources' | 'teams'>('queue');
  const [sim, setSim] = useState(false);
  const [priorityFilter, setPriorityFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [needsVerifyOnly, setNeedsVerifyOnly] = useState(false);
  const [replaySpeed, setReplaySpeed] = useState<1 | 2>(1);
  const [items, setItems] = useState<IncidentItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<IncidentDetail | null>(null);
  const [reason, setReason] = useState(() => sessionStorage.getItem('cs-unsaved-note') || '');
  const [newPr, setNewPr] = useState('high');
  const [newSt, setNewSt] = useState('triage');
  const [msg, setMsg] = useState('');
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [handovers, setHandovers] = useState<HandoverItem[]>([]);
  const [hoShift, setHoShift] = useState('Day-to-Night');
  const [hoSummary, setHoSummary] = useState('');
  const [resources, setResources] = useState<{ id: string; name: string; type: string; availability: string; capacity: number | null; source: string; stale: boolean }[]>([]);
  const [evacuations, setEvacuations] = useState<{ id: string; zone: string; pickup_point: string; destination_shelter: string; people_count: number | null; vulnerable_notes: string; transport_needed: string; status: string; approved_by: string | null }[]>([]);
  const [evacZone, setEvacZone] = useState('Coastal & Riverine Zone');
  const [evacPickup, setEvacPickup] = useState('');
  const [evacDest, setEvacDest] = useState('');
  const [evacCount, setEvacCount] = useState('');
  const [evacVuln, setEvacVuln] = useState('');
  const [resFilter, setResFilter] = useState<'all' | 'hospital' | 'shelter' | 'supply'>('all');
  const [nightSim, setNightSim] = useState<{ cursor: number; total: number; currentClockIst: string; phase: string; speed: number; playing: boolean; completed: boolean } | null>(null);
  const [weather, setWeather] = useState<{ label: string; temperature_c: number | null; wind_kmh: number | null; precipitation_mm: number | null; pressure_hpa?: number | null; flood_risk?: string; source: string } | null>(null);
  const [analytics, setAnalytics] = useState<{ total_live: number; by_priority: Record<string, number>; hourly: { hour: string; critical: number; high: number; medium: number; low: number; total: number }[] } | null>(null);
  const [chartMode, setChartMode] = useState<'line' | 'bars'>('line');
  const [advisories, setAdvisories] = useState<{ id: string; zone: string; severity: string; headline_en: string; instructions_en: string; headline_hi: string; headline_bn: string; active: boolean; published_by: string; created_at: string }[]>([]);
  const [advZone, setAdvZone] = useState('All-India Coastal & Riverine Zones');
  const [advSeverity, setAdvSeverity] = useState('orange');
  const [advHeadEn, setAdvHeadEn] = useState('');
  const [advInstEn, setAdvInstEn] = useState('');
  const [advHeadHi, setAdvHeadHi] = useState('');
  const [advHeadBn, setAdvHeadBn] = useState('');
  const [sitrep, setSitrep] = useState<string | null>(null);
  const [chatQ, setChatQ] = useState('');
  const [chatOpen, setChatOpen] = useState(false);
  const [chatHistory, setChatHistory] = useState<{ q: string; a: string; provider: string }[]>([]);
  const [smsSender, setSmsSender] = useState('+919876543210');
  const [smsBody, setSmsBody] = useState('');

  const refreshAuth = () => setAuthState(getAuth());

  const loadQueue = async () => {
    try {
      const q = new URLSearchParams({ simulated: String(sim) });
      if (priorityFilter) q.set('priority', priorityFilter);
      if (statusFilter) q.set('status', statusFilter);
      const res = await apiFetch<{ items: IncidentItem[] }>(`/incidents?${q}`);
      setItems(res.items);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Failed to load queue');
      refreshAuth();
    }
  };

  const openDetail = async (id: string) => {
    setSelectedId(id);
    setMsg('');
    try {
      const d = await apiFetch<IncidentDetail>(`/incidents/${id}`);
      setDetail(d);
      setNewPr(d.priority);
      setNewSt(d.allowed_next_statuses?.[0] ?? '');
    } catch (e) {
      setDetail(null);
      setMsg(e instanceof Error ? e.message : 'Cannot view incident');
    }
  };

  useEffect(() => {
    if (!auth.token) return;
    apiFetch<typeof weather>('/weather?lat=22.07&lon=88.07&label=Coastal%20IN').then(setWeather).catch(() => {});
    if (tab === 'queue') {
      loadQueue();
      apiFetch<typeof nightSim>('/simulate-night').then(setNightSim).catch(() => {});
      const id = setInterval(loadQueue, 6000);
      return () => clearInterval(id);
    }
    if (tab === 'analytics') apiFetch<typeof analytics>('/analytics/overview').then(setAnalytics).catch(() => {});
    if (tab === 'advisories') apiFetch<{ items: typeof advisories }>('/advisories').then((r) => setAdvisories(r.items)).catch(() => {});
    if (tab === 'evacuation') apiFetch<{ items: typeof evacuations }>('/evacuations').then((r) => setEvacuations(r.items)).catch(() => {});
    if (tab === 'approvals') apiFetch<{ items: ApprovalItem[] }>('/approvals?status=pending').then((r) => setApprovals(r.items)).catch(() => {});
    if (tab === 'handovers') apiFetch<{ items: HandoverItem[] }>('/handovers').then((r) => setHandovers(r.items)).catch(() => {});
    if (tab === 'resources') apiFetch<{ items: typeof resources }>('/resources').then((r) => setResources(r.items)).catch(() => {});
  }, [auth.token, tab, sim, priorityFilter, statusFilter]);

  const controlNight = async (action: string, steps = 1) => {
    const res = await apiFetch<typeof nightSim>('/simulate-night', {
      method: 'POST',
      body: JSON.stringify({ action, steps }),
    });
    setNightSim(res);
    setSim(true);
    await loadQueue();
  };

  const act = async (kind: string, value: string | null) => {
    if (!detail) return;
    if (reason.trim().length < 5) {
      setMsg('Enter a reason (min 5 characters).');
      return;
    }
    try {
      const res = await apiFetch<{ pending_approval?: boolean }>(`/incidents/${detail.id}/decisions`, {
        method: 'POST',
        body: JSON.stringify({ kind, value, reason, expected_version: detail.version }),
      });
      setReason('');
      sessionStorage.removeItem('cs-unsaved-note');
      setMsg(res.pending_approval ? 'Submitted for four-eyes supervisor approval.' : 'Decision recorded in audit log.');
      await loadQueue();
      await openDetail(detail.id);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Action failed');
    }
  };

  const canAct = auth.role === 'operator' || auth.role === 'supervisor';

  return (
    <PageShell
      tag="[ CONTROL_ROOM // HUMAN_TRIAGE ]"
      title="Incident Command"
      subtitle="Ranked incident queue, grounded location provenance, four-eyes approvals, and shift handovers."
      rightSlot={
        auth.token ? (
          <>
            <span className="font-manrope text-[13px] text-[#AFDDFF]">
              {auth.user} ({auth.role})
            </span>
            <button
              type="button"
              onClick={() => setChatOpen((v) => !v)}
              className="border border-[#AFDDFF] text-[#AFDDFF] px-3 py-1.5 font-manrope text-[12px] flex items-center gap-1.5 hover:bg-[#AFDDFF] hover:text-black transition-colors"
            >
              <MessageSquare className="w-3.5 h-3.5" />
              AI Chat
            </button>
            <button
              type="button"
              onClick={() => {
                apiFetch('/auth/logout', { method: 'POST' }).catch(() => {});
                clearAuth();
                refreshAuth();
              }}
              className="border border-white/25 px-3 py-1.5 font-manrope text-[12px] flex items-center gap-1.5 hover:border-[#AFDDFF]"
            >
              <LogOut className="w-3.5 h-3.5" />
              Sign out
            </button>
          </>
        ) : undefined
      }
    >
      {!auth.token ? (
        <StaffLoginCard onSuccess={refreshAuth} />
      ) : (
        <>
          {/* KPI Strip + Weather + SitRep */}
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 mb-6">
            <div className="border border-white/20 p-4 bg-black">
              <span className="font-manrope text-[11px] text-white/50 block">ACTIVE_QUEUE</span>
              <strong className="font-graphik text-[26px] text-white">{items.length}</strong>
            </div>
            <div className="border border-red-500/40 p-4 bg-black">
              <span className="font-manrope text-[11px] text-red-400 block">CRITICAL_SLA_15M</span>
              <strong className="font-graphik text-[26px] text-red-400">
                {items.filter((i) => i.priority === 'critical').length}
              </strong>
            </div>
            <div className="border border-white/20 p-4 bg-black">
              <span className="font-manrope text-[11px] text-white/50 block">NEEDS_VERIFY</span>
              <strong className="font-graphik text-[26px] text-[#AFDDFF]">
                {items.filter((i) => i.needs_human_verification).length}
              </strong>
            </div>
            <div className="border border-white/20 p-4 bg-black">
              <span className="font-manrope text-[11px] text-white/50 flex items-center gap-1">
                <CloudRain className="w-3.5 h-3.5 text-[#AFDDFF]" /> {weather?.label || 'WEATHER'}
              </span>
              <strong className="font-manrope text-[14px] text-white mt-1 block">
                {weather?.temperature_c != null
                  ? `${weather.temperature_c}°C · ${weather.wind_kmh} km/h · ${weather.flood_risk || 'Low Risk'}`
                  : weather?.source || 'loading...'}
              </strong>
              {weather?.pressure_hpa != null && (
                <span className="font-manrope text-[11px] text-white/50">
                  Rain: {weather.precipitation_mm ?? 0} mm · {weather.pressure_hpa} hPa
                </span>
              )}
            </div>
            <div className="border border-[#AFDDFF]/40 p-4 bg-black flex items-center justify-center">
              <button
                type="button"
                onClick={async () => {
                  const res = await apiFetch<{ text: string }>('/sitrep', { method: 'POST' });
                  setSitrep(res.text);
                }}
                className="w-full bg-[#AFDDFF] hover:bg-[#c8e8ff] text-black font-manrope text-[12px] uppercase py-2 px-3 flex items-center justify-center gap-1.5"
              >
                <FileText className="w-4 h-4" /> Generate SitRep
              </button>
            </div>
          </div>

          {sitrep && (
            <div className="border border-[#AFDDFF] bg-black p-5 mb-6 space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-manrope text-[#AFDDFF] text-[13px]">[ SITUATION_REPORT // BRIEFING ]</span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => navigator.clipboard?.writeText(sitrep)}
                    className="border border-[#AFDDFF] text-[#AFDDFF] px-2.5 py-1 text-[11px]"
                  >
                    Copy
                  </button>
                  <button type="button" onClick={() => setSitrep(null)} className="border border-white/25 px-2.5 py-1 text-[11px]">
                    Close
                  </button>
                </div>
              </div>
              <pre className="font-mono text-[12px] text-white/90 whitespace-pre-wrap leading-[18px]">{sitrep}</pre>
            </div>
          )}

          {/* Tabs */}
          <div className="flex flex-wrap gap-2 mb-6 border-b border-white/15 pb-4">
            {(['queue', 'analytics', 'advisories', 'evacuation', 'copilot', 'sms', 'approvals', 'handovers', 'resources', 'teams'] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setTab(t)}
                className={`px-4 py-2 font-manrope text-[13px] uppercase border transition-colors ${
                  tab === t
                    ? 'bg-[#AFDDFF] text-black border-[#AFDDFF]'
                    : 'bg-black text-white border-white/20 hover:border-[#AFDDFF]'
                }`}
              >
                {t}
              </button>
            ))}
          </div>

          {msg && (
            <div className="border border-[#AFDDFF] bg-[#AFDDFF]/10 px-4 py-2.5 mb-6 font-manrope text-[13px] flex flex-wrap items-center justify-between gap-3">
              <span>{msg}</span>
              {auth.role === 'admin' && msg.toLowerCase().includes('break-glass') && (
                <button
                  type="button"
                  onClick={async () => {
                    await apiFetch('/break-glass', {
                      method: 'POST',
                      body: JSON.stringify({ reason: 'Administrator emergency triage review', duration_hours: 1 }),
                    });
                    setMsg('Break-glass elevation active for 1 hour (audited).');
                    await loadQueue();
                    if (selectedId) await openDetail(selectedId);
                  }}
                  className="bg-[#AFDDFF] text-black px-3 py-1 text-[12px] uppercase"
                >
                  Activate Break-Glass (1h)
                </button>
              )}
            </div>
          )}

          {tab === 'queue' && (
            <div className="space-y-6">
              {nightSim && (
                <div className="border border-[#AFDDFF]/40 p-4 bg-black flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <span className="font-manrope text-[#AFDDFF] text-[12px]">
                      [ SIMULATE_NIGHT // {nightSim.currentClockIst} IST · {nightSim.phase} ({nightSim.cursor}/{nightSim.total}) ]
                    </span>
                    <div className="w-64 h-1.5 bg-white/10 mt-2">
                      <div className="h-full bg-[#AFDDFF] transition-all" style={{ width: `${(nightSim.cursor / nightSim.total) * 100}%` }} />
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" disabled={nightSim.completed} onClick={() => controlNight('step', replaySpeed)} className="border border-[#AFDDFF] text-[#AFDDFF] px-3 py-1.5 text-[12px] disabled:opacity-40">
                      Step +{replaySpeed}
                    </button>
                    <button
                      type="button"
                      onClick={() => setReplaySpeed((s) => (s === 1 ? 2 : 1))}
                      className="border border-white/25 px-3 py-1.5 text-[12px]"
                    >
                      {replaySpeed}x
                    </button>
                    <button type="button" disabled={nightSim.completed} onClick={() => controlNight('run-all')} className="bg-[#AFDDFF] text-black px-3 py-1.5 text-[12px] disabled:opacity-40">
                      Run Night (11 Events)
                    </button>
                    <button type="button" onClick={() => controlNight('reset')} className="border border-white/25 px-3 py-1.5 text-[12px]">
                      Reset
                    </button>
                    {auth.role === 'admin' && (
                      <button
                        type="button"
                        onClick={async () => {
                          await apiFetch('/admin/seed-demo', { method: 'POST' });
                          setSim(false);
                          await loadQueue();
                          setMsg('Loaded All-India demo incidents, resources, advisories & evacuation.');
                        }}
                        className="border border-[#AFDDFF] text-[#AFDDFF] px-3 py-1.5 text-[12px] hover:bg-[#AFDDFF] hover:text-black transition-colors"
                      >
                        Load Demo Data
                      </button>
                    )}
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Queue List */}
              <div className="lg:col-span-5 space-y-4">
                <div className="border border-white/20 p-4 space-y-3 bg-black">
                  <input
                    type="search"
                    placeholder="Search incidents by location, category, or text..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="w-full bg-black border border-white/25 px-3 py-2 text-[12px] font-manrope"
                  />
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setPriorityFilter('');
                        setNeedsVerifyOnly(false);
                      }}
                      className={`px-2.5 py-1 text-[11px] border ${!priorityFilter && !needsVerifyOnly ? 'bg-[#AFDDFF] text-black border-[#AFDDFF]' : 'border-white/20 text-white/70'}`}
                    >
                      All ({items.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => setNeedsVerifyOnly((v) => !v)}
                      className={`px-2.5 py-1 text-[11px] border ${needsVerifyOnly ? 'bg-[#AFDDFF] text-black border-[#AFDDFF]' : 'border-white/20 text-white/70'}`}
                    >
                      Needs Verify ({items.filter((x) => x.needs_human_verification).length})
                    </button>
                    {(['critical', 'high', 'medium', 'low'] as const).map((p) => (
                      <button
                        key={p}
                        type="button"
                        onClick={() => setPriorityFilter((cur) => (cur === p ? '' : p))}
                        className={`px-2.5 py-1 text-[11px] uppercase border ${priorityFilter === p ? 'bg-[#AFDDFF] text-black border-[#AFDDFF]' : 'border-white/20 text-white/70'}`}
                      >
                        {p}
                      </button>
                    ))}
                  </div>
                  <label className="flex items-center gap-2 font-manrope text-[13px] cursor-pointer">
                    <input type="checkbox" checked={sim} onChange={(e) => setSim(e.target.checked)} />
                    Show simulated / training incidents
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    <select
                      aria-label="Filter priority"
                      value={priorityFilter}
                      onChange={(e) => setPriorityFilter(e.target.value)}
                      className="bg-black border border-white/25 px-2.5 py-2 text-[12px]"
                    >
                      <option value="">All priorities</option>
                      <option value="critical">critical</option>
                      <option value="high">high</option>
                      <option value="medium">medium</option>
                      <option value="low">low</option>
                    </select>
                    <select
                      aria-label="Filter status"
                      value={statusFilter}
                      onChange={(e) => setStatusFilter(e.target.value)}
                      className="bg-black border border-white/25 px-2.5 py-2 text-[12px]"
                    >
                      <option value="">All statuses</option>
                      <option value="new">new</option>
                      <option value="triage">triage</option>
                      <option value="confirmed">confirmed</option>
                      <option value="referred">referred</option>
                      <option value="closed">closed</option>
                    </select>
                  </div>
                </div>

                <div className="space-y-2 max-h-[65vh] overflow-y-auto pr-1">
                  {items
                    .filter((i) => (!needsVerifyOnly || i.needs_human_verification))
                    .filter((i) => {
                      if (!searchQuery.trim()) return true;
                      const q = searchQuery.toLowerCase();
                      return (
                        i.snippet.toLowerCase().includes(q) ||
                        i.category.toLowerCase().includes(q) ||
                        (i.location?.label || '').toLowerCase().includes(q) ||
                        (i.region || '').toLowerCase().includes(q)
                      );
                    })
                    .map((i) => (
                    <button
                      key={i.id}
                      type="button"
                      onClick={() => openDetail(i.id)}
                      className={`w-full text-left border p-4 transition-colors ${
                        selectedId === i.id
                          ? 'border-[#AFDDFF] bg-[#AFDDFF]/10'
                          : 'border-white/15 bg-black hover:border-white/40'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 mb-1.5">
                        <span
                          className={`px-2 py-0.5 text-[11px] font-manrope uppercase ${
                            i.priority === 'critical'
                              ? 'bg-red-500 text-white'
                              : i.priority === 'high'
                              ? 'bg-[#AFDDFF] text-black'
                              : 'border border-white/30 text-white'
                          }`}
                        >
                          {i.priority}
                        </span>
                        <span className="font-manrope text-[11px] text-white/50">
                          {i.sla_window ? `SLA ${i.sla_window} · ` : ''}{i.category} · {i.status} {i.is_simulated ? '· SIMULATED' : ''}
                        </span>
                      </div>
                      <p className="font-manrope text-[13px] text-white mb-1">{i.snippet || '[Redacted]'}</p>
                      <p className="font-manrope text-[11px] text-white/50">
                        {i.location?.label || 'Unresolved'} ({i.location?.status || 'unresolved'}) · {i.verification}
                        {i.claimed_by ? ` · Claimed: ${i.claimed_by}` : ''}
                      </p>
                    </button>
                  ))}
                  {items.length === 0 && (
                    <p className="font-manrope text-[13px] text-white/50 p-4 border border-white/10">
                      No incidents match current filters.
                    </p>
                  )}
                </div>
              </div>

              {/* Detail Panel */}
              <div className="lg:col-span-7 border border-white/20 p-6 bg-black">
                {!detail ? (
                  <p className="font-manrope text-[13px] text-white/50">Select an incident from the queue to inspect.</p>
                ) : (
                  <div className="space-y-6">
                    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/15 pb-4">
                      <div>
                        <span className="font-manrope text-[#AFDDFF] text-[12px]">
                          INCIDENT {detail.id.slice(0, 8)} · v{detail.version} · {detail.region || 'IN'}
                        </span>
                        <h2 className="font-graphik text-[24px] text-white mt-1">
                          {detail.priority.toUpperCase()} — {detail.category}
                        </h2>
                      </div>
                      {canAct && (
                        <div className="flex gap-2">
                          {!detail.claimed_by ? (
                            <button
                              type="button"
                              onClick={async () => {
                                await apiFetch(`/incidents/${detail.id}/claim`, { method: 'POST' });
                                openDetail(detail.id);
                              }}
                              className="border border-[#AFDDFF] text-[#AFDDFF] px-3 py-1.5 text-[12px] hover:bg-[#AFDDFF] hover:text-black"
                            >
                              Claim Incident
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={async () => {
                                await apiFetch(`/incidents/${detail.id}/release`, { method: 'POST' });
                                openDetail(detail.id);
                              }}
                              className="border border-white/30 px-3 py-1.5 text-[12px]"
                            >
                              Release ({detail.claimed_by})
                            </button>
                          )}
                        </div>
                      )}
                    </div>

                    {detail.pending_approvals.length > 0 && (
                      <div className="border border-[#AFDDFF] bg-[#AFDDFF]/10 p-3 font-manrope text-[12px]">
                        Pending four-eyes approval:{' '}
                        {detail.pending_approvals.map((a) => `${a.action} -> ${a.proposed_value} (by ${a.requested_by})`).join('; ')}
                      </div>
                    )}

                    <div>
                      <span className="font-manrope text-[#AFDDFF] text-[12px] block mb-1">[ ORIGINAL_REPORT ]</span>
                      <blockquote className="border-l-2 border-[#AFDDFF] pl-4 font-manrope text-[14px] text-white/90">
                        {detail.original_text ?? '[Hidden for role]'}
                      </blockquote>
                    </div>

                    <div>
                      <span className="font-manrope text-[#AFDDFF] text-[12px] block mb-2">[ LOCATIONS_&_PROVENANCE ]</span>
                      <div className="overflow-x-auto">
                        <table className="w-full text-left font-manrope text-[12px] border border-white/15">
                          <thead className="bg-white/[0.04] text-white/70">
                            <tr>
                              <th className="p-2">Role</th>
                              <th className="p-2">Label</th>
                              <th className="p-2">Status</th>
                              <th className="p-2">Method</th>
                              <th className="p-2">Radius</th>
                            </tr>
                          </thead>
                          <tbody>
                            {detail.locations.map((l, idx) => (
                              <tr key={idx} className="border-t border-white/10">
                                <td className="p-2">{l.role}</td>
                                <td className="p-2">{l.label || '–'}</td>
                                <td className="p-2 text-[#AFDDFF]">{l.status}</td>
                                <td className="p-2">{l.method}</td>
                                <td className="p-2">{l.radius_m ? `${Math.round(l.radius_m)} m` : '–'}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>

                    {canAct && (
                      <div className="border-t border-white/15 pt-4 space-y-3">
                        <span className="font-manrope text-[#AFDDFF] text-[12px] block">[ OPERATOR_DECISIONS ]</span>
                        <textarea
                          rows={2}
                          placeholder="Required audit reason (min 5 chars)..."
                          value={reason}
                          onChange={(e) => {
                            setReason(e.target.value);
                            sessionStorage.setItem('cs-unsaved-note', e.target.value);
                          }}
                          className="w-full bg-black border border-white/25 p-2.5 font-manrope text-[13px] text-white"
                        />
                        <div className="flex flex-wrap gap-2">
                          <select
                            aria-label="Priority"
                            value={newPr}
                            onChange={(e) => setNewPr(e.target.value)}
                            className="bg-black border border-white/25 px-2.5 py-1.5 text-[12px]"
                          >
                            {['critical', 'high', 'medium', 'low'].map((p) => (
                              <option key={p} value={p}>{p}</option>
                            ))}
                          </select>
                          <button
                            type="button"
                            onClick={() => act('priority', newPr)}
                            className="bg-[#AFDDFF] text-black px-3 py-1.5 text-[12px]"
                          >
                            Set Priority
                          </button>

                          <select
                            aria-label="Status"
                            value={newSt}
                            onChange={(e) => setNewSt(e.target.value)}
                            className="bg-black border border-white/25 px-2.5 py-1.5 text-[12px]"
                          >
                            {(detail.allowed_next_statuses ?? []).map((s) => (
                              <option key={s} value={s}>{s}</option>
                            ))}
                          </select>
                          <button
                            type="button"
                            disabled={!newSt}
                            onClick={() => act('status', newSt)}
                            className="border border-white/30 px-3 py-1.5 text-[12px] hover:border-[#AFDDFF]"
                          >
                            Set Status
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              if (reason.trim().length < 2) return;
                              await apiFetch(`/incidents/${detail.id}/clarifications`, {
                                method: 'POST',
                                body: JSON.stringify({ text: reason }),
                              });
                              setReason('');
                              openDetail(detail.id);
                            }}
                            className="border border-white/30 px-3 py-1.5 text-[12px] hover:border-[#AFDDFF]"
                          >
                            Send Clarification
                          </button>
                        </div>
                      </div>
                    )}

                    <IncidentAssignments
                      incidentId={detail.id}
                      assignments={detail.assignments ?? []}
                      role={auth.role}
                      incidentOpen={!detail.is_simulated && detail.status !== 'closed' && detail.status !== 'rejected'}
                      onChanged={() => openDetail(detail.id)}
                    />

                    <div>
                      <span className="font-manrope text-[#AFDDFF] text-[12px] block mb-2">[ UNIFIED_TIMELINE ]</span>
                      <ul className="space-y-1.5 font-manrope text-[12px] text-white/75">
                        {detail.timeline.map((t, idx) => (
                          <li key={idx} className="border-b border-white/10 pb-1">
                            <span className="text-[#AFDDFF]">{t.kind}</span> ({t.actor}): {t.text}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}
              </div>
            </div>
            </div>
          )}

          {tab === 'teams' && <TeamsPanel role={auth.role} />}

          {tab === 'copilot' && (
            <div className="border border-white/20 p-6 bg-black space-y-4">
              <div className="flex items-center gap-2 text-[#AFDDFF] font-manrope text-[13px]">
                <MessageSquare className="w-4 h-4" />
                <span>[ AI_COMMAND_COPILOT // DB_GROUNDED ]</span>
              </div>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!chatQ.trim()) return;
                  const res = await apiFetch<{ answer: string; provider: string }>('/command/chat', {
                    method: 'POST',
                    body: JSON.stringify({ question: chatQ }),
                  });
                  setChatHistory((prev) => [{ q: chatQ, a: res.answer, provider: res.provider }, ...prev]);
                  setChatQ('');
                }}
                className="flex gap-2"
              >
                <input
                  type="text"
                  value={chatQ}
                  onChange={(e) => setChatQ(e.target.value)}
                  placeholder="Ask about active criticals, unclaimed incidents, or resources..."
                  className="flex-1 bg-black border border-white/25 px-3 py-2 text-[13px] text-white"
                />
                <button type="submit" className="bg-[#AFDDFF] text-black px-4 py-2 text-[13px] flex items-center gap-1.5">
                  <Send className="w-3.5 h-3.5" /> Ask
                </button>
              </form>
              <div className="space-y-3">
                {chatHistory.map((c, idx) => (
                  <div key={idx} className="border border-white/15 p-4 space-y-1">
                    <div className="font-manrope text-[12px] text-[#AFDDFF]">Q: {c.q}</div>
                    <div className="font-manrope text-[13px] text-white">{c.a}</div>
                    <div className="font-manrope text-[11px] text-white/40">Source: {c.provider}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === 'sms' && (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                const res = await apiFetch<{ receipt_ref: string }>('/sms-gateway', {
                  method: 'POST',
                  body: JSON.stringify({ sender: smsSender, body: smsBody }),
                });
                setSmsBody('');
                setMsg(`SMS ingested into triage pipeline (${res.receipt_ref}).`);
                setTab('queue');
              }}
              className="border border-white/20 p-6 bg-black max-w-[540px] space-y-4"
            >
              <span className="font-manrope text-[#AFDDFF] text-[13px] block">[ SMS_GATEWAY_INTAKE ]</span>
              <div>
                <label className="block font-manrope text-[12px] text-white/70 mb-1">Sender Phone (masked on ingest)</label>
                <input
                  type="text"
                  value={smsSender}
                  onChange={(e) => setSmsSender(e.target.value)}
                  className="w-full bg-black border border-white/25 px-3 py-2 text-[13px]"
                />
              </div>
              <div>
                <label className="block font-manrope text-[12px] text-white/70 mb-1">SMS Text</label>
                <textarea
                  rows={3}
                  required
                  value={smsBody}
                  onChange={(e) => setSmsBody(e.target.value)}
                  placeholder="e.g. Haldia embankment water rising, 4 people trapped"
                  className="w-full bg-black border border-white/25 p-3 text-[13px]"
                />
              </div>
              <button type="submit" className="bg-[#AFDDFF] text-black px-4 py-2 text-[13px]">
                Ingest SMS Report
              </button>
            </form>
          )}

          {tab === 'approvals' && (
            <div className="border border-white/20 p-6 space-y-4">
              <span className="font-manrope text-[#AFDDFF] text-[13px] block">[ FOUR_EYES_APPROVALS ]</span>
              {approvals.length === 0 ? (
                <p className="font-manrope text-[13px] text-white/50">No pending four-eyes requests.</p>
              ) : (
                approvals.map((a) => (
                  <div key={a.id} className="border border-white/15 p-4 flex flex-wrap items-center justify-between gap-4">
                    <div>
                      <p className="font-manrope text-[13px] text-white">
                        {a.action} → <strong>{a.proposed_value}</strong> (by {a.requested_by})
                      </p>
                      <p className="font-manrope text-[12px] text-white/60">Reason: {a.reason}</p>
                    </div>
                    {auth.role === 'supervisor' && a.requested_by !== auth.user && (
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={async () => {
                            await apiFetch(`/approvals/${a.id}/decision`, {
                              method: 'POST',
                              body: JSON.stringify({ decision: 'approve', reason: 'Supervisor approved' }),
                            });
                            setApprovals((prev) => prev.filter((x) => x.id !== a.id));
                          }}
                          className="bg-[#AFDDFF] text-black px-3 py-1.5 text-[12px]"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            await apiFetch(`/approvals/${a.id}/decision`, {
                              method: 'POST',
                              body: JSON.stringify({ decision: 'reject', reason: 'Supervisor rejected' }),
                            });
                            setApprovals((prev) => prev.filter((x) => x.id !== a.id));
                          }}
                          className="border border-white/30 px-3 py-1.5 text-[12px]"
                        >
                          Reject
                        </button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          )}

          {tab === 'handovers' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await apiFetch('/handovers', {
                    method: 'POST',
                    body: JSON.stringify({ shift: hoShift, summary: hoSummary }),
                  });
                  setHoSummary('');
                  const res = await apiFetch<{ items: HandoverItem[] }>('/handovers');
                  setHandovers(res.items);
                }}
                className="border border-white/20 p-6 space-y-4"
              >
                <span className="font-manrope text-[#AFDDFF] text-[13px] block">[ CREATE_SHIFT_HANDOVER ]</span>
                <input
                  type="text"
                  value={hoShift}
                  onChange={(e) => setHoShift(e.target.value)}
                  className="w-full bg-black border border-white/25 px-3 py-2 text-[13px]"
                />
                <textarea
                  rows={3}
                  required
                  placeholder="Open Critical/High summary and operator notes..."
                  value={hoSummary}
                  onChange={(e) => setHoSummary(e.target.value)}
                  className="w-full bg-black border border-white/25 p-3 text-[13px]"
                />
                <button type="submit" className="bg-[#AFDDFF] text-black px-4 py-2 text-[13px]">
                  Submit Handover
                </button>
              </form>

              <div className="border border-white/20 p-6 space-y-3">
                <span className="font-manrope text-[#AFDDFF] text-[13px] block">[ RECENT_HANDOVERS ]</span>
                {handovers.map((h) => (
                  <div key={h.id} className="border border-white/15 p-3 flex items-center justify-between gap-3">
                    <div>
                      <p className="font-manrope text-[13px]">
                        {h.shift} · {h.from_account} ({h.open_critical_ids.length} critical/high)
                      </p>
                      <p className="font-manrope text-[12px] text-white/60">{h.summary}</p>
                    </div>
                    {h.acknowledged_by ? (
                      <span className="text-[#AFDDFF] text-[12px] flex items-center gap-1">
                        <CheckCircle2 className="w-4 h-4" /> {h.acknowledged_by}
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={async () => {
                          await apiFetch(`/handovers/${h.id}/acknowledge`, { method: 'POST' });
                          const res = await apiFetch<{ items: HandoverItem[] }>('/handovers');
                          setHandovers(res.items);
                        }}
                        className="border border-[#AFDDFF] text-[#AFDDFF] px-3 py-1 text-[12px]"
                      >
                        Acknowledge
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === 'analytics' && analytics && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {(['critical', 'high', 'medium', 'low'] as const).map((lvl, idx) => (
                  <div key={lvl} className="border border-white/20 p-5 bg-black">
                    <span className="font-manrope text-[11px] uppercase text-white/50 block">
                      P{idx} · {lvl}
                    </span>
                    <strong className={`font-graphik text-[32px] ${lvl === 'critical' ? 'text-red-400' : 'text-[#AFDDFF]'}`}>
                      {analytics.by_priority[lvl] ?? 0}
                    </strong>
                  </div>
                ))}
              </div>

              <div className="border border-white/20 p-6 bg-black space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <span className="font-manrope text-[#AFDDFF] text-[13px] block">[ 24H_DISTRESS_INTAKE_RATE ]</span>
                    <span className="font-manrope text-[12px] text-white/50">
                      Total Live Incidents: {analytics.total_live}
                    </span>
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        const rows = [
                          ['hour', 'critical', 'high', 'medium', 'low', 'total'].join(','),
                          ...analytics.hourly.map((h) => [h.hour, h.critical, h.high, h.medium, h.low, h.total].join(',')),
                        ].join('\n');
                        const a = document.createElement('a');
                        a.href = URL.createObjectURL(new Blob([rows], { type: 'text/csv' }));
                        a.download = `crisissense-24h-analytics-${new Date().toISOString().slice(0, 10)}.csv`;
                        a.click();
                      }}
                      className="px-3 py-1 text-[12px] border border-[#AFDDFF] text-[#AFDDFF] hover:bg-[#AFDDFF] hover:text-black transition-colors"
                    >
                      Export CSV
                    </button>
                    <button
                      type="button"
                      onClick={() => setChartMode('line')}
                      className={`px-3 py-1 text-[12px] border ${chartMode === 'line' ? 'bg-[#AFDDFF] text-black border-[#AFDDFF]' : 'border-white/20 text-white/70'}`}
                    >
                      Trend Line
                    </button>
                    <button
                      type="button"
                      onClick={() => setChartMode('bars')}
                      className={`px-3 py-1 text-[12px] border ${chartMode === 'bars' ? 'bg-[#AFDDFF] text-black border-[#AFDDFF]' : 'border-white/20 text-white/70'}`}
                    >
                      Hourly Bars
                    </button>
                  </div>
                </div>

                {chartMode === 'line' ? (
                  <svg viewBox="0 0 720 180" className="w-full h-48 border border-white/10 bg-black">
                    {(() => {
                      const maxVal = Math.max(1, ...analytics.hourly.map((h) => h.total));
                      const pts = analytics.hourly
                        .map((h, i) => `${20 + (i * 680) / Math.max(1, analytics.hourly.length - 1)},${155 - (h.total / maxVal) * 125}`)
                        .join(' ');
                      const critPts = analytics.hourly
                        .map((h, i) => `${20 + (i * 680) / Math.max(1, analytics.hourly.length - 1)},${155 - ((h.critical + h.high) / maxVal) * 125}`)
                        .join(' ');
                      return (
                        <>
                          <polyline fill="none" stroke="#AFDDFF" strokeWidth="2" points={pts} />
                          <polyline fill="none" stroke="#f87171" strokeWidth="1.5" strokeDasharray="4 4" points={critPts} />
                        </>
                      );
                    })()}
                  </svg>
                ) : (
                  <div className="grid grid-cols-12 gap-1 items-end h-44 border border-white/10 p-3">
                    {analytics.hourly.slice(-12).map((h) => {
                      const maxVal = Math.max(1, ...analytics.hourly.map((x) => x.total));
                      const pct = Math.max(6, Math.round((h.total / maxVal) * 100));
                      return (
                        <div key={h.hour} className="flex flex-col items-center justify-end h-full gap-1">
                          <div className="w-full bg-[#AFDDFF]" style={{ height: `${pct}%` }} title={`${h.hour}: ${h.total}`} />
                          <span className="font-mono text-[9px] text-white/50">{h.hour.slice(0, 2)}</span>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="border border-white/20 p-6 bg-black space-y-4">
                  <span className="font-manrope text-[#AFDDFF] text-[13px] block">[ SEVERITY_COMPOSITION ]</span>
                  <div className="w-full h-5 flex border border-white/15 overflow-hidden">
                    {(() => {
                      const total = Math.max(1, analytics.total_live);
                      const segs = [
                        { key: 'critical', color: 'bg-red-500', val: analytics.by_priority.critical ?? 0 },
                        { key: 'high', color: 'bg-[#AFDDFF]', val: analytics.by_priority.high ?? 0 },
                        { key: 'medium', color: 'bg-white/70', val: analytics.by_priority.medium ?? 0 },
                        { key: 'low', color: 'bg-white/25', val: analytics.by_priority.low ?? 0 },
                      ];
                      return segs.map((s) =>
                        s.val > 0 ? (
                          <div
                            key={s.key}
                            className={`${s.color} h-full`}
                            style={{ width: `${(s.val / total) * 100}%` }}
                            title={`${s.key}: ${s.val}`}
                          />
                        ) : null,
                      );
                    })()}
                  </div>
                  <div className="grid grid-cols-2 gap-2 font-manrope text-[12px]">
                    {(['critical', 'high', 'medium', 'low'] as const).map((k) => (
                      <div key={k} className="flex justify-between border-b border-white/10 pb-1">
                        <span className="uppercase text-white/60">{k}</span>
                        <span className="text-white">{analytics.by_priority[k] ?? 0}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="border border-white/20 p-6 bg-black space-y-3">
                  <span className="font-manrope text-[#AFDDFF] text-[13px] block">[ CATEGORY_&_VERIFICATION_BREAKDOWN ]</span>
                  {Object.entries(
                    items.reduce<Record<string, number>>((acc, i) => {
                      acc[i.category] = (acc[i.category] || 0) + 1;
                      return acc;
                    }, {}),
                  ).map(([cat, cnt]) => {
                    const maxCat = Math.max(1, items.length);
                    return (
                      <div key={cat} className="space-y-1">
                        <div className="flex justify-between font-manrope text-[12px]">
                          <span className="uppercase text-white/80">{cat}</span>
                          <span className="text-[#AFDDFF]">{cnt}</span>
                        </div>
                        <div className="w-full h-1.5 bg-white/10">
                          <div className="h-full bg-[#AFDDFF]" style={{ width: `${(cnt / maxCat) * 100}%` }} />
                        </div>
                      </div>
                    );
                  })}
                  {items.length === 0 && (
                    <p className="font-manrope text-[12px] text-white/50">No live incidents in queue yet.</p>
                  )}
                </div>
              </div>
            </div>
          )}

          {tab === 'advisories' && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await apiFetch('/advisories', {
                    method: 'POST',
                    body: JSON.stringify({
                      zone: advZone,
                      severity: advSeverity,
                      headline_en: advHeadEn,
                      instructions_en: advInstEn,
                      headline_hi: advHeadHi,
                      headline_bn: advHeadBn,
                    }),
                  });
                  setAdvHeadEn('');
                  setAdvInstEn('');
                  setAdvHeadHi('');
                  setAdvHeadBn('');
                  const res = await apiFetch<{ items: typeof advisories }>('/advisories');
                  setAdvisories(res.items);
                  setMsg('Multilingual advisory broadcast published.');
                }}
                className="lg:col-span-5 border border-white/20 p-6 space-y-4 bg-black"
              >
                <span className="font-manrope text-[#AFDDFF] text-[13px] block">[ DRAFT_MULTILINGUAL_ADVISORY ]</span>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setAdvSeverity('red');
                      setAdvHeadEn('Coastal Surge Evacuation — Low-Lying Embankment Zones');
                      setAdvInstEn('Move to elevated RCC Cyclone Shelters immediately. Avoid downed power poles.');
                      setAdvHeadHi('तटीय तूफान निकासी चेतावनी — निचले तटबंध क्षेत्र');
                      setAdvHeadBn('উপকূলীয় জলোচ্ছ্বাস সতর্কতা — নিচু বাঁধ এলাকা খালি করুন');
                    }}
                    className="border border-white/20 px-2.5 py-1 text-[11px] hover:border-[#AFDDFF]"
                  >
                    + Coastal Surge
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setAdvSeverity('orange');
                      setAdvHeadEn('Urban Waterlogging & Feeder Isolation Alert');
                      setAdvInstEn('Store drinking water, stay clear of submerged transformers, and report emergencies via Citizen SOS.');
                      setAdvHeadHi('शहरी जलभराव और बिजली फीडर कटौती अलर्ट');
                      setAdvHeadBn('শহরাঞ্চলে জলজমা ও বিদ্যুৎ সংযোগ বিচ্ছিন্ন সতর্কতা');
                    }}
                    className="border border-white/20 px-2.5 py-1 text-[11px] hover:border-[#AFDDFF]"
                  >
                    + Urban Flood Warning
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="text"
                    required
                    value={advZone}
                    onChange={(e) => setAdvZone(e.target.value)}
                    placeholder="Target Zone / District"
                    className="bg-black border border-white/25 px-3 py-2 text-[12px]"
                  />
                  <select
                    value={advSeverity}
                    onChange={(e) => setAdvSeverity(e.target.value)}
                    className="bg-black border border-white/25 px-3 py-2 text-[12px]"
                  >
                    <option value="orange">Orange Warning</option>
                    <option value="red">Red Evacuation</option>
                    <option value="yellow">Yellow Watch</option>
                  </select>
                </div>
                <input
                  type="text"
                  required
                  value={advHeadEn}
                  onChange={(e) => setAdvHeadEn(e.target.value)}
                  placeholder="Headline (English) *"
                  className="w-full bg-black border border-white/25 px-3 py-2 text-[12px]"
                />
                <textarea
                  rows={3}
                  required
                  value={advInstEn}
                  onChange={(e) => setAdvInstEn(e.target.value)}
                  placeholder="Actionable instructions (English) *"
                  className="w-full bg-black border border-white/25 p-3 text-[12px]"
                />
                <input
                  type="text"
                  value={advHeadHi}
                  onChange={(e) => setAdvHeadHi(e.target.value)}
                  placeholder="हिन्दी शीर्षक (Optional)"
                  className="w-full bg-black border border-white/25 px-3 py-2 text-[12px]"
                />
                <input
                  type="text"
                  value={advHeadBn}
                  onChange={(e) => setAdvHeadBn(e.target.value)}
                  placeholder="বাংলা শিরোনাম (Optional)"
                  className="w-full bg-black border border-white/25 px-3 py-2 text-[12px]"
                />
                <button type="submit" className="bg-[#AFDDFF] text-black px-4 py-2 text-[12px] uppercase">
                  Publish Advisory
                </button>
              </form>

              <div className="lg:col-span-7 border border-white/20 p-6 space-y-3 bg-black">
                <span className="font-manrope text-[#AFDDFF] text-[13px] block">
                  [ BROADCASTS // {advisories.filter((a) => a.active).length} ACTIVE ]
                </span>
                {advisories.length === 0 ? (
                  <p className="font-manrope text-[13px] text-white/50">No advisories published yet.</p>
                ) : (
                  advisories.map((a) => (
                    <div key={a.id} className="border border-white/15 p-4 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-manrope text-[11px] uppercase text-[#AFDDFF]">
                          {a.severity} · {a.zone}
                        </span>
                        <button
                          type="button"
                          onClick={async () => {
                            await apiFetch(`/advisories/${a.id}/toggle`, { method: 'PATCH' });
                            const res = await apiFetch<{ items: typeof advisories }>('/advisories');
                            setAdvisories(res.items);
                          }}
                          className={`px-2.5 py-1 text-[11px] border ${a.active ? 'border-[#AFDDFF] text-[#AFDDFF]' : 'border-white/25 text-white/50'}`}
                        >
                          {a.active ? 'Live · Mark Cleared' : 'Cleared · Re-Activate'}
                        </button>
                      </div>
                      <p className="font-manrope text-[14px] text-white">{a.headline_en}</p>
                      <p className="font-manrope text-[12px] text-white/70">{a.instructions_en}</p>
                      {(a.headline_hi || a.headline_bn) && (
                        <div className="font-manrope text-[11px] text-white/60 space-y-0.5 pt-1 border-t border-white/10">
                          {a.headline_hi && <div>हिन्दी: {a.headline_hi}</div>}
                          {a.headline_bn && <div>বাংলা: {a.headline_bn}</div>}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {tab === 'evacuation' && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await apiFetch('/evacuations', {
                    method: 'POST',
                    body: JSON.stringify({
                      zone: evacZone,
                      pickup_point: evacPickup,
                      destination_shelter: evacDest,
                      people_count: evacCount ? Number(evacCount) : null,
                      vulnerable_notes: evacVuln,
                      incident_id: selectedId,
                    }),
                  });
                  setEvacPickup('');
                  setEvacDest('');
                  setEvacCount('');
                  setEvacVuln('');
                  const res = await apiFetch<{ items: typeof evacuations }>('/evacuations');
                  setEvacuations(res.items);
                  setMsg('Evacuation request logged.');
                }}
                className="lg:col-span-5 border border-white/20 p-6 space-y-4 bg-black"
              >
                <span className="font-manrope text-[#AFDDFF] text-[13px] block">[ EVACUATION_&_VULNERABLE_ASSIST ]</span>
                <input
                  type="text"
                  required
                  value={evacZone}
                  onChange={(e) => setEvacZone(e.target.value)}
                  placeholder="Zone / District"
                  className="w-full bg-black border border-white/25 px-3 py-2 text-[12px]"
                />
                <input
                  type="text"
                  required
                  value={evacPickup}
                  onChange={(e) => setEvacPickup(e.target.value)}
                  placeholder="Pickup Point / Village / Landmark *"
                  className="w-full bg-black border border-white/25 px-3 py-2 text-[12px]"
                />
                <input
                  type="text"
                  required
                  value={evacDest}
                  onChange={(e) => setEvacDest(e.target.value)}
                  placeholder="Destination Shelter / Hospital *"
                  className="w-full bg-black border border-white/25 px-3 py-2 text-[12px]"
                />
                <input
                  type="number"
                  min={1}
                  value={evacCount}
                  onChange={(e) => setEvacCount(e.target.value)}
                  placeholder="People Count (optional)"
                  className="w-full bg-black border border-white/25 px-3 py-2 text-[12px]"
                />
                <input
                  type="text"
                  value={evacVuln}
                  onChange={(e) => setEvacVuln(e.target.value)}
                  placeholder="Vulnerable persons / medical needs (elderly, infants, wheelchair)"
                  className="w-full bg-black border border-white/25 px-3 py-2 text-[12px]"
                />
                <button type="submit" className="bg-[#AFDDFF] text-black px-4 py-2 text-[12px] uppercase">
                  Create Evacuation Task
                </button>
              </form>

              <div className="lg:col-span-7 border border-white/20 p-6 space-y-3 bg-black">
                <span className="font-manrope text-[#AFDDFF] text-[13px] block">[ ACTIVE_EVACUATION_TASKS ({evacuations.length}) ]</span>
                {evacuations.length === 0 ? (
                  <p className="font-manrope text-[13px] text-white/50">No evacuation requests recorded yet.</p>
                ) : (
                  evacuations.map((ev) => (
                    <div key={ev.id} className="border border-white/15 p-4 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-manrope text-[13px] text-white">
                          {ev.pickup_point} → {ev.destination_shelter}
                        </span>
                        <span className="px-2 py-0.5 text-[11px] bg-[#AFDDFF] text-black uppercase">{ev.status}</span>
                      </div>
                      <div className="font-manrope text-[11px] text-white/60">
                        Zone: {ev.zone} · People: {ev.people_count ?? 'unknown'}
                        {ev.vulnerable_notes ? ` · Vulnerable: ${ev.vulnerable_notes}` : ''}
                      </div>
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {(['approved', 'in_transit', 'completed', 'cancelled'] as const).map((st) => (
                          <button
                            key={st}
                            type="button"
                            onClick={async () => {
                              await apiFetch(`/evacuations/${ev.id}/status`, {
                                method: 'PATCH',
                                body: JSON.stringify({ status: st }),
                              });
                              const res = await apiFetch<{ items: typeof evacuations }>('/evacuations');
                              setEvacuations(res.items);
                            }}
                            className="border border-white/25 px-2.5 py-1 text-[11px] hover:border-[#AFDDFF]"
                          >
                            {st}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {tab === 'resources' && (
            <div className="border border-white/20 p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="font-manrope text-[#AFDDFF] text-[13px]">[ SHELTERS_&_RELIEF_RESOURCES ]</span>
                <div className="flex flex-wrap gap-1.5">
                  {(['all', 'hospital', 'shelter', 'supply'] as const).map((f) => (
                    <button
                      key={f}
                      type="button"
                      onClick={() => setResFilter(f)}
                      className={`px-3 py-1 text-[11px] uppercase border ${resFilter === f ? 'bg-[#AFDDFF] text-black border-[#AFDDFF]' : 'border-white/20 text-white/70'}`}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left font-manrope text-[13px] border border-white/15">
                  <thead className="bg-white/[0.04] text-white/70">
                    <tr>
                      <th className="p-3">Name</th>
                      <th className="p-3">Type</th>
                      <th className="p-3">Availability</th>
                      <th className="p-3">Capacity</th>
                      <th className="p-3">Adjust</th>
                      <th className="p-3">Freshness</th>
                    </tr>
                  </thead>
                  <tbody>
                    {resources
                      .filter((r) => resFilter === 'all' || r.type.toLowerCase().includes(resFilter))
                      .map((r) => (
                      <tr key={r.id} className="border-t border-white/10">
                        <td className="p-3">{r.name}</td>
                        <td className="p-3">{r.type}</td>
                        <td className="p-3">
                          <select
                            aria-label={`Availability for ${r.name}`}
                            value={r.availability}
                            onChange={async (e) => {
                              await apiFetch(`/resources/${r.id}/adjust`, {
                                method: 'PATCH',
                                body: JSON.stringify({ availability: e.target.value }),
                              });
                              const res = await apiFetch<{ items: typeof resources }>('/resources');
                              setResources(res.items);
                            }}
                            className="bg-black border border-white/25 px-2 py-1 text-[12px]"
                          >
                            <option value="available">available</option>
                            <option value="near_capacity">near_capacity</option>
                            <option value="limited">limited</option>
                            <option value="full">full</option>
                            <option value="offline">offline</option>
                          </select>
                        </td>
                        <td className="p-3">{r.capacity ?? 100}</td>
                        <td className="p-3">
                          <div className="flex gap-1.5">
                            <button
                              type="button"
                              onClick={async () => {
                                await apiFetch(`/resources/${r.id}/adjust`, {
                                  method: 'PATCH',
                                  body: JSON.stringify({ delta: -10 }),
                                });
                                const res = await apiFetch<{ items: typeof resources }>('/resources');
                                setResources(res.items);
                              }}
                              className="border border-white/25 px-2 py-0.5 text-[11px] hover:border-[#AFDDFF]"
                            >
                              -10
                            </button>
                            <button
                              type="button"
                              onClick={async () => {
                                await apiFetch(`/resources/${r.id}/adjust`, {
                                  method: 'PATCH',
                                  body: JSON.stringify({ delta: 10 }),
                                });
                                const res = await apiFetch<{ items: typeof resources }>('/resources');
                                setResources(res.items);
                              }}
                              className="border border-white/25 px-2 py-0.5 text-[11px] hover:border-[#AFDDFF]"
                            >
                              +10
                            </button>
                          </div>
                        </td>
                        <td className="p-3">
                          {r.stale ? (
                            <span className="text-red-400 flex items-center gap-1">
                              <ShieldAlert className="w-4 h-4" /> STALE
                            </span>
                          ) : (
                            <span className="text-[#AFDDFF]">Recent</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
          {chatOpen && (
            <div className="fixed bottom-5 right-5 z-50 w-[min(400px,92vw)] border border-[#AFDDFF] bg-black p-4 space-y-3 shadow-2xl">
              <div className="flex items-center justify-between border-b border-white/15 pb-2">
                <span className="font-manrope text-[#AFDDFF] text-[12px]">[ AI_COMMAND_COPILOT // LIVE_DB ]</span>
                <button type="button" onClick={() => setChatOpen(false)} className="text-[11px] border border-white/25 px-2 py-0.5">
                  Close
                </button>
              </div>
              <div className="max-h-56 overflow-y-auto space-y-2">
                {chatHistory.length === 0 ? (
                  <p className="font-manrope text-[12px] text-white/50">
                    Ask about unclaimed criticals, active incidents, or resource readiness. Grounded strictly in live DB facts.
                  </p>
                ) : (
                  chatHistory.map((c, idx) => (
                    <div key={idx} className="border border-white/15 p-2.5 space-y-1">
                      <div className="font-manrope text-[11px] text-[#AFDDFF]">Q: {c.q}</div>
                      <div className="font-manrope text-[12px] text-white whitespace-pre-wrap">{c.a}</div>
                    </div>
                  ))
                )}
              </div>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!chatQ.trim()) return;
                  const q = chatQ;
                  setChatQ('');
                  const res = await apiFetch<{ answer: string; provider: string }>('/command/chat', {
                    method: 'POST',
                    body: JSON.stringify({ question: q }),
                  });
                  setChatHistory((h) => [...h, { q, a: res.answer, provider: res.provider }]);
                }}
                className="flex gap-2"
              >
                <input
                  type="text"
                  value={chatQ}
                  onChange={(e) => setChatQ(e.target.value)}
                  placeholder="Ask Command Copilot..."
                  className="flex-1 bg-black border border-white/25 px-2.5 py-1.5 text-[12px]"
                />
                <button type="submit" className="bg-[#AFDDFF] text-black px-3 py-1.5 text-[12px]">
                  Ask
                </button>
              </form>
            </div>
          )}
        </>
      )}
    </PageShell>
  );
}

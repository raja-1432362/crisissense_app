import { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '../lib/api';
import {
  APPROVE_ROLES, MANAGE_ROLES, PROPOSE_ROLES, eventLabel, nextFieldEvents, statusTone,
  type Assignment, type Team,
} from '../lib/teams';

interface Props {
  role: string | null;
}

export function TeamsPanel({ role }: Props) {
  const canApprove = !!role && APPROVE_ROLES.includes(role);
  const canProgress = !!role && PROPOSE_ROLES.includes(role);
  const canManage = !!role && MANAGE_ROLES.includes(role);

  const [teams, setTeams] = useState<Team[]>([]);
  const [pending, setPending] = useState<Assignment[]>([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState('');
  const [note, setNote] = useState('');
  const [newName, setNewName] = useState('');
  const [newKind, setNewKind] = useState('rescue');

  const load = useCallback(async () => {
    try {
      const [t, p] = await Promise.all([
        apiFetch<{ items: Team[] }>('/teams'),
        apiFetch<{ items: Assignment[] }>('/assignments?status=proposed'),
      ]);
      setTeams(t.items);
      setPending(p.items);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Could not load teams');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const id = setInterval(load, 8000);
    return () => clearInterval(id);
  }, [load]);

  const run = async (path: string, body?: unknown, ok = 'Recorded.') => {
    setMsg('');
    try {
      await apiFetch(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) });
      setMsg(ok);
      await load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Action failed');
    }
  };

  const decide = (a: Assignment, decision: 'approve' | 'decline') => {
    if (note.trim().length < 5) {
      setMsg('Enter a reason in the note field (min 5 characters).');
      return;
    }
    run(`/assignments/${a.id}/decision`, { decision, reason: note }, decision === 'approve' ? 'Approved. The team is now assigned.' : 'Proposal declined.').then(() => setNote(''));
  };

  const progress = (a: Assignment, event: string) => {
    if (event === 'cancelled' && note.trim().length < 5) {
      setMsg('Enter a reason in the note field before cancelling (min 5 characters).');
      return;
    }
    run(`/assignments/${a.id}/progress`, { event, note: note.trim() || null, source: 'control_room' }).then(() => setNote(''));
  };

  const create = async () => {
    if (newName.trim().length < 2) {
      setMsg('Enter a team name.');
      return;
    }
    await run('/teams', { name: newName.trim(), kind: newKind }, 'Team created.');
    setNewName('');
  };

  if (loading) return <p role="status" className="text-white/70">Loading teams…</p>;

  return (
    <div className="border border-white/20 p-6 space-y-5">
      <div className="font-manrope text-[#AFDDFF] text-[13px]">[ RESPONSE_TEAMS ]</div>
      <p className="text-[12px] text-white/60">
        Suggestions never dispatch anything. A proposal becomes an assignment only when a different authorised person approves it.
        Field progress below is recorded by control-room staff (radio or phone check-in) with a system timestamp.
      </p>

      <label className="block text-[11px] text-white/70">
        Note / reason for the next action
        <input
          aria-label="Action note"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={1000}
          className="block w-full bg-black border border-white/25 px-2 py-1.5 text-[12px]"
        />
      </label>
      {msg && <p role="status" className="text-[12px] text-[#AFDDFF]">{msg}</p>}

      <section aria-label="Awaiting approval" className="space-y-2">
        <h3 className="font-manrope text-[12px] uppercase text-white/80">Awaiting approval ({pending.length})</h3>
        {pending.length === 0 && <p className="text-[12px] text-white/50">No proposals are waiting.</p>}
        {pending.map((a) => (
          <div key={a.id} className="border border-white/15 p-3 text-[12px] flex flex-wrap items-center gap-3">
            <span className="font-semibold">{a.team_name}</span>
            <span className="text-white/60">incident {a.incident_id.slice(0, 8)}</span>
            <span className="text-white/80 grow">{a.objective}</span>
            <span className="text-white/50">proposed by {a.proposed_by}</span>
            {canApprove ? (
              <>
                <button type="button" onClick={() => decide(a, 'approve')} className="bg-[#AFDDFF] text-black px-3 py-1">Approve</button>
                <button type="button" onClick={() => decide(a, 'decline')} className="border border-white/30 px-3 py-1">Decline</button>
              </>
            ) : (
              <span className="text-white/50">Approval needs a supervisor or coordinator</span>
            )}
          </div>
        ))}
      </section>

      <div className="overflow-x-auto">
        <table className="w-full text-left font-manrope text-[13px] border border-white/15">
          <caption className="sr-only">Response teams and their current assignments</caption>
          <thead className="bg-white/[0.04] text-white/70">
            <tr>
              <th scope="col" className="p-3">Team</th>
              <th scope="col" className="p-3">Type</th>
              <th scope="col" className="p-3">Status</th>
              <th scope="col" className="p-3">Members</th>
              <th scope="col" className="p-3">Current assignment</th>
              <th scope="col" className="p-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {teams.length === 0 && (
              <tr><td colSpan={6} className="p-4 text-white/50">No teams registered yet.</td></tr>
            )}
            {teams.map((t) => {
              const cur = t.current_assignment;
              return (
                <tr key={t.id} className="border-t border-white/10 align-top">
                  <td className="p-3">{t.name}</td>
                  <td className="p-3">{t.kind}</td>
                  <td className="p-3"><span className={`border px-1.5 py-0.5 uppercase text-[10px] ${statusTone(t.status)}`}>{t.status.replace('_', ' ')}</span></td>
                  <td className="p-3">{t.member_count ?? 'unknown'}</td>
                  <td className="p-3 text-[12px]">
                    {cur ? <>{cur.objective}<div className="text-white/50">incident {cur.incident_id.slice(0, 8)} · {cur.status.replace('_', ' ')}</div></> : '—'}
                  </td>
                  <td className="p-3">
                    <div className="flex flex-wrap gap-1.5">
                      {canProgress && nextFieldEvents(cur).map((e) => (
                        <button key={e} type="button" onClick={() => cur && progress(cur, e)} className="border border-white/30 px-2 py-1 text-[11px] hover:border-[#AFDDFF]">
                          {eventLabel(e)}
                        </button>
                      ))}
                      {canProgress && t.status === 'returning' && (
                        <button type="button" onClick={() => run(`/teams/${t.id}/returned`, undefined, 'Team is available again.')} className="border border-white/30 px-2 py-1 text-[11px]">Confirm returned</button>
                      )}
                      {canApprove && !cur && (t.status === 'available' || t.status === 'unavailable') && (
                        <button
                          type="button"
                          onClick={() => {
                            if (note.trim().length < 5) { setMsg('Enter a reason in the note field (min 5 characters).'); return; }
                            run(`/teams/${t.id}/status`, { status: t.status === 'available' ? 'unavailable' : 'available', reason: note }).then(() => setNote(''));
                          }}
                          className="border border-white/20 px-2 py-1 text-[11px] text-white/70"
                        >
                          Mark {t.status === 'available' ? 'unavailable' : 'available'}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {canManage && (
        <section aria-label="Register team" className="flex flex-wrap items-end gap-2">
          <label className="text-[11px] text-white/70">
            New team name
            <input aria-label="New team name" value={newName} onChange={(e) => setNewName(e.target.value)} maxLength={120} className="block bg-black border border-white/25 px-2 py-1.5 text-[12px]" />
          </label>
          <label className="text-[11px] text-white/70">
            Type
            <select aria-label="New team type" value={newKind} onChange={(e) => setNewKind(e.target.value)} className="block bg-black border border-white/25 px-2 py-1.5 text-[12px]">
              {['rescue', 'medical', 'fire', 'relief', 'engineering', 'other'].map((k) => <option key={k} value={k}>{k}</option>)}
            </select>
          </label>
          <button type="button" onClick={create} className="border border-white/30 px-3 py-1.5 text-[12px] hover:border-[#AFDDFF]">Register team</button>
        </section>
      )}
    </div>
  );
}

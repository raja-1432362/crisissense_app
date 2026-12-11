import { useEffect, useState } from 'react';
import { apiFetch } from '../lib/api';
import { PROPOSE_ROLES, statusTone, type Assignment, type Team } from '../lib/teams';

interface Props {
  incidentId: string;
  assignments: Assignment[];
  role: string | null;
  incidentOpen: boolean;
  onChanged: () => void;
}

/** Propose a team for an incident. Nothing is dispatched until a second person approves it. */
export function IncidentAssignments({ incidentId, assignments, role, incidentOpen, onChanged }: Props) {
  const canPropose = !!role && PROPOSE_ROLES.includes(role) && incidentOpen;
  const [teams, setTeams] = useState<Team[]>([]);
  const [teamId, setTeamId] = useState('');
  const [objective, setObjective] = useState('');
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!canPropose) return;
    apiFetch<{ items: Team[] }>('/teams?status=available')
      .then((r) => setTeams(r.items))
      .catch(() => setTeams([]));
  }, [canPropose, incidentId, assignments.length]);

  const propose = async () => {
    setMsg('');
    if (!teamId || objective.trim().length < 5) {
      setMsg('Choose a team and describe the objective (min 5 characters).');
      return;
    }
    setBusy(true);
    try {
      await apiFetch(`/incidents/${incidentId}/assignments`, {
        method: 'POST',
        body: JSON.stringify({ team_id: teamId, objective }),
      });
      setObjective('');
      setTeamId('');
      setMsg('Proposal recorded. A second authorised person must approve it before anyone is dispatched.');
      onChanged();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Could not record proposal');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-label="Team assignments" className="border border-white/15 p-3 space-y-2">
      <div className="font-manrope text-[#AFDDFF] text-[12px]">[ TEAM_ASSIGNMENTS ]</div>
      {assignments.length === 0 && <p className="text-[12px] text-white/60">No team has been proposed for this incident.</p>}
      <ul className="space-y-1.5">
        {assignments.map((a) => (
          <li key={a.id} className="text-[12px] flex flex-wrap items-center gap-2">
            <span className={`border px-1.5 py-0.5 uppercase text-[10px] ${statusTone(a.status === 'proposed' ? 'x' : a.status)}`}>{a.status.replace('_', ' ')}</span>
            <span className="font-semibold">{a.team_name}</span>
            <span className="text-white/70">{a.objective}</span>
          </li>
        ))}
      </ul>
      {canPropose && (
        <div className="flex flex-wrap items-end gap-2 pt-1">
          <label className="text-[11px] text-white/70">
            Team
            <select
              aria-label="Team to propose"
              value={teamId}
              onChange={(e) => setTeamId(e.target.value)}
              className="block bg-black border border-white/25 px-2 py-1.5 text-[12px] min-w-[180px]"
            >
              <option value="">Select available team…</option>
              {teams.map((t) => (
                <option key={t.id} value={t.id}>{t.name} ({t.kind})</option>
              ))}
            </select>
          </label>
          <label className="text-[11px] text-white/70 grow">
            Objective
            <input
              aria-label="Assignment objective"
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              maxLength={1000}
              className="block w-full bg-black border border-white/25 px-2 py-1.5 text-[12px]"
            />
          </label>
          <button type="button" disabled={busy} onClick={propose} className="border border-white/30 px-3 py-1.5 text-[12px] hover:border-[#AFDDFF] disabled:opacity-50">
            Propose team
          </button>
        </div>
      )}
      {!canPropose && role && PROPOSE_ROLES.includes(role) && !incidentOpen && (
        <p className="text-[11px] text-white/50">Closed or rejected incidents cannot receive new assignments. Reopen first.</p>
      )}
      {msg && <p role="status" className="text-[12px] text-[#AFDDFF]">{msg}</p>}
    </section>
  );
}

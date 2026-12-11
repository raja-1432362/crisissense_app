export interface Assignment {
  id: string;
  incident_id: string;
  team_id: string;
  team_name: string | null;
  status: string;
  objective: string;
  proposed_by: string;
  proposal_source: string;
  decided_by: string | null;
  decision_reason: string | null;
  allowed_next: string[];
  created_at: string | null;
  approved_at: string | null;
  last_update_by: string | null;
  last_update_note: string | null;
  last_update_source: string | null;
}

export interface Team {
  id: string;
  name: string;
  kind: string;
  region: string | null;
  base_label: string | null;
  capabilities: string[];
  member_count: number | null;
  supervisor: string | null;
  status: string;
  status_changed_at: string | null;
  current_assignment: Assignment | null;
}

export const PROPOSE_ROLES = ['operator', 'supervisor', 'coordinator'];
export const APPROVE_ROLES = ['supervisor', 'coordinator'];
export const MANAGE_ROLES = ['coordinator', 'supervisor', 'admin'];

/** Field events a coordinator can record next. "approved" and "declined" are decisions, not field events. */
export function nextFieldEvents(a: Assignment | null): string[] {
  if (!a) return [];
  return a.allowed_next.filter((e) => e !== 'approved' && e !== 'declined');
}

export function eventLabel(e: string): string {
  return ({
    acknowledged: 'Acknowledged',
    en_route: 'En route',
    on_site: 'On site',
    completed: 'Completed',
    cancelled: 'Cancel',
  } as Record<string, string>)[e] ?? e;
}

/** Text label is always shown with the colour so status never relies on colour alone. */
export function statusTone(status: string): string {
  switch (status) {
    case 'available':
      return 'border-emerald-400/60 text-emerald-300';
    case 'unavailable':
      return 'border-white/20 text-white/50';
    case 'returning':
      return 'border-yellow-400/60 text-yellow-300';
    default:
      return 'border-[#AFDDFF]/70 text-[#AFDDFF]';
  }
}

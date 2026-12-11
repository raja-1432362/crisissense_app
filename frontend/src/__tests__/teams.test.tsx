import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { IncidentAssignments } from '../components/IncidentAssignments';
import { TeamsPanel } from '../components/TeamsPanel';
import { apiFetch } from '../lib/api';
import { nextFieldEvents, type Assignment, type Team } from '../lib/teams';

vi.mock('../lib/api', () => ({ apiFetch: vi.fn() }));
const mockFetch = vi.mocked(apiFetch);

const assignment = (over: Partial<Assignment> = {}): Assignment => ({
  id: 'a1', incident_id: 'incident-12345678', team_id: 't1', team_name: 'Alpha', status: 'proposed', objective: 'Evacuate family',
  proposed_by: 'operator', proposal_source: 'operator', decided_by: null, decision_reason: null, allowed_next: ['approved', 'declined', 'cancelled'],
  created_at: null, approved_at: null, last_update_by: null, last_update_note: null, last_update_source: null, ...over,
});
const team = (over: Partial<Team> = {}): Team => ({
  id: 't1', name: 'Alpha', kind: 'rescue', region: null, base_label: null, capabilities: [], member_count: null, supervisor: null,
  status: 'available', status_changed_at: null, current_assignment: null, ...over,
});

function route(teams: Team[], pending: Assignment[]) {
  mockFetch.mockImplementation(async (path: string) => {
    if (path.startsWith('/teams')) return { items: teams } as never;
    if (path.startsWith('/assignments')) return { items: pending } as never;
    return {} as never;
  });
}

beforeEach(() => {
  mockFetch.mockReset(); // braces: a returned function would be run by vitest as a cleanup hook
});

describe('team helpers', () => {
  it('offers only field events, never approval decisions', () => {
    expect(nextFieldEvents(assignment())).toEqual(['cancelled']);
    expect(nextFieldEvents(assignment({ status: 'on_site', allowed_next: ['completed', 'cancelled'] }))).toEqual(['completed', 'cancelled']);
    expect(nextFieldEvents(null)).toEqual([]);
  });
});

describe('TeamsPanel', () => {
  it('shows unknown member counts as "unknown", never as 0', async () => {
    route([team()], []);
    render(<TeamsPanel role="operator" />);
    expect(await screen.findByText('Alpha')).toBeInTheDocument();
    expect(screen.getByText('unknown')).toBeInTheDocument();
  });

  it('only supervisors/coordinators get Approve; operators are told approval needs another role', async () => {
    route([team()], [assignment()]);
    const { unmount } = render(<TeamsPanel role="operator" />);
    await screen.findByText(/proposed by operator/);
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull();
    expect(screen.getByText(/needs a supervisor or coordinator/)).toBeInTheDocument();
    unmount();
    render(<TeamsPanel role="supervisor" />);
    expect(await screen.findByRole('button', { name: 'Approve' })).toBeInTheDocument();
  });

  it('does not call the API to approve without a reason, then sends it with one', async () => {
    route([team()], [assignment()]);
    render(<TeamsPanel role="supervisor" />);
    fireEvent.click(await screen.findByRole('button', { name: 'Approve' }));
    expect(await screen.findByText(/Enter a reason/)).toBeInTheDocument();
    expect(mockFetch.mock.calls.some(([p]) => String(p).includes('/decision'))).toBe(false);

    fireEvent.change(screen.getByLabelText('Action note'), { target: { value: 'Road is clear for this team' } });
    fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
    await waitFor(() => {
      const call = mockFetch.mock.calls.find(([p]) => String(p).includes('/assignments/a1/decision'));
      expect(call).toBeTruthy();
      expect(JSON.parse(String((call![1] as RequestInit).body))).toEqual({ decision: 'approve', reason: 'Road is clear for this team' });
    });
  });

  it('surfaces the server four-eyes error instead of pretending success', async () => {
    route([team()], [assignment({ proposed_by: 'supervisor' })]);
    mockFetch.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (opts?.method === 'POST') throw new Error('Four-eyes rule: the approver must differ from the proposer');
      return (path.startsWith('/teams') ? { items: [team()] } : { items: [assignment({ proposed_by: 'supervisor' })] }) as never;
    });
    render(<TeamsPanel role="supervisor" />);
    fireEvent.change(await screen.findByLabelText('Action note'), { target: { value: 'Approving my own proposal' } });
    fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
    expect(await screen.findByText(/Four-eyes rule/)).toBeInTheDocument();
    expect(screen.queryByText(/Approved\. The team is now assigned/)).toBeNull();
  });

  it('hides team registration from operators', async () => {
    route([], []);
    render(<TeamsPanel role="operator" />);
    await screen.findByText(/No teams registered yet/);
    expect(screen.queryByRole('button', { name: 'Register team' })).toBeNull();
  });
});

describe('IncidentAssignments', () => {
  it('validates input locally and records a proposal with the right payload', async () => {
    mockFetch.mockImplementation(async (path: string) => (path.startsWith('/teams') ? { items: [team()] } : {}) as never);
    const onChanged = vi.fn();
    render(<IncidentAssignments incidentId="inc1" assignments={[]} role="operator" incidentOpen onChanged={onChanged} />);
    await screen.findByRole('option', { name: /Alpha/ });
    fireEvent.click(screen.getByRole('button', { name: 'Propose team' }));
    expect(await screen.findByText(/Choose a team/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Team to propose'), { target: { value: 't1' } });
    fireEvent.change(screen.getByLabelText('Assignment objective'), { target: { value: 'Rescue stranded family' } });
    fireEvent.click(screen.getByRole('button', { name: 'Propose team' }));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    const call = mockFetch.mock.calls.find(([p]) => String(p) === '/incidents/inc1/assignments')!;
    expect(JSON.parse(String((call[1] as RequestInit).body))).toEqual({ team_id: 't1', objective: 'Rescue stranded family' });
    expect(screen.getByText(/second authorised person must approve/)).toBeInTheDocument();
  });

  it('shows no proposal form for auditors or closed incidents', () => {
    mockFetch.mockResolvedValue({ items: [] } as never);
    const { unmount } = render(<IncidentAssignments incidentId="i" assignments={[assignment()]} role="auditor" incidentOpen onChanged={() => {}} />);
    expect(screen.queryByRole('button', { name: 'Propose team' })).toBeNull();
    expect(screen.getByText('Alpha')).toBeInTheDocument();
    unmount();
    render(<IncidentAssignments incidentId="i" assignments={[]} role="operator" incidentOpen={false} onChanged={() => {}} />);
    expect(screen.queryByRole('button', { name: 'Propose team' })).toBeNull();
    expect(screen.getByText(/Reopen first/)).toBeInTheDocument();
  });
});

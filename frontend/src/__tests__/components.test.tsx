import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { PageShell } from '../components/PageShell';
import { TopNav } from '../components/TopNav';
import LandingPage from '../pages/LandingPage';

vi.mock('../lib/api', () => ({
  api: vi.fn().mockResolvedValue({}),
  apiFetch: vi.fn().mockResolvedValue({}),
  getAuth: () => ({ token: null, user: null, role: null }),
}));

describe('CrisisSense UI & Accessibility', () => {
  it('renders TopNav with primary navigation items and online status', () => {
    render(
      <MemoryRouter>
        <TopNav />
      </MemoryRouter>,
    );
    expect(screen.getByText('CRISISSENSE // IN')).toBeInTheDocument();
    expect(screen.getAllByText('CITIZEN_REPORT').length).toBeGreaterThan(0);
    expect(screen.getAllByText('CONTROL_ROOM').length).toBeGreaterThan(0);
    expect(screen.getAllByText('LIVE_MAP').length).toBeGreaterThan(0);
    expect(screen.getAllByText('TRUST_CENTER').length).toBeGreaterThan(0);
  });

  it('renders LandingPage hero heading and primary CTA', () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/Rapid Triage\. Verified Relief\./i);
    expect(screen.getByRole('button', { name: /Report an Emergency/i })).toBeInTheDocument();
  });

  it('renders PageShell with accessible main landmark and heading', () => {
    render(
      <MemoryRouter>
        <PageShell title="Test Command" tag="[ TEST ]" subtitle="Operational subtitle">
          <div>Panel content</div>
        </PageShell>
      </MemoryRouter>,
    );
    expect(screen.getByRole('main')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Test Command' })).toBeInTheDocument();
    expect(screen.getByText('Panel content')).toBeInTheDocument();
  });
});

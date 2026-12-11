import { h, $, announce, applyPrefs, prefsControls } from './dom.js';

const API = '/api/v1';
const S = { token: sessionStorage.getItem('cs-token'), role: sessionStorage.getItem('cs-role'), user: sessionStorage.getItem('cs-user'),
  tab: 'queue', sim: false, filters: {}, items: [], sel: null, detail: null, poll: null };
applyPrefs();

async function api(path, opts = {}) {
  const r = await fetch(API + path, { ...opts, headers: { 'Content-Type': 'application/json', ...(S.token ? { Authorization: 'Bearer ' + S.token } : {}), ...(opts.headers || {}) } });
  if (r.status === 401 && S.token) {
    const draft = $('#reason')?.value;
    if (draft) sessionStorage.setItem('cs-unsaved-note', draft);
    logout();
    throw new Error('Session expired. Your unsaved note was preserved locally; sign in again.');
  }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Request failed (' + r.status + ')');
  return body;
}
function logout() { const note = sessionStorage.getItem('cs-unsaved-note'); sessionStorage.clear(); if (note) sessionStorage.setItem('cs-unsaved-note', note); S.token = null; clearInterval(S.poll); async function approvalsView() {
  const a = await api('/approvals?status=pending');
  $('#view').replaceChildren(h('div', { class: 'card' }, h('h2', {}, 'Pending four-eyes approvals'),
    a.items.length ? h('ul', { class: 'plain' }, a.items.map((x) => h('li', { class: 'card' },
      `${x.action} · ${x.entity_type} ${x.entity_id.slice(0, 8)} -> ${x.proposed_value || ''} · requested by ${x.requested_by} · reason: ${x.reason}`,
      S.role === 'supervisor' && x.requested_by !== S.user ? h('div', { class: 'row' },
        h('button', { type: 'button', class: 'primary', onclick: async () => { await api(`/approvals/${x.id}/decision`, { method: 'POST', body: JSON.stringify({ decision: 'approve', reason: 'Supervisor approved via control room' }) }); approvalsView(); } }, 'Approve'),
        h('button', { type: 'button', onclick: async () => { await api(`/approvals/${x.id}/decision`, { method: 'POST', body: JSON.stringify({ decision: 'reject', reason: 'Supervisor rejected via control room' }) }); approvalsView(); } }, 'Reject')) : null)))
      : h('p', { class: 'hint' }, 'No pending four-eyes approvals.')));
}

async function handoversView() {
  const hlist = await api('/handovers');
  const sum = h('textarea', { id: 'ho-sum', placeholder: 'Open critical/high summary and operator notes...' });
  const shift = h('input', { type: 'text', id: 'ho-shift', value: 'Day-to-Night' });
  $('#view').replaceChildren(
    h('form', { class: 'card', onsubmit: async (e) => { e.preventDefault(); await api('/handovers', { method: 'POST', body: JSON.stringify({ shift: shift.value, summary: sum.value }) }); handoversView(); } },
      h('h2', {}, 'Create shift handover'), h('label', { for: 'ho-shift' }, 'Shift'), shift, h('label', { for: 'ho-sum' }, 'Summary'), sum, h('button', { class: 'primary', type: 'submit' }, 'Submit handover')),
    h('div', { class: 'card' }, h('h2', {}, 'Recent handovers'),
      h('ul', { class: 'plain' }, hlist.items.map((x) => h('li', { class: 'card' }, `${x.shift} · from ${x.from_account} · open critical/high: ${x.open_critical_ids.length} · ${x.summary}`,
        x.acknowledged_by ? h('small', {}, ` (Ack by ${x.acknowledged_by})`) : h('button', { type: 'button', onclick: async () => { await api(`/handovers/${x.id}/acknowledge`, { method: 'POST' }); handoversView(); } }, 'Acknowledge'))))));
}

async function adminView() {
  const [users, health, cfgs] = await Promise.all([api('/admin/users'), api('/admin/integrations'), api('/admin/config')]);
  $('#view').replaceChildren(
    h('div', { class: 'card' }, h('h2', {}, 'Integration health'), ...Object.entries(health).map(([k, v]) => kv(k, `${v.status}`))),
    h('div', { class: 'card' }, h('h2', {}, 'Staff & access review'),
      h('ul', {}, users.items.map((u) => h('li', {}, `${u.username} (${u.role}, scope: ${u.scope_region || '*'}, MFA: ${u.mfa_enrolled}, active: ${u.active})`)))),
    h('div', { class: 'card' }, h('h2', {}, 'Configuration versions'),
      cfgs.items.length ? h('ul', {}, cfgs.items.map((c) => h('li', {}, `${c.kind} v${c.version} · ${c.status} (author: ${c.author})`))) : h('p', { class: 'hint' }, 'No configuration versions recorded yet.')));
}

shell(); }

const badge = (p) => h('span', { class: 'badge b-' + p }, { critical: '▲▲ Critical', high: '▲ High', medium: '● Medium', low: '○ Low' }[p] || p);

function shell() {
  $('#top').replaceChildren(h('h1', {}, 'CrisisSense control room'), h('div', { class: 'tools' }, ...prefsControls(),
    S.token ? [h('span', {}, `${S.user} (${S.role})`), h('button', { type: 'button', onclick: () => { api('/auth/logout', { method: 'POST' }).catch(() => {}); logout(); } }, 'Sign out')] : null));
  if (!S.token) return loginView();
  const tabs = [['queue', 'Queue'], ['map', 'Map'], ['resources', 'Resources']];
  if (['operator', 'supervisor'].includes(S.role)) tabs.push(['approvals', 'Approvals'], ['handovers', 'Handovers']);
  if (['admin', 'auditor', 'supervisor'].includes(S.role)) tabs.push(['quality', 'Quality & Reliability'], ['audit', 'Audit trail']);
  if (S.role === 'admin') tabs.push(['admin', 'Admin Governance']);
  $('#main').replaceChildren(
    h('nav', { class: 'tabs', 'aria-label': 'Sections' }, tabs.map(([k, label]) => h('button', { type: 'button', role: 'tab', 'aria-selected': String(S.tab === k), onclick: () => { S.tab = k; async function approvalsView() {
  const a = await api('/approvals?status=pending');
  $('#view').replaceChildren(h('div', { class: 'card' }, h('h2', {}, 'Pending four-eyes approvals'),
    a.items.length ? h('ul', { class: 'plain' }, a.items.map((x) => h('li', { class: 'card' },
      `${x.action} · ${x.entity_type} ${x.entity_id.slice(0, 8)} -> ${x.proposed_value || ''} · requested by ${x.requested_by} · reason: ${x.reason}`,
      S.role === 'supervisor' && x.requested_by !== S.user ? h('div', { class: 'row' },
        h('button', { type: 'button', class: 'primary', onclick: async () => { await api(`/approvals/${x.id}/decision`, { method: 'POST', body: JSON.stringify({ decision: 'approve', reason: 'Supervisor approved via control room' }) }); approvalsView(); } }, 'Approve'),
        h('button', { type: 'button', onclick: async () => { await api(`/approvals/${x.id}/decision`, { method: 'POST', body: JSON.stringify({ decision: 'reject', reason: 'Supervisor rejected via control room' }) }); approvalsView(); } }, 'Reject')) : null)))
      : h('p', { class: 'hint' }, 'No pending four-eyes approvals.')));
}

async function handoversView() {
  const hlist = await api('/handovers');
  const sum = h('textarea', { id: 'ho-sum', placeholder: 'Open critical/high summary and operator notes...' });
  const shift = h('input', { type: 'text', id: 'ho-shift', value: 'Day-to-Night' });
  $('#view').replaceChildren(
    h('form', { class: 'card', onsubmit: async (e) => { e.preventDefault(); await api('/handovers', { method: 'POST', body: JSON.stringify({ shift: shift.value, summary: sum.value }) }); handoversView(); } },
      h('h2', {}, 'Create shift handover'), h('label', { for: 'ho-shift' }, 'Shift'), shift, h('label', { for: 'ho-sum' }, 'Summary'), sum, h('button', { class: 'primary', type: 'submit' }, 'Submit handover')),
    h('div', { class: 'card' }, h('h2', {}, 'Recent handovers'),
      h('ul', { class: 'plain' }, hlist.items.map((x) => h('li', { class: 'card' }, `${x.shift} · from ${x.from_account} · open critical/high: ${x.open_critical_ids.length} · ${x.summary}`,
        x.acknowledged_by ? h('small', {}, ` (Ack by ${x.acknowledged_by})`) : h('button', { type: 'button', onclick: async () => { await api(`/handovers/${x.id}/acknowledge`, { method: 'POST' }); handoversView(); } }, 'Acknowledge'))))));
}

async function adminView() {
  const [users, health, cfgs] = await Promise.all([api('/admin/users'), api('/admin/integrations'), api('/admin/config')]);
  $('#view').replaceChildren(
    h('div', { class: 'card' }, h('h2', {}, 'Integration health'), ...Object.entries(health).map(([k, v]) => kv(k, `${v.status}`))),
    h('div', { class: 'card' }, h('h2', {}, 'Staff & access review'),
      h('ul', {}, users.items.map((u) => h('li', {}, `${u.username} (${u.role}, scope: ${u.scope_region || '*'}, MFA: ${u.mfa_enrolled}, active: ${u.active})`)))),
    h('div', { class: 'card' }, h('h2', {}, 'Configuration versions'),
      cfgs.items.length ? h('ul', {}, cfgs.items.map((c) => h('li', {}, `${c.kind} v${c.version} · ${c.status} (author: ${c.author})`))) : h('p', { class: 'hint' }, 'No configuration versions recorded yet.')));
}

shell(); } }, label))),
    h('div', { id: 'view' }));
  ({ queue: queueView, map: mapView, resources: resourcesView, approvals: approvalsView, handovers: handoversView, quality: qualityView, audit: auditView, admin: adminView }[S.tab])();
  clearInterval(S.poll);
  if (['queue', 'map'].includes(S.tab)) S.poll = setInterval(() => loadQueue(true), 10000);
}

function loginView() {
  const err = h('p', { role: 'alert', class: 'hint' });
  let challengeToken = null;
  const otpRow = h('div', { id: 'otp-row' }, h('label', { for: 'o' }, 'One-time code (required for MFA accounts)'), h('input', { type: 'text', id: 'o', inputmode: 'numeric', autocomplete: 'one-time-code' }));
  $('#main').replaceChildren(h('form', { class: 'card', style: 'max-width:26rem;margin:2rem auto', onsubmit: async (e) => {
    e.preventDefault();
    try {
      const b = challengeToken
        ? await api('/auth/mfa/verify', { method: 'POST', body: JSON.stringify({ challenge_token: challengeToken, code: $('#o').value }) })
        : await api('/auth/login', { method: 'POST', body: JSON.stringify({ username: $('#u').value, password: $('#p').value, otp: $('#o').value || null }) });
      if (b.mfa_required) { challengeToken = b.challenge_token; err.textContent = 'Enter your 6-digit MFA code to finish signing in.'; $('#o').focus(); return; }
      Object.assign(S, { token: b.token, role: b.role, user: b.username });
      sessionStorage.setItem('cs-token', b.token); sessionStorage.setItem('cs-role', b.role); sessionStorage.setItem('cs-user', b.username); async function approvalsView() {
  const a = await api('/approvals?status=pending');
  $('#view').replaceChildren(h('div', { class: 'card' }, h('h2', {}, 'Pending four-eyes approvals'),
    a.items.length ? h('ul', { class: 'plain' }, a.items.map((x) => h('li', { class: 'card' },
      `${x.action} · ${x.entity_type} ${x.entity_id.slice(0, 8)} -> ${x.proposed_value || ''} · requested by ${x.requested_by} · reason: ${x.reason}`,
      S.role === 'supervisor' && x.requested_by !== S.user ? h('div', { class: 'row' },
        h('button', { type: 'button', class: 'primary', onclick: async () => { await api(`/approvals/${x.id}/decision`, { method: 'POST', body: JSON.stringify({ decision: 'approve', reason: 'Supervisor approved via control room' }) }); approvalsView(); } }, 'Approve'),
        h('button', { type: 'button', onclick: async () => { await api(`/approvals/${x.id}/decision`, { method: 'POST', body: JSON.stringify({ decision: 'reject', reason: 'Supervisor rejected via control room' }) }); approvalsView(); } }, 'Reject')) : null)))
      : h('p', { class: 'hint' }, 'No pending four-eyes approvals.')));
}

async function handoversView() {
  const hlist = await api('/handovers');
  const sum = h('textarea', { id: 'ho-sum', placeholder: 'Open critical/high summary and operator notes...' });
  const shift = h('input', { type: 'text', id: 'ho-shift', value: 'Day-to-Night' });
  $('#view').replaceChildren(
    h('form', { class: 'card', onsubmit: async (e) => { e.preventDefault(); await api('/handovers', { method: 'POST', body: JSON.stringify({ shift: shift.value, summary: sum.value }) }); handoversView(); } },
      h('h2', {}, 'Create shift handover'), h('label', { for: 'ho-shift' }, 'Shift'), shift, h('label', { for: 'ho-sum' }, 'Summary'), sum, h('button', { class: 'primary', type: 'submit' }, 'Submit handover')),
    h('div', { class: 'card' }, h('h2', {}, 'Recent handovers'),
      h('ul', { class: 'plain' }, hlist.items.map((x) => h('li', { class: 'card' }, `${x.shift} · from ${x.from_account} · open critical/high: ${x.open_critical_ids.length} · ${x.summary}`,
        x.acknowledged_by ? h('small', {}, ` (Ack by ${x.acknowledged_by})`) : h('button', { type: 'button', onclick: async () => { await api(`/handovers/${x.id}/acknowledge`, { method: 'POST' }); handoversView(); } }, 'Acknowledge'))))));
}

async function adminView() {
  const [users, health, cfgs] = await Promise.all([api('/admin/users'), api('/admin/integrations'), api('/admin/config')]);
  $('#view').replaceChildren(
    h('div', { class: 'card' }, h('h2', {}, 'Integration health'), ...Object.entries(health).map(([k, v]) => kv(k, `${v.status}`))),
    h('div', { class: 'card' }, h('h2', {}, 'Staff & access review'),
      h('ul', {}, users.items.map((u) => h('li', {}, `${u.username} (${u.role}, scope: ${u.scope_region || '*'}, MFA: ${u.mfa_enrolled}, active: ${u.active})`)))),
    h('div', { class: 'card' }, h('h2', {}, 'Configuration versions'),
      cfgs.items.length ? h('ul', {}, cfgs.items.map((c) => h('li', {}, `${c.kind} v${c.version} · ${c.status} (author: ${c.author})`))) : h('p', { class: 'hint' }, 'No configuration versions recorded yet.')));
}

shell();
    } catch (x) { err.textContent = x.message; }
  } }, h('h2', {}, 'Sign in'),
  h('label', { for: 'u' }, 'Username'), h('input', { type: 'text', id: 'u', autocomplete: 'username', required: true }),
  h('label', { for: 'p' }, 'Password'), h('input', { type: 'password', id: 'p', autocomplete: 'current-password', required: true }),
  otpRow, err, h('button', { class: 'primary', type: 'submit' }, 'Sign in')));
}

async function loadQueue(quiet) {
  try {
    const q = new URLSearchParams({ simulated: S.sim, ...Object.fromEntries(Object.entries(S.filters).filter(([, v]) => v)) });
    const before = S.items.length;
    S.items = (await api('/incidents?' + q)).items;
    if (quiet && S.items.length > before) announce('New report received');
    if (S.tab === 'queue') renderList(); else if (S.tab === 'map') drawMap();
  } catch (e) { if (!quiet) $('#view').prepend(h('p', { role: 'alert' }, e.message)); }
}

function queueView() {
  const f = (name, label, opts) => h('div', {}, h('label', { for: 'f-' + name }, label),
    h('select', { id: 'f-' + name, onchange: (e) => { S.filters[name] = e.target.value; loadQueue(); } }, [['', 'Any'], ...opts.map((o) => [o, o])].map(([v, l]) => h('option', { value: v, selected: S.filters[name] === v }, l))));
  $('#view').replaceChildren(h('div', { class: 'grid' },
    h('section', { 'aria-label': 'Incident queue' },
      h('div', { class: 'card' },
        h('label', {}, h('input', { type: 'checkbox', checked: S.sim, onchange: (e) => { S.sim = e.target.checked; S.sel = null; S.detail = null; loadQueue(); renderDetail(); } }), ' Show training / simulated incidents'),
        f('priority', 'Priority', ['critical', 'high', 'medium', 'low']), f('status', 'Status', ['new', 'triage', 'needs_verification', 'confirmed', 'monitoring', 'referred', 'closed', 'rejected']),
        f('category', 'Category', ['flood', 'cyclone', 'fire', 'medical', 'collapse', 'transport', 'other', 'unknown'])),
      h('ul', { class: 'plain', id: 'inc-list' })),
    h('section', { id: 'detail', 'aria-label': 'Incident detail', tabindex: '-1' }, h('p', { class: 'hint' }, 'Select an incident.'))));
  loadQueue();
}

function renderList() {
  const ul = $('#inc-list'); if (!ul) return;
  ul.replaceChildren(...(S.items.length ? S.items.map((i) => h('li', {}, h('button', { type: 'button', class: 'inc' + (i.is_simulated ? ' sim' : ''), 'aria-current': String(S.sel === i.id), onclick: () => openIncident(i.id) },
    badge(i.priority), ' ', i.is_simulated ? h('span', { class: 'sim-flag' }, 'SIMULATED') : null, ' ', h('strong', {}, i.category), ' · ', i.status,
    h('div', {}, i.snippet), h('small', {}, `${i.location?.label || 'Location unresolved'} (${i.location?.status || 'unresolved'}) · ${new Date(i.received_at).toLocaleString()} · verification: ${i.verification}${i.needs_human_verification ? ' · NEEDS HUMAN VERIFICATION' : ''}`)))) : [h('li', { class: 'hint' }, 'No incidents match.')]));
}

async function openIncident(id) {
  S.sel = id; renderList();
  try { S.detail = await api('/incidents/' + id); renderDetail(); $('#detail')?.focus(); } catch (e) { announce(e.message); }
}

function kv(k, v) { return h('div', { class: 'metric' }, h('span', {}, k), h('strong', {}, v ?? '–')); }

async function renderDetail() {
  const box = $('#detail'); if (!box) return;
  const d = S.detail;
  if (!d) { box.replaceChildren(h('p', { class: 'hint' }, 'Select an incident.')); return; }
  const canAct = ['operator', 'supervisor'].includes(S.role);
  const reason = h('textarea', { id: 'reason', style: 'min-height:4rem', 'aria-describedby': 'rh' });
  const savedDraft = sessionStorage.getItem('cs-unsaved-note');
  if (savedDraft) { reason.value = savedDraft; sessionStorage.removeItem('cs-unsaved-note'); }
  const msg = h('p', { role: 'alert', class: 'hint' });
  const act = (kind, valueEl) => async () => {
    if (reason.value.trim().length < 5) { msg.textContent = 'Enter a reason (at least 5 characters). Every consequential change is audited.'; reason.focus(); return; }
    try { const res = await api(`/incidents/${d.id}/decisions`, { method: 'POST', body: JSON.stringify({ kind, value: valueEl ? valueEl.value : null, reason: reason.value, expected_version: d.version }) });
      reason.value = ''; await loadQueue(true); await openIncident(d.id); announce(res.pending_approval ? 'Submitted for four-eyes approval' : 'Saved'); } catch (e) { msg.textContent = e.message; }
  };
  const sel = (id, opts, cur) => h('select', { id, 'aria-label': id }, opts.map((o) => h('option', { value: o, selected: o === cur }, o)));
  const pr = sel('s-pr', ['critical', 'high', 'medium', 'low'], d.priority), ss = sel('s-st', ['new', 'triage', 'needs_verification', 'confirmed', 'monitoring', 'referred', 'closed', 'rejected'], d.status);
  const vs = sel('s-vr', ['Corroborated', 'Partially corroborated', 'Unverified', 'Conflicting evidence', 'Known misinformation match'], d.verification);
  const ex = d.extraction;
  box.replaceChildren(h('div', { class: 'card' },
    h('h2', {}, badge(d.priority), ' ', d.category, ' ', d.is_simulated ? h('span', { class: 'sim-flag' }, 'SIMULATED, TRAINING ONLY') : null),
    h('p', { class: 'hint' }, `Incident ${d.id} · version ${d.version} · received ${new Date(d.received_at).toLocaleString()} · persisted in ${d.persist_ms} ms`),
    d.needs_human_verification ? h('div', { class: 'banner warn' }, 'Needs human verification') : null,
    h('h3', {}, 'Original report (unaltered)'), h('blockquote', { lang: d.language === 'bn-Latn' ? 'bn-Latn' : undefined }, d.original_text ?? '[hidden for auditor role]'),
    d.for_other ? h('p', {}, 'Reported on behalf of another person.') : null,
    h('h3', {}, 'Extracted facts'), ex ? h('div', {}, kv('Provider', ex.provider), kv('Affected people', ex.affected_people_count), kv('Trapped people', ex.trapped_people_count),
      kv('Injured people', ex.injured_people_count), kv('Vulnerable', (ex.vulnerable_people || []).join(', ') || 'none stated'), kv('Uncertainty', (ex.uncertainty || []).join('; ') || 'none flagged'),
      kv('Suggested follow-up', (ex.follow_up_questions || []).join(' | '))) : h('p', { class: 'hint' }, 'Not available yet (AI/rules enrichment pending or hidden).'),
    h('p', { class: 'hint' }, 'Pipeline stages: ' + Object.entries(d.stages || {}).map(([k, v]) => `${k}=${v}`).join(', ')),
    h('h3', {}, 'Locations and provenance'),
    h('div', { style: 'overflow-x:auto' }, h('table', {}, h('thead', {}, h('tr', {}, ['Role', 'Label', 'Status', 'Method', 'Precise pin?', 'Radius', 'Confidence', 'Current?'].map((x) => h('th', { scope: 'col' }, x)))),
      h('tbody', {}, d.locations.map((l) => h('tr', {}, h('td', {}, l.role), h('td', {}, l.label || l.raw_clue || '–'), h('td', {}, l.status), h('td', {}, l.method), h('td', {}, l.precise ? 'yes' : 'no (approximate or none)'),
        h('td', {}, l.radius_m ? Math.round(l.radius_m) + ' m' : '–'), h('td', {}, l.confidence), h('td', {}, l.created_at === d.locations.filter((z) => z.role === l.role).at(-1).created_at ? 'current' : 'earlier')))))),
    h('h3', {}, 'Priority history'), h('ul', {}, d.priority_history.map((p) => h('li', {}, `${new Date(p.at).toLocaleTimeString()}: ${p.proposed} → ${p.final} by ${p.actor}. Rules: ${p.rules.join(', ')}.${p.reason ? ' Reason: ' + p.reason : ''}`))),
    h('h3', {}, 'Evidence verification'), d.verification_runs.length ? h('ul', {}, d.verification_runs.map((v) => h('li', {}, `${v.operator_status ? v.operator_status + ' (operator override of ' + v.status + '; reason: ' + v.operator_reason + ')' : v.status}`, v.error ? ` · note: ${v.error}` : '', ' · claims: ' + v.claims.length, ' · sources: ' + v.findings.length))) : h('p', { class: 'hint' }, 'Pending. Urgent triage does not wait for verification.'),
    h('p', { class: 'hint' }, 'Unverified means no adequate evidence was found. It is not a finding that the report is false.'),
    h('h3', {}, 'Possible duplicates (suggestions only)'), d.duplicates.length ? h('ul', { class: 'plain' }, d.duplicates.map((x) => h('li', { class: 'card' }, `Incident ${x.incident_id.slice(0, 8)} · score ${x.score} · ${x.rationale.distance_m} m apart · text similarity ${x.rationale.text_similarity} · status: ${x.status}`,
      canAct && x.status === 'suggested' ? h('div', { class: 'row' }, ...['approve', 'reject'].map((dec) => h('button', { type: 'button', onclick: async () => {
        if (reason.value.trim().length < 5) { msg.textContent = 'Enter a reason first.'; reason.focus(); return; }
        try { await api(`/incidents/${d.id}/duplicate-links`, { method: 'POST', body: JSON.stringify({ link_id: x.id, decision: dec, reason: reason.value }) }); reason.value = ''; openIncident(d.id); } catch (e) { msg.textContent = e.message; } } }, dec === 'approve' ? 'Link as duplicate' : 'Not a duplicate'))) : null))) : h('p', { class: 'hint' }, 'None suggested. Reports without a confirmed incident location are never matched.'),
    d.media.length ? h('p', {}, `Media attached: ${d.media.length} (scan status: ${d.media.map((m) => m.scan_status).join(', ')})`) : null,
    canAct ? h('div', { class: 'row', style: 'margin:.5rem 0' },
      d.claimed_by ? h('span', { class: 'badge' }, `Claimed by: ${d.claimed_by}`) : null,
      d.claimed_by === S.user || (d.claimed_by && S.role === 'supervisor')
        ? h('button', { type: 'button', onclick: async () => { await api(`/incidents/${d.id}/release`, { method: 'POST' }); openIncident(d.id); } }, 'Release claim')
        : (!d.claimed_by ? h('button', { type: 'button', onclick: async () => { await api(`/incidents/${d.id}/claim`, { method: 'POST' }); openIncident(d.id); } }, 'Claim incident') : null)) : null,
    d.pending_approvals?.length ? h('div', { class: 'banner warn' }, `Pending four-eyes approval: ${d.pending_approvals.map((a) => `${a.action} -> ${a.proposed_value} (by ${a.requested_by})`).join('; ')}`) : null,
    d.updates?.length ? h('div', {}, h('h3', {}, 'Citizen updates'), h('ul', {}, d.updates.map((u) => h('li', {}, `[${u.kind}] ${u.text} (${new Date(u.at).toLocaleString()})`)))) : null,
    d.timeline?.length ? h('div', {}, h('h3', {}, 'Unified timeline'), h('ul', {}, d.timeline.map((t) => h('li', {}, `${new Date(t.at).toLocaleTimeString()} · ${t.kind} (${t.actor}): ${t.text}`)))) : null,
    canAct ? h('div', { class: 'card' }, h('h3', {}, 'Decisions'),
      h('label', { for: 'reason' }, 'Reason (required, recorded in the audit trail)'), h('p', { class: 'hint', id: 'rh' }, 'A decision records what a person decided. It does not dispatch anyone.'), reason, msg,
      h('div', { class: 'row' }, h('label', { for: 's-pr' }, 'Priority'), pr, h('button', { type: 'button', onclick: act('priority', pr) }, 'Override priority')),
      h('div', { class: 'row' }, h('label', { for: 's-st' }, 'Status'), ss, h('button', { type: 'button', onclick: act('status', ss) }, 'Set status')),
      h('div', { class: 'row' }, h('label', { for: 's-vr' }, 'Verification'), vs, h('button', { type: 'button', onclick: act('verification', vs) }, 'Override verification')),
      h('div', { class: 'row' },
        h('button', { type: 'button', onclick: async () => {
          if (reason.value.trim().length < 2) { msg.textContent = 'Enter clarification message above.'; return; }
          await api(`/incidents/${d.id}/clarifications`, { method: 'POST', body: JSON.stringify({ text: reason.value }) });
          reason.value = ''; openIncident(d.id);
        } }, 'Send clarification to citizen'),
        h('button', { type: 'button', onclick: act('note', null) }, 'Add note'))) : null,
    h('div', { id: 'sugg' }, h('button', { type: 'button', onclick: async () => {
      const s = await api(`/incidents/${d.id}/resource-suggestions`);
      $('#sugg').replaceChildren(h('p', { class: 'hint' }, s.dispatch + (s.location_grounded ? '' : ' Incident location is not confirmed, so no distances are shown.')),
        h('ul', {}, s.items.map((r) => h('li', {}, `${r.name} (${r.type}) · ${r.availability}${r.capacity != null ? ', capacity ' + r.capacity : ''}${r.distance_km != null ? ' · ' + r.distance_km + ' km' : ''} · source: ${r.source}`, r.caveat ? h('strong', {}, ' ⚠ ' + r.caveat) : null))));
    } }, 'Show resource suggestions'))));
}

function mapView() {
  $('#view').replaceChildren(h('div', { class: 'card' }, h('p', { class: 'hint' }, 'Rough overview of West Bengal. Dashed circles are approximate areas, solid dots are confirmed points. The incident list is the accessible alternative with full text locations.'),
    h('svg', { class: 'map', viewBox: '0 0 600 700', role: 'img', 'aria-label': 'Map of incidents in West Bengal' }), h('div', { id: 'maplist' })));
  loadQueue();
}
function drawMap() {
  const svg = $('svg.map'); if (!svg) return;
  const NS = 'http://www.w3.org/2000/svg', proj = (lat, lon) => [((lon - 85.8) / 4.2) * 600, ((27.4 - lat) / 6) * 700];
  svg.replaceChildren();
  for (const i of S.items.filter((x) => x.location && x.location.lat != null)) {
    const [x, y] = proj(i.location.lat, i.location.lon), area = i.location.geometry_type === 'area';
    const g = document.createElementNS(NS, 'g'); g.setAttribute('class', 'pt'); g.setAttribute('tabindex', '0'); g.setAttribute('role', 'button');
    g.setAttribute('aria-label', `${i.priority} ${i.category}, ${i.location.label || 'location'}, ${i.location.status}`);
    const c = document.createElementNS(NS, 'circle'); c.setAttribute('cx', x); c.setAttribute('cy', y);
    c.setAttribute('r', area ? Math.max(10, (i.location.radius_m / 111000) * (700 / 6)) : 7);
    c.setAttribute('fill', area ? 'none' : { critical: '#a5160f', high: '#8a4b00', medium: '#1b4f9c', low: '#3d5a3d' }[i.priority]);
    c.setAttribute('stroke', { critical: '#a5160f', high: '#8a4b00', medium: '#1b4f9c', low: '#3d5a3d' }[i.priority]); c.setAttribute('stroke-width', '3');
    if (area) c.setAttribute('stroke-dasharray', '6 4');
    g.append(c); g.addEventListener('click', () => { S.tab = 'queue'; async function approvalsView() {
  const a = await api('/approvals?status=pending');
  $('#view').replaceChildren(h('div', { class: 'card' }, h('h2', {}, 'Pending four-eyes approvals'),
    a.items.length ? h('ul', { class: 'plain' }, a.items.map((x) => h('li', { class: 'card' },
      `${x.action} · ${x.entity_type} ${x.entity_id.slice(0, 8)} -> ${x.proposed_value || ''} · requested by ${x.requested_by} · reason: ${x.reason}`,
      S.role === 'supervisor' && x.requested_by !== S.user ? h('div', { class: 'row' },
        h('button', { type: 'button', class: 'primary', onclick: async () => { await api(`/approvals/${x.id}/decision`, { method: 'POST', body: JSON.stringify({ decision: 'approve', reason: 'Supervisor approved via control room' }) }); approvalsView(); } }, 'Approve'),
        h('button', { type: 'button', onclick: async () => { await api(`/approvals/${x.id}/decision`, { method: 'POST', body: JSON.stringify({ decision: 'reject', reason: 'Supervisor rejected via control room' }) }); approvalsView(); } }, 'Reject')) : null)))
      : h('p', { class: 'hint' }, 'No pending four-eyes approvals.')));
}

async function handoversView() {
  const hlist = await api('/handovers');
  const sum = h('textarea', { id: 'ho-sum', placeholder: 'Open critical/high summary and operator notes...' });
  const shift = h('input', { type: 'text', id: 'ho-shift', value: 'Day-to-Night' });
  $('#view').replaceChildren(
    h('form', { class: 'card', onsubmit: async (e) => { e.preventDefault(); await api('/handovers', { method: 'POST', body: JSON.stringify({ shift: shift.value, summary: sum.value }) }); handoversView(); } },
      h('h2', {}, 'Create shift handover'), h('label', { for: 'ho-shift' }, 'Shift'), shift, h('label', { for: 'ho-sum' }, 'Summary'), sum, h('button', { class: 'primary', type: 'submit' }, 'Submit handover')),
    h('div', { class: 'card' }, h('h2', {}, 'Recent handovers'),
      h('ul', { class: 'plain' }, hlist.items.map((x) => h('li', { class: 'card' }, `${x.shift} · from ${x.from_account} · open critical/high: ${x.open_critical_ids.length} · ${x.summary}`,
        x.acknowledged_by ? h('small', {}, ` (Ack by ${x.acknowledged_by})`) : h('button', { type: 'button', onclick: async () => { await api(`/handovers/${x.id}/acknowledge`, { method: 'POST' }); handoversView(); } }, 'Acknowledge'))))));
}

async function adminView() {
  const [users, health, cfgs] = await Promise.all([api('/admin/users'), api('/admin/integrations'), api('/admin/config')]);
  $('#view').replaceChildren(
    h('div', { class: 'card' }, h('h2', {}, 'Integration health'), ...Object.entries(health).map(([k, v]) => kv(k, `${v.status}`))),
    h('div', { class: 'card' }, h('h2', {}, 'Staff & access review'),
      h('ul', {}, users.items.map((u) => h('li', {}, `${u.username} (${u.role}, scope: ${u.scope_region || '*'}, MFA: ${u.mfa_enrolled}, active: ${u.active})`)))),
    h('div', { class: 'card' }, h('h2', {}, 'Configuration versions'),
      cfgs.items.length ? h('ul', {}, cfgs.items.map((c) => h('li', {}, `${c.kind} v${c.version} · ${c.status} (author: ${c.author})`))) : h('p', { class: 'hint' }, 'No configuration versions recorded yet.')));
}

shell(); setTimeout(() => openIncident(i.id), 300); });
    g.addEventListener('keydown', (e) => { if (e.key === 'Enter') g.dispatchEvent(new Event('click')); }); svg.append(g);
  }
}

async function resourcesView() {
  $('#view').replaceChildren(h('p', {}, 'Loading…'));
  const r = await api('/resources');
  const canEdit = ['coordinator', 'admin'].includes(S.role);
  $('#view').replaceChildren(h('div', { class: 'card' }, h('h2', {}, 'Shelters and resources'), h('div', { style: 'overflow-x:auto' }, h('table', {}, h('thead', {}, h('tr', {}, ['Name', 'Type', 'Availability', 'Capacity', 'Source', 'Last verified', 'Freshness'].map((x) => h('th', { scope: 'col' }, x)))),
    h('tbody', {}, r.items.map((x) => h('tr', {}, h('td', {}, x.name), h('td', {}, x.type), h('td', {}, x.availability), h('td', {}, x.capacity ?? 'unknown'), h('td', {}, x.source), h('td', {}, x.last_verified_at ? new Date(x.last_verified_at).toLocaleString() : 'never'), h('td', {}, x.stale ? '⚠ STALE: verify before use' : 'recent'))))))),
    canEdit ? resourceForm() : h('p', { class: 'hint' }, 'Only resource coordinators and administrators can update resources.'));
}
function resourceForm() {
  const msg = h('p', { role: 'status' });
  return h('form', { class: 'card', onsubmit: async (e) => { e.preventDefault(); try {
    await api('/resources', { method: 'POST', body: JSON.stringify({ type: $('#rt').value, name: $('#rn').value, capacity: $('#rc').value ? Number($('#rc').value) : null, availability: $('#ra').value, source: $('#rs').value }) });
    msg.textContent = 'Saved with a new verification timestamp.'; resourcesView(); } catch (x) { msg.textContent = x.message; } } },
  h('h3', {}, 'Add or update a resource'), h('label', { for: 'rn' }, 'Name'), h('input', { type: 'text', id: 'rn', required: true }),
  h('label', { for: 'rt' }, 'Type'), h('select', { id: 'rt' }, ['shelter', 'hospital', 'boat', 'rescue_team', 'relief'].map((o) => h('option', {}, o))),
  h('label', { for: 'ra' }, 'Availability'), h('select', { id: 'ra' }, ['available', 'limited', 'unavailable', 'unknown'].map((o) => h('option', {}, o))),
  h('label', { for: 'rc' }, 'Capacity'), h('input', { type: 'text', id: 'rc', inputmode: 'numeric' }),
  h('label', { for: 'rs' }, 'Source of this information (who confirmed it)'), h('input', { type: 'text', id: 'rs', required: true }), msg, h('button', { class: 'primary', type: 'submit' }, 'Save'));
}

async function qualityView() {
  const q = await api('/quality/summary'), sim = q.testing.last_simulation;
  const card = (title, rows, extra) => h('div', { class: 'card' }, h('h2', {}, title), ...rows.map(([k, v]) => kv(k, typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v))), extra);
  $('#view').replaceChildren(h('p', { class: 'hint' }, q.note),
    card('Release readiness gate', Object.entries(q.release_gate.checks).map(([k, v]) => [k.replaceAll('_', ' '), v ? 'PASS' : 'FAIL']).concat([['Overall', q.release_gate.ready ? 'READY' : 'BLOCKED']])),
    card('Code quality', [['Lint, types, coverage', 'Reported by CI (GitHub Actions). Not measured in this app.']]),
    card('Security', [['Audit chain intact', q.security.audit_chain.ok], ['Events checked', q.security.audit_chain.checked], ['Media awaiting malware scan', q.security.media_pending_scan], ['Demo mode on', q.security.demo_mode], ['Default secret in use', q.security.default_secret_in_use]]),
    card('Efficiency', Object.entries(q.efficiency).map(([k, v]) => [k.replaceAll('_', ' '), v ?? 'n/a'])),
    card('Testing: disaster simulation (synthetic data)', sim ? Object.entries(sim).map(([k, v]) => [k.replaceAll('_', ' '), v]) : [['Last run', 'never']],
      S.role === 'admin' ? h('button', { type: 'button', class: 'primary', onclick: async (e) => { e.target.disabled = true; e.target.textContent = 'Running…'; try { await api('/simulation/run', { method: 'POST' }); } finally { qualityView(); } } }, 'Run simulation') : null),
    card('Accessibility', [['WCAG 2.2 AA', 'Not measured here. Run axe-core in CI plus the manual keyboard/screen-reader checklist in docs/ACCESSIBILITY.md.']]),
    card('Google services', [['Gemini configured', q.google_services.gemini_configured], ['Model', q.google_services.model ?? 'not configured (rule-based fallback active)']]));
}

async function auditView() {
  const a = await api('/audit-events?limit=200');
  $('#view').replaceChildren(h('div', { class: 'card' }, h('h2', {}, 'Audit trail'), h('p', {}, a.chain.ok ? `Hash chain intact (${a.chain.checked} events).` : `CHAIN BROKEN at event ${a.chain.broken_at}`),
    h('div', { style: 'overflow-x:auto' }, h('table', {}, h('thead', {}, h('tr', {}, ['#', 'Time', 'Actor', 'Action', 'Entity', 'Reason', 'Hash'].map((x) => h('th', { scope: 'col' }, x)))),
      h('tbody', {}, a.items.map((e) => h('tr', {}, h('td', {}, e.id), h('td', {}, new Date(e.at).toLocaleString()), h('td', {}, e.actor), h('td', {}, e.action), h('td', {}, `${e.entity_type} ${String(e.entity_id).slice(0, 8)}`), h('td', {}, e.reason || ''), h('td', {}, e.hash))))))));
}

async function approvalsView() {
  const a = await api('/approvals?status=pending');
  $('#view').replaceChildren(h('div', { class: 'card' }, h('h2', {}, 'Pending four-eyes approvals'),
    a.items.length ? h('ul', { class: 'plain' }, a.items.map((x) => h('li', { class: 'card' },
      `${x.action} · ${x.entity_type} ${x.entity_id.slice(0, 8)} -> ${x.proposed_value || ''} · requested by ${x.requested_by} · reason: ${x.reason}`,
      S.role === 'supervisor' && x.requested_by !== S.user ? h('div', { class: 'row' },
        h('button', { type: 'button', class: 'primary', onclick: async () => { await api(`/approvals/${x.id}/decision`, { method: 'POST', body: JSON.stringify({ decision: 'approve', reason: 'Supervisor approved via control room' }) }); approvalsView(); } }, 'Approve'),
        h('button', { type: 'button', onclick: async () => { await api(`/approvals/${x.id}/decision`, { method: 'POST', body: JSON.stringify({ decision: 'reject', reason: 'Supervisor rejected via control room' }) }); approvalsView(); } }, 'Reject')) : null)))
      : h('p', { class: 'hint' }, 'No pending four-eyes approvals.')));
}

async function handoversView() {
  const hlist = await api('/handovers');
  const sum = h('textarea', { id: 'ho-sum', placeholder: 'Open critical/high summary and operator notes...' });
  const shift = h('input', { type: 'text', id: 'ho-shift', value: 'Day-to-Night' });
  $('#view').replaceChildren(
    h('form', { class: 'card', onsubmit: async (e) => { e.preventDefault(); await api('/handovers', { method: 'POST', body: JSON.stringify({ shift: shift.value, summary: sum.value }) }); handoversView(); } },
      h('h2', {}, 'Create shift handover'), h('label', { for: 'ho-shift' }, 'Shift'), shift, h('label', { for: 'ho-sum' }, 'Summary'), sum, h('button', { class: 'primary', type: 'submit' }, 'Submit handover')),
    h('div', { class: 'card' }, h('h2', {}, 'Recent handovers'),
      h('ul', { class: 'plain' }, hlist.items.map((x) => h('li', { class: 'card' }, `${x.shift} · from ${x.from_account} · open critical/high: ${x.open_critical_ids.length} · ${x.summary}`,
        x.acknowledged_by ? h('small', {}, ` (Ack by ${x.acknowledged_by})`) : h('button', { type: 'button', onclick: async () => { await api(`/handovers/${x.id}/acknowledge`, { method: 'POST' }); handoversView(); } }, 'Acknowledge'))))));
}

async function adminView() {
  const [users, health, cfgs] = await Promise.all([api('/admin/users'), api('/admin/integrations'), api('/admin/config')]);
  $('#view').replaceChildren(
    h('div', { class: 'card' }, h('h2', {}, 'Integration health'), ...Object.entries(health).map(([k, v]) => kv(k, `${v.status}`))),
    h('div', { class: 'card' }, h('h2', {}, 'Staff & access review'),
      h('ul', {}, users.items.map((u) => h('li', {}, `${u.username} (${u.role}, scope: ${u.scope_region || '*'}, MFA: ${u.mfa_enrolled}, active: ${u.active})`)))),
    h('div', { class: 'card' }, h('h2', {}, 'Configuration versions'),
      cfgs.items.length ? h('ul', {}, cfgs.items.map((c) => h('li', {}, `${c.kind} v${c.version} · ${c.status} (author: ${c.author})`))) : h('p', { class: 'hint' }, 'No configuration versions recorded yet.')));
}

shell();

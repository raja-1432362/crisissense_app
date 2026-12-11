import { h, $, announce, applyPrefs, prefsControls } from './dom.js';
import { putItem, allItems, clearItems } from './db.js';
import { LANGS, getLang, setLang, t } from './i18n.js';

const API = '/api/v1';
const st = { gps: null, place: null, candidates: [], blob: null, recorder: null, syncing: false, attempts: 0, timer: null, lowData: false };
applyPrefs();
setLang(getLang());

function speak(text) {
  if (!window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = { en: 'en-IN', bn: 'bn-IN', hi: 'hi-IN', 'bn-Latn': 'en-IN' }[getLang()] || 'en-IN';
  window.speechSynthesis.speak(u);
}

function header() {
  const sel = h('select', { id: 'lang', 'aria-label': 'Language', onchange: (e) => { setLang(e.target.value); render(); } },
    Object.entries(LANGS).map(([k, v]) => h('option', { value: k, selected: k === getLang() }, v)));
  const net = h('span', { id: 'net', role: 'status' }, navigator.onLine ? t('online') : t('offline'));
  $('#top').replaceChildren(h('h1', {}, t('title')), h('div', { class: 'tools' }, sel, ...prefsControls(), net));
}

function scrollTo(id) { const el = document.getElementById(id); el.scrollIntoView({ behavior: 'smooth', block: 'start' }); el.focus({ preventScroll: true }); }

function render() {
  const keep = $('#text')?.value || '';
  const keepClue = $('#clue')?.value || '';
  header();
  const main = $('#main');
  const guidedTags = ['Flood water rising', 'People trapped', 'Someone injured', 'Children / elderly at risk', 'Fire', 'Building collapse'];
  main.replaceChildren(
    h('div', { id: 'sys-banners' }),
    h('p', {}, t('tagline')),
    h('div', { class: 'banner warn' }, t('disclaimer')),
    h('div', { class: 'row' },
      h('button', { type: 'button', onclick: () => speak(t('tagline') + '. ' + t('text_hint')) }, '🔊 ' + (t('read_aloud') || 'Read aloud')),
      h('label', {}, h('input', { type: 'checkbox', checked: st.lowData, onchange: (e) => { st.lowData = e.target.checked; } }), ' ', t('low_data') || 'Low-data mode'),
      h('button', { type: 'button', onclick: async () => { if (confirm(t('quick_exit_confirm') || 'Clear all local reports?')) { await clearItems(); renderList(); } } }, t('quick_exit') || 'Quick exit')),
    h('div', { class: 'actions' },
      h('button', { type: 'button', class: 'primary', onclick: () => scrollTo('voice') }, '🎙 ' + t('voice')),
      h('button', { type: 'button', class: 'primary', onclick: () => scrollTo('report') }, '✎ ' + t('text')),
      h('button', { type: 'button', class: 'primary', onclick: () => scrollTo('place') }, '⌖ ' + t('loc'))),
    h('div', { class: 'card', id: 'voice', tabindex: '-1' }, h('h2', {}, t('voice')), voiceUI()),
    h('form', { class: 'card', id: 'report', tabindex: '-1', onsubmit: submit },
      h('h2', {}, t('text')),
      h('div', { class: 'row', style: 'margin-bottom:.5rem' }, guidedTags.map((tag) => h('button', {
        type: 'button', onclick: () => { const el = $('#text'); el.value = (el.value ? el.value + ', ' : '') + tag; el.focus(); },
      }, '+ ' + tag))),
      h('label', { for: 'text' }, t('text_label')),
      h('p', { class: 'hint', id: 'text-hint' }, t('text_hint')),
      h('textarea', { id: 'text', name: 'text', required: true, maxlength: '5000', 'aria-describedby': 'text-hint' }),
      h('label', {}, h('input', { type: 'checkbox', id: 'other', onchange: (e) => { $('#rel-box').hidden = !e.target.checked; } }), ' ', t('other')),
      h('div', { id: 'rel-box', hidden: true },
        h('label', { for: 'rel' }, t('rel_label') || 'Relationship to affected person'),
        h('input', { type: 'text', id: 'rel', maxlength: '60' })),
      h('div', { id: 'place', tabindex: '-1' }, locationUI()),
      h('p', { id: 'err', class: 'hint', role: 'alert' }),
      h('button', { type: 'submit', class: 'primary', style: 'width:100%;min-height:60px' }, t('submit'))),
    h('div', { class: 'card' }, h('h2', {}, t('mine')), h('button', { type: 'button', onclick: () => syncAll(true) }, t('sync')), h('ul', { class: 'plain', id: 'list' })),
    h('div', { class: 'card' }, h('h2', {}, t('shelters') || 'Nearby shelters'), h('ul', { id: 'shelters' })),
    h('div', { class: 'card' }, h('h2', {}, t('guidance')), h('ul', { id: 'guide' })));
  $('#text').value = keep;
  if ($('#clue')) $('#clue').value = keepClue;
  renderList(); loadGuidance(); loadBanners(); loadShelters();
}

function voiceUI() {
  if (!window.MediaRecorder || !navigator.mediaDevices) return h('p', { class: 'hint' }, t('novoice'));
  const audio = h('audio', { controls: true, id: 'playback', hidden: true });
  const rec = h('button', { type: 'button', id: 'rec' }, t('rec'));
  rec.onclick = async () => {
    if (st.recorder) { st.recorder.stop(); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks = [], r = new MediaRecorder(stream);
      r.ondataavailable = (e) => chunks.push(e.data);
      r.onstop = () => {
        stream.getTracks().forEach((x) => x.stop());
        st.blob = new Blob(chunks, { type: r.mimeType || 'audio/webm' }); st.recorder = null;
        audio.src = URL.createObjectURL(st.blob); audio.hidden = false; rec.textContent = t('rec'); announce(t('rec'));
      };
      r.start(); st.recorder = r; rec.textContent = t('stop');
    } catch { $('#err').textContent = t('novoice'); }
  };
  return h('div', {}, h('div', { class: 'row' }, rec), audio, h('p', { class: 'hint' }, t('text_hint')));
}

function locationUI() {
  const box = h('div', {});
  const clue = h('input', { type: 'text', id: 'clue', maxlength: '300', autocomplete: 'off' });
  const results = h('div', { id: 'cands', 'aria-live': 'polite' });
  const gpsMsg = h('p', { class: 'hint', id: 'gpsmsg', role: 'status' });
  const search = h('button', { type: 'button', onclick: async () => {
    results.replaceChildren(t('searching'));
    try {
      const r = await fetch(`${API}/location-candidates?q=${encodeURIComponent(clue.value)}`);
      st.candidates = (await r.json()).candidates; st.place = null;
      results.replaceChildren(...(st.candidates.length ? [
        ...st.candidates.map((c, i) => h('div', { class: 'cand' },
          h('input', { type: 'radio', name: 'cand', id: 'c' + i, onchange: () => (st.place = c.id) }),
          h('label', { for: 'c' + i }, `${c.name} (${c.kind}, ${c.district})`))),
        h('div', { class: 'cand' }, h('input', { type: 'radio', name: 'cand', id: 'cn', checked: true, onchange: () => (st.place = null) }), h('label', { for: 'cn' }, t('none')))]
        : [h('p', { class: 'hint' }, t('nocand'))]));
    } catch { results.replaceChildren(h('p', { class: 'hint' }, t('offline'))); }
  } }, t('search'));
  const gps = h('button', { type: 'button', onclick: () => {
    navigator.geolocation?.getCurrentPosition(
      (p) => { st.gps = { lat: p.coords.latitude, lon: p.coords.longitude, accuracy_m: p.coords.accuracy }; gpsMsg.textContent = t('gps_ok'); announce(t('gps_ok')); },
      () => { gpsMsg.textContent = t('gps_fail'); }, { enableHighAccuracy: true, timeout: 15000 });
  } }, '⌖ ' + t('gps'));
  box.append(h('label', { for: 'clue' }, t('loc_label')), clue, h('div', { class: 'row', style: 'margin-top:.5rem' }, search, gps), gpsMsg, results);
  return box;
}

async function submit(ev) {
  ev.preventDefault();
  let text = $('#text').value.trim();
  if (!text && st.blob) text = '[Voice report. Written description not provided.]';
  if (!text) { $('#err').textContent = t('needtext'); $('#text').focus(); return; }
  const item = {
    id: crypto.randomUUID(), created: Date.now(), state: 'saved_local', attempts: 0, media: st.lowData ? null : (st.blob || null), mediaDone: false,
    payload: {
      idempotency_key: crypto.randomUUID(), text, language_hint: getLang(), for_other: $('#other').checked,
      relationship_to_affected: $('#rel')?.value.trim() || null,
      reporter_gps: st.gps, incident_location_clue: $('#clue').value.trim() || null, confirmed_place_id: st.place,
      source_device: navigator.userAgent.slice(0, 190), client_created_at: new Date().toISOString(),
    },
  };
  await putItem(item);  // durable BEFORE any network attempt
  st.blob = null; st.place = null; $('#report').reset(); $('#cands').replaceChildren();
  announce(t('saved_local')); renderList(); syncAll();
}

async function setState(item, state, extra = {}) { Object.assign(item, { state }, extra); await putItem(item); renderList(); announce(t(state)); }

async function syncAll(manual = false) {
  if (st.syncing) return;
  st.syncing = true; clearTimeout(st.timer);
  let retry = false;
  try {
    for (const item of (await allItems()).sort((a, b) => a.created - b.created)) {
      if (['rejected'].includes(item.state) || (item.receipt && (item.mediaDone || !item.media))) continue;
      if (!navigator.onLine) { await setState(item, 'waiting'); retry = true; continue; }
      try {
        if (!item.receipt) {
          await setState(item, 'uploading');
          const r = await fetch(`${API}/reports`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(item.payload) });
          if (r.status === 422 || r.status === 400) { await setState(item, 'rejected'); continue; }
          if (!r.ok) throw new Error('server ' + r.status);
          const body = await r.json();  // only now is it "received": the server acknowledged persistence
          item.receipt = { report_id: body.report_id, token: body.access_token, ref: body.receipt_ref, at: body.server_received_at };
          await setState(item, 'received');
        }
        if (item.media && !item.mediaDone) {  // critical text first, optional media second
          const m = await fetch(`${API}/reports/${item.receipt.report_id}/media`, { method: 'POST',
            headers: { 'Content-Type': (item.media.type || 'audio/webm').split(';')[0], 'X-Report-Token': item.receipt.token, 'X-Consent': 'true' }, body: item.media });
          if (m.ok || m.status === 415 || m.status === 413) { item.mediaDone = true; await putItem(item); } else throw new Error('media');
        }
      } catch {
        item.attempts = (item.attempts || 0) + 1; await setState(item, item.receipt ? 'received' : 'waiting'); retry = true;
      }
    }
  } finally { st.syncing = false; }
  if (retry) { const wait = Math.min(60000, 2000 * 2 ** Math.min(st.attempts++, 5)) * (0.5 + Math.random()); st.timer = setTimeout(syncAll, wait); } else st.attempts = 0;
}

async function renderList() {
  const ul = $('#list'); if (!ul) return;
  const items = (await allItems()).sort((a, b) => b.created - a.created);
  if (!items.length) { ul.replaceChildren(h('li', { class: 'hint' }, t('empty'))); return; }
  ul.replaceChildren(...items.map((i) => h('li', { class: 'card' },
    h('span', { class: 'status ' + i.state }, t(i.state)), ' ', h('time', { datetime: new Date(i.created).toISOString() }, new Date(i.created).toLocaleString()),
    i.receipt?.ref ? h('small', { style: 'margin-left:.5rem' }, `Ref: ${i.receipt.ref}`) : null,
    h('p', {}, i.payload.text.slice(0, 160)),
    i.followUps?.length ? h('div', {}, h('strong', {}, t('follow')), h('ul', {}, i.followUps.map((q) => h('li', {}, q)))) : null,
    i.clarifications?.length ? h('div', {}, h('strong', {}, 'Control-room requests:'), h('ul', {}, i.clarifications.map((c) => h('li', {}, c.text,
      h('div', { class: 'row' },
        h('input', { type: 'text', placeholder: 'Reply...', id: 'cr-' + c.id }),
        h('button', { type: 'button', onclick: async () => {
          const val = $('#cr-' + c.id)?.value.trim(); if (!val) return;
          await fetch(`${API}/reports/${i.receipt.report_id}/clarifications/reply`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Report-Token': i.receipt.token }, body: JSON.stringify({ clarification_id: c.id, text: val }) });
          check(i);
        } }, t('reply_btn') || 'Reply')))))) : null,
    i.receipt ? h('div', { class: 'row' },
      h('button', { type: 'button', onclick: () => check(i) }, t('check')),
      h('button', { type: 'button', onclick: async () => {
        await fetch(`${API}/reports/${i.receipt.report_id}/updates`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Report-Token': i.receipt.token }, body: JSON.stringify({ kind: 'safe', text: 'I am safe / help no longer needed' }) });
        check(i);
      } }, t('mark_safe') || 'I am safe'),
      h('button', { type: 'button', onclick: async () => {
        const res = await fetch(`${API}/me/data-requests`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Report-Token': i.receipt.token }, body: JSON.stringify({ kind: 'export', report_id: i.receipt.report_id }) });
        if (res.ok) alert(JSON.stringify(await res.json(), null, 2));
      } }, t('export_data') || 'Export')) : null)));
}

async function check(item) {
  try {
    const r = await fetch(`${API}/reports/${item.receipt.report_id}`, { headers: { 'X-Report-Token': item.receipt.token } });
    if (!r.ok) return;
    const b = await r.json();
    await setState(item, ['processing', 'under_review', 'action_recorded'].includes(b.state) ? b.state : 'received', { followUps: b.follow_up_questions, clarifications: b.clarifications });
  } catch { /* offline: keep local status */ }
}

async function loadBanners() {
  const box = $('#sys-banners'); if (!box) return;
  try {
    const b = await (await fetch(`${API}/banners`)).json();
    box.replaceChildren(...(b.items || []).map((x) => h('div', { class: 'banner warn' }, x.message)));
  } catch { /* offline */ }
}

async function loadShelters() {
  const ul = $('#shelters'); if (!ul) return;
  try {
    const s = await (await fetch(`${API}/shelters/nearby`)).json();
    ul.replaceChildren(h('li', { class: 'hint' }, s.disclaimer), ...s.items.map((x) => h('li', {}, `${x.name} (${x.type}) · ${x.availability} · ${x.source}`)));
  } catch { ul.replaceChildren(h('li', { class: 'hint' }, 'Offline: cached shelters unavailable.')); }
}

async function loadGuidance() {
  const ul = $('#guide'); if (!ul) return;
  try {
    const g = await (await fetch(`${API}/guidance`)).json();
    ul.replaceChildren(...g.items.map((x) => h('li', {}, x.text, ' ', h('small', {}, `(${x.source}; last reviewed: ${x.last_reviewed}${x.needs_local_validation ? '; needs local validation' : ''})`))));
  } catch { ul.replaceChildren(h('li', {}, 'Call 112 if someone is in immediate danger.')); }
}

addEventListener('online', () => { header(); syncAll(); });
addEventListener('offline', header);
document.addEventListener('visibilitychange', () => { if (!document.hidden) syncAll(); });
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
render(); syncAll();

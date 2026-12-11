export function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === 'class') e.className = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, '');
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const c of kids.flat(Infinity)) {
    if (c == null || c === false) continue;
    e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return e;
}
export const $ = (s, r = document) => r.querySelector(s);
export function announce(msg) {
  const el = document.getElementById('live');
  if (el) { el.textContent = ''; setTimeout(() => (el.textContent = msg), 50); }
}
export function applyPrefs() {
  const s = Number(localStorage.getItem('cs-scale') || 1);
  document.documentElement.style.setProperty('--scale', s);
  document.documentElement.dataset.contrast = localStorage.getItem('cs-contrast') || 'normal';
}
export function prefsControls() {
  const bump = (d) => { const s = Math.min(1.6, Math.max(0.9, Number(localStorage.getItem('cs-scale') || 1) + d)); localStorage.setItem('cs-scale', s); applyPrefs(); };
  return [
    h('button', { type: 'button', 'aria-label': 'Smaller text', onclick: () => bump(-0.1) }, 'A−'),
    h('button', { type: 'button', 'aria-label': 'Larger text', onclick: () => bump(0.1) }, 'A+'),
    h('button', { type: 'button', 'aria-pressed': String(localStorage.getItem('cs-contrast') === 'high'), onclick: (e) => {
      const on = localStorage.getItem('cs-contrast') !== 'high';
      localStorage.setItem('cs-contrast', on ? 'high' : 'normal'); e.target.setAttribute('aria-pressed', String(on)); applyPrefs();
    } }, 'Contrast'),
  ];
}

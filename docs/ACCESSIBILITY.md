# Accessibility checklist (WCAG 2.2 AA target, not yet audited)
- Keyboard only: complete a report and review an incident without a mouse. Focus ring is always visible.
- Screen reader (TalkBack, NVDA): saved/sent/received states are announced through the `#live` region.
- Contrast: use the Contrast toggle and verify with axe-core. Text: A+ scales to 160%.
- Priority is never colour-only: text label, symbol and border style.
- The map has a text alternative: the incident list shows the same locations in words.
- Have fluent Bengali, Hindi and English speakers review `web/js/i18n.js` (drafts are machine-assisted).

import { describe, expect, it } from 'vitest';
import { LANGS, tr, type LangCode } from '../lib/i18n';

describe('i18n dictionary & translation helper', () => {
  const langs = Object.keys(LANGS) as LangCode[];

  it('supports English, Bengali, Banglish, and Hindi', () => {
    expect(langs).toEqual(['en', 'bn', 'bn-Latn', 'hi']);
  });

  it('translates core citizen intake keys across all supported languages', () => {
    const coreKeys = ['tagline', 'disclaimer', 'voice', 'text', 'submit', 'read_aloud', 'quick_exit'];
    for (const lang of langs) {
      for (const key of coreKeys) {
        const value = tr(lang, key);
        expect(value).toBeTruthy();
        expect(value).not.toBe(key);
      }
    }
  });

  it('falls back to English or key name when a key is unknown', () => {
    expect(tr('hi', 'non_existent_key_123')).toBe('non_existent_key_123');
  });
});

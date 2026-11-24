import { describe, expect, it } from 'vitest';
import { bandFor, frameAt } from './playback.js';

const BANDS = [
  { band: 'light', low: 0.5, high: 1.5 },
  { band: 'medium', low: 1.5, high: 3 },
  { band: 'deep', low: 3, high: null },
];

describe('playback helpers', () => {
  it('classifies force into bands', () => {
    expect(bandFor(0.1, BANDS)).toBeNull();
    expect(bandFor(0.5, BANDS)).toBe('light');
    expect(bandFor(2, BANDS)).toBe('medium');
    expect(bandFor(7, BANDS)).toBe('deep');
    expect(bandFor(2, [])).toBeNull();
  });
  it('finds the last frame at or before a time', () => {
    const t = [0, 0.5, 1, 1.5];
    expect(frameAt(t, 0)).toBe(0);
    expect(frameAt(t, 0.7)).toBe(1);
    expect(frameAt(t, 9)).toBe(3);
  });
});

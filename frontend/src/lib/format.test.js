import { describe, expect, it } from 'vitest';
import { classifyError, formatDuration, humanise, sessionMatches } from './format.js';

describe('formatDuration', () => {
  it('formats seconds as m:ss', () => {
    expect(formatDuration(0)).toBe('0:00');
    expect(formatDuration(65.4)).toBe('1:05');
    expect(formatDuration(208.1)).toBe('3:28');
  });
  it('adds hours when needed and handles missing values', () => {
    expect(formatDuration(3723)).toBe('1:02:03');
    expect(formatDuration(null)).toBe('–');
  });
});

describe('classifyError', () => {
  it('maps status codes to UI states', () => {
    expect(classifyError(Object.assign(new Error('x'), { status: 0 }))).toBe('offline');
    expect(classifyError(Object.assign(new Error('x'), { status: 501 }))).toBe('unavailable');
    expect(classifyError(Object.assign(new Error('x'), { status: 404 }))).toBe('not_found');
    expect(classifyError(new Error('x'))).toBe('error');
  });
});

describe('sessionMatches', () => {
  const s = { id: 'FAKE-003', participant: { id: 'P03', role: 'student', experience_level: 'novice' }, date: '2021-09-08' };
  it('matches on any field, all terms', () => {
    expect(sessionMatches(s, '')).toBe(true);
    expect(sessionMatches(s, 'novice')).toBe(true);
    expect(sessionMatches(s, 'student 003')).toBe(true);
    expect(sessionMatches(s, 'expert')).toBe(false);
  });
});

describe('humanise', () => {
  it('turns snake_case keys into labels', () => {
    expect(humanise('upper_outer')).toBe('Upper outer');
  });
});

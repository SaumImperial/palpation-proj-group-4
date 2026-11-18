import { afterEach, describe, expect, it, vi } from 'vitest';
import { API_URL, getFingerPath, getPressureSeries, listSessions } from './api.js';

function mockFetch(body, ok = true, status = 200) {
  const fn = vi.fn(async () => ({ ok, status, statusText: ok ? 'OK' : 'Error', json: async () => body }));
  vi.stubGlobal('fetch', fn);
  return fn;
}

afterEach(() => vi.unstubAllGlobals());

describe('api client', () => {
  it('lists sessions from /sessions', async () => {
    const fn = mockFetch({ sessions: [{ id: 'FAKE-001' }], total: 1 });
    const body = await listSessions();
    expect(body.total).toBe(1);
    expect(String(fn.mock.calls[0][0])).toBe(`${API_URL}/sessions`);
  });

  it('passes the source query parameter for the pressure series', async () => {
    const fn = mockFetch({ timestamps_s: [0], pressure: [1] });
    await getPressureSeries('FAKE-002', 'finger_force_left');
    const url = new URL(fn.mock.calls[0][0]);
    expect(url.pathname).toBe('/sessions/FAKE-002/pressure');
    expect(url.searchParams.get('source')).toBe('finger_force_left');
  });

  it('passes the finger query parameter for the path', async () => {
    const fn = mockFetch({ x_mm: [0], z_mm: [0] });
    await getFingerPath('FAKE-003', 'left');
    const url = new URL(fn.mock.calls[0][0]);
    expect(url.pathname).toBe('/sessions/FAKE-003/path');
    expect(url.searchParams.get('finger')).toBe('left');
  });

  it('throws on a non-2xx response', async () => {
    mockFetch({ detail: 'nope' }, false, 404);
    await expect(listSessions()).rejects.toThrow('404');
  });
});

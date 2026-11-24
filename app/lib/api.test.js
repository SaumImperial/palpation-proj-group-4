import { afterEach, describe, expect, it, vi } from 'vitest';
import { API_PREFIX, apiUrl, decodePadFrames, getFingerPath, getPressureSeries, listSessions, padFrameGrid } from './api.js';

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
    expect(String(fn.mock.calls[0][0])).toBe(apiUrl('/sessions').toString());
    expect(new URL(fn.mock.calls[0][0]).pathname).toBe(`${API_PREFIX}/sessions`);
  });

  it('passes the source query parameter for the pressure series', async () => {
    const fn = mockFetch({ timestamps_s: [0], pressure: [1] });
    await getPressureSeries('FAKE-002', 'finger_force_left');
    const url = new URL(fn.mock.calls[0][0]);
    expect(url.pathname).toBe(`${API_PREFIX}/sessions/FAKE-002/pressure`);
    expect(url.searchParams.get('source')).toBe('finger_force_left');
  });

  it('passes the finger query parameter for the path', async () => {
    const fn = mockFetch({ x_mm: [0], z_mm: [0] });
    await getFingerPath('FAKE-003', 'left');
    const url = new URL(fn.mock.calls[0][0]);
    expect(url.pathname).toBe(`${API_PREFIX}/sessions/FAKE-003/path`);
    expect(url.searchParams.get('finger')).toBe('left');
  });

  it('decodes pad frames into grids', () => {
    const bytes = Uint8Array.from([0, 255, 51, 0, 255, 0, 0, 0]); // 2 frames of 2x2
    const b64 = Buffer.from(bytes).toString('base64');
    const d = decodePadFrames({ n_rows: 2, n_cols: 2, timestamps_s: [0, 1], vmax: 10, units: 'u', frames_b64: b64 });
    expect(d.nFrames).toBe(2);
    expect(padFrameGrid(d, 0)).toEqual([[0, 10], [2, 0]]);
    expect(padFrameGrid(d, 1)).toEqual([[10, 0], [0, 0]]);
  });

  it('throws on a non-2xx response', async () => {
    mockFetch({ detail: 'nope' }, false, 404);
    await expect(listSessions()).rejects.toThrow('404');
  });
});

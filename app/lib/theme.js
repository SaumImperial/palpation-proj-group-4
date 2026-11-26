import { useCallback, useEffect, useState } from 'react';

/**
 * Design tokens for charts and the 3D scene. One accent, neutral surfaces,
 * two finger identities (blue / green, validated for colour-vision safety),
 * a blue sequential ramp for heatmaps and a warm sequential ramp for the three
 * pressure bands (light step always labelled). Palpated tissue is a neutral
 * lavender-grey so green stays reserved for the right finger.
 *
 * The dark set is the default look ("obsidian clinical": graphite surfaces,
 * signal-blue accent); the light set is the ivory radiology equivalent. Both
 * are mirrored by the CSS custom properties in styles.css.
 */
export const PALETTE = {
  light: {
    series: ['#2a78d6', '#1baf7a', '#7a8290'],
    accent: '#1f7ad1',
    text: '#0f1419',
    textSecondary: '#4b5563',
    muted: '#7a8290',
    grid: '#e4e7ec',
    axis: '#cfd3d9',
    surface: '#ffffff',
    stage: '#edf0f4',
    ramp: ['#e6effc', '#cde2fb', '#b7d3f6', '#9ec5f4', '#86b6ef', '#6da7ec', '#5598e7', '#3987e5', '#2a78d6', '#256abf', '#1c5cab', '#184f95', '#104281'],
    pressure: { light: '#e6ad4f', medium: '#d9671f', deep: '#8f2a10' },
    palpated: '#d6d2e6',
    model: { base: '#c3ccd7', region: '#d8dfe7' },
  },
  dark: {
    series: ['#3987e5', '#199e70', '#8b93a1'],
    accent: '#48a8f4',
    text: '#e8edf3',
    textSecondary: '#a9b2bf',
    muted: '#76818f',
    grid: '#1c2633',
    axis: '#27323f',
    surface: '#121a24',
    stage: '#0b1016',
    ramp: ['#0f1620', '#0d366b', '#104281', '#184f95', '#1c5cab', '#256abf', '#2a78d6', '#3987e5', '#5598e7', '#6da7ec', '#86b6ef', '#9ec5f4', '#b7d3f6'],
    pressure: { light: '#f0bd63', medium: '#e8782c', deep: '#b4421c' },
    palpated: '#5a5280',
    model: { base: '#414b58', region: '#4e5967' },
  },
};

export const FINGER_INDEX = { left: 0, right: 1 };

export function chartTheme(isDark) {
  return isDark ? PALETTE.dark : PALETTE.light;
}

/** Plotly colorscale (pairs of [fraction, hex]) from a ramp. */
export function colorscale(ramp) {
  const n = ramp.length - 1;
  return ramp.map((hex, i) => [i / n, hex]);
}

/** Base Plotly layout: transparent surfaces, recessive grid, quiet type. */
export function baseLayout(isDark, overrides = {}) {
  const t = chartTheme(isDark);
  const axis = {
    gridcolor: t.grid,
    zerolinecolor: t.axis,
    linecolor: 'rgba(0,0,0,0)',
    tickcolor: 'rgba(0,0,0,0)',
    ticks: '',
    tickfont: { color: t.muted, size: 14 },
    title: { font: { color: t.textSecondary, size: 14 }, standoff: 8 },
  };
  return {
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    font: { family: 'Inter, system-ui, -apple-system, "Segoe UI", sans-serif', color: t.textSecondary, size: 14 },
    margin: { l: 48, r: 12, t: 8, b: 40 },
    autosize: true,
    hoverlabel: { bgcolor: t.surface, bordercolor: t.axis, font: { color: t.text, size: 14 } },
    ...overrides,
    xaxis: { ...axis, ...(overrides.xaxis || {}) },
    yaxis: { ...axis, ...(overrides.yaxis || {}) },
  };
}

/** True when the OS prefers dark mode; updates live. */
export function usePrefersDark() {
  const query = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  const [dark, setDark] = useState(query ? query.matches : false);
  useEffect(() => {
    if (!query) return undefined;
    const onChange = (e) => setDark(e.matches);
    query.addEventListener('change', onChange);
    return () => query.removeEventListener('change', onChange);
  }, [query]);
  return dark;
}

const THEME_KEY = 'palpation.theme';

function readStoredTheme() {
  try {
    const v = window.localStorage.getItem(THEME_KEY);
    return v === 'light' || v === 'dark' ? v : null;
  } catch {
    return null;
  }
}

/**
 * Explicit light / dark switch. Dark is the default; the choice is remembered
 * per browser and applied as `data-theme` on <html> so the CSS tokens follow.
 */
export function useTheme() {
  const [mode, setModeState] = useState(() => (typeof window === 'undefined' ? 'dark' : readStoredTheme() || 'dark'));
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', mode);
  }, [mode]);
  const setMode = useCallback((next) => {
    setModeState(next);
    try {
      window.localStorage.setItem(THEME_KEY, next);
    } catch {
      /* private mode: the choice simply does not persist */
    }
  }, []);
  const toggle = useCallback(() => setMode(mode === 'dark' ? 'light' : 'dark'), [mode, setMode]);
  return { mode, isDark: mode === 'dark', setMode, toggle };
}

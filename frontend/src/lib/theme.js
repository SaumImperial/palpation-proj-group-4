import { useEffect, useState } from 'react';

/**
 * Design tokens for charts and the 3D scene. One accent, neutral surfaces,
 * two finger identities (blue / green, validated for colour-vision safety),
 * a blue sequential ramp for heatmaps and a warm sequential ramp for the three
 * pressure bands (light step always labelled). Palpated tissue is a neutral
 * lavender-grey so green stays reserved for the right finger.
 */
export const PALETTE = {
  light: {
    series: ['#2a78d6', '#1baf7a', '#7a8290'],
    text: '#111418',
    textSecondary: '#4b5563',
    muted: '#7a8290',
    grid: '#e6e8ec',
    axis: '#cfd3d9',
    surface: '#ffffff',
    ramp: ['#e6effc', '#cde2fb', '#b7d3f6', '#9ec5f4', '#86b6ef', '#6da7ec', '#5598e7', '#3987e5', '#2a78d6', '#256abf', '#1c5cab', '#184f95', '#104281'],
    pressure: { light: '#e6ad4f', medium: '#d9671f', deep: '#8f2a10' },
    palpated: '#d6d2e6',
    model: { base: '#c9d1db', region: '#dfe5ec' },
  },
  dark: {
    series: ['#3987e5', '#199e70', '#8b93a1'],
    text: '#eef1f4',
    textSecondary: '#c0c6cf',
    muted: '#8b93a1',
    grid: '#262b33',
    axis: '#343a44',
    surface: '#171b21',
    ramp: ['#171b21', '#0d366b', '#104281', '#184f95', '#1c5cab', '#256abf', '#2a78d6', '#3987e5', '#5598e7', '#6da7ec', '#86b6ef', '#9ec5f4', '#b7d3f6'],
    pressure: { light: '#f0bd63', medium: '#e8782c', deep: '#b4421c' },
    palpated: '#4a4560',
    model: { base: '#5f6873', region: '#717b87' },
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
    linecolor: t.axis,
    tickcolor: t.axis,
    ticks: '',
    tickfont: { color: t.muted, size: 11 },
    title: { font: { color: t.textSecondary, size: 11 }, standoff: 8 },
  };
  return {
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    font: { family: 'Inter, system-ui, -apple-system, "Segoe UI", sans-serif', color: t.textSecondary, size: 12 },
    margin: { l: 48, r: 12, t: 8, b: 40 },
    autosize: true,
    hoverlabel: { bgcolor: t.surface, bordercolor: t.axis, font: { color: t.text, size: 12 } },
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

import { useEffect, useState } from 'react';

/** Validated reference palette (dataviz skill), light and dark steps. */
export const PALETTE = {
  light: {
    series: ['#2a78d6', '#eb6834', '#1baf7a'],
    text: '#0b0b0b',
    textSecondary: '#52514e',
    muted: '#898781',
    grid: '#e1e0d9',
    axis: '#c3c2b7',
    surface: '#fcfcfb',
    ramp: ['#cde2fb', '#b7d3f6', '#9ec5f4', '#86b6ef', '#6da7ec', '#5598e7', '#3987e5', '#2a78d6', '#256abf', '#1c5cab', '#184f95', '#104281', '#0d366b'],
  },
  dark: {
    series: ['#3987e5', '#d95926', '#199e70'],
    text: '#f0efec',
    textSecondary: '#c3c2b7',
    muted: '#898781',
    grid: '#2c2c2a',
    axis: '#383835',
    surface: '#1a1a19',
    // same hue, stepped for the dark surface: near-zero recedes toward the surface
    ramp: ['#1a1a19', '#0d366b', '#104281', '#184f95', '#1c5cab', '#256abf', '#2a78d6', '#3987e5', '#5598e7', '#6da7ec', '#86b6ef', '#9ec5f4', '#b7d3f6'],
  },
};

export function chartTheme(isDark) {
  return isDark ? PALETTE.dark : PALETTE.light;
}

/** Plotly colorscale (pairs of [fraction, hex]) from a ramp. */
export function colorscale(ramp) {
  const n = ramp.length - 1;
  return ramp.map((hex, i) => [i / n, hex]);
}

/** Base Plotly layout: transparent surfaces, recessive grid, readable ink in both modes. */
export function baseLayout(isDark, overrides = {}) {
  const t = chartTheme(isDark);
  const axis = {
    gridcolor: t.grid,
    zerolinecolor: t.axis,
    linecolor: t.axis,
    tickcolor: t.axis,
    tickfont: { color: t.muted, size: 11 },
    title: { font: { color: t.textSecondary, size: 12 } },
  };
  return {
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    font: { family: 'system-ui, -apple-system, "Segoe UI", sans-serif', color: t.textSecondary, size: 12 },
    margin: { l: 56, r: 16, t: 12, b: 44 },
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

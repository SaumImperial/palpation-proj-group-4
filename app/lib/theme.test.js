import { describe, expect, it } from 'vitest';
import { PALETTE, baseLayout, chartTheme, colorscale } from './theme.js';

describe('theme', () => {
  it('selects separate light and dark steps', () => {
    expect(chartTheme(false).series[0]).toBe('#2a78d6');
    expect(chartTheme(true).series[0]).toBe('#3987e5');
  });
  it('builds a plotly colorscale spanning 0..1', () => {
    const cs = colorscale(PALETTE.light.ramp);
    expect(cs[0]).toEqual([0, PALETTE.light.ramp[0]]);
    expect(cs).toHaveLength(PALETTE.light.ramp.length);
    expect(cs[cs.length - 1][0]).toBe(1);
  });
  it('keeps plot surfaces transparent and merges axis overrides', () => {
    const layout = baseLayout(true, { xaxis: { title: { text: 'time (s)' } } });
    expect(layout.paper_bgcolor).toBe('rgba(0,0,0,0)');
    expect(layout.xaxis.title.text).toBe('time (s)');
    expect(layout.xaxis.gridcolor).toBe(PALETTE.dark.grid);
  });
});

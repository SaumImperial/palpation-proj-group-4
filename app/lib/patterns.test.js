import { describe, expect, it } from 'vitest';
import { longRegion, regionColor, roseTheta, shortRegion, splitRegion, KIND_COLORS } from './patterns.js';

describe('region helpers', () => {
  it('splits backend region keys', () => {
    expect(splitRegion('pos_z:upper_outer')).toEqual({ breast: 'pos_z', kind: 'upper_outer' });
    expect(splitRegion('periphery')).toEqual({ breast: null, kind: 'periphery' });
  });
  it('labels and colours regions by kind', () => {
    expect(shortRegion('pos_z:upper_outer')).toBe('L·UO');
    expect(shortRegion('neg_z:centre')).toBe('R·C');
    expect(shortRegion('periphery')).toBe('P');
    expect(longRegion('neg_z:lower_inner')).toBe('right lower inner');
    expect(regionColor('neg_z:lower_inner')).toBe(KIND_COLORS.lower_inner);
    expect(regionColor('periphery')).toBe(KIND_COLORS.periphery);
  });
});

describe('roseTheta', () => {
  it('maps -180..180 bin edges to clockwise 0..360 centres', () => {
    expect(roseTheta([-180, -90, 0, 90, 180])).toEqual([225, 315, 45, 135]);
  });
});

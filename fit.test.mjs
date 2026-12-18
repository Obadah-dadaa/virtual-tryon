import { test } from 'node:test';
import assert from 'node:assert/strict';
import { recommend } from './fit.mjs';

const dress = {
  type: 'dress', stretch: 'none', chart_kind: 'body',
  sizes: [
    { label: 'S', bust_cm: 84, waist_cm: 66, hips_cm: 90 },
    { label: 'M', bust_cm: 88, waist_cm: 70, hips_cm: 94 },
    { label: 'L', bust_cm: 94, waist_cm: 76, hips_cm: 100 },
  ],
};

test('picks the smallest size that is not tight', () => {
  const r = recommend({ bust: 87, waist: 68, hips: 93 }, dress);
  assert.equal(r.recommended.size, 'M');
  assert.equal(r.allTight, false);
});

test('flags when every size is tight', () => {
  const r = recommend({ bust: 110, waist: 95, hips: 115 }, dress);
  assert.equal(r.recommended.size, 'L');
  assert.equal(r.allTight, true);
  assert.equal(r.recommended.areas.bust.status, 'tight');
});

test('stretch fabric allows a smaller size', () => {
  const r = recommend({ bust: 87, waist: 68, hips: 93 }, { ...dress, stretch: 'high', chart_kind: 'garment' });
  assert.equal(r.recommended.size, 'S');
});

test('no size chart means an estimate', () => {
  assert.equal(recommend({ bust: 87 }, { ...dress, sizes: [] }).estimated, true);
});

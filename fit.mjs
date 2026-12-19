// Size recommendation: pure math, compares the body with the size chart.

// Minimum ease (garment minus body, cm) for the garment to be wearable, by fabric stretch.
const MIN_EASE = { none: 4, low: 1, high: -4 };
// A chart of *body* measurements implies this much ease built into the garment.
const BODY_CHART_EASE = { none: 6, low: 3, high: 0 };
const LOOSE_MARGIN = 10;

const AREAS_BY_TYPE = {
  dress: ['bust', 'waist', 'hips'],
  top: ['bust', 'waist'],
  jacket: ['bust', 'waist'],
  skirt: ['waist', 'hips'],
  pants: ['waist', 'hips'],
  other: ['bust', 'waist', 'hips'],
};

// Garment circumference for one area of one size row, or null if the chart lacks it.
export function garmentCirc(row, area, garment) {
  const v = row[`${area}_cm`];
  if (v == null) return null;
  return garment.chart_kind === 'garment' ? v : v + BODY_CHART_EASE[garment.stretch];
}

export function evaluateSize(row, body, garment) {
  const areas = {};
  for (const area of AREAS_BY_TYPE[garment.type] ?? AREAS_BY_TYPE.other) {
    const g = garmentCirc(row, area, garment);
    if (g == null || !body[area]) continue;
    const ease = g - body[area];
    const min = MIN_EASE[garment.stretch];
    const status = ease < min ? 'tight' : ease > min + LOOSE_MARGIN ? 'loose' : 'ok';
    areas[area] = { garment_cm: Math.round(g), ease_cm: Math.round(ease * 10) / 10, status };
  }
  return { size: row.label, areas, fits: Object.values(areas).every(a => a.status !== 'tight') };
}

// Smallest size that is not tight anywhere; if all are tight, the largest one.
export function recommend(body, garment) {
  const rows = (garment.sizes ?? []).filter(r => ['bust', 'waist', 'hips'].some(a => r[`${a}_cm`] != null));
  if (!rows.length) return { recommended: null, estimated: true, results: [] };
  const results = rows
    .map(r => evaluateSize(r, body, garment))
    .filter(r => Object.keys(r.areas).length)
    .sort((a, b) => sum(a) - sum(b));
  if (!results.length) return { recommended: null, estimated: true, results: [] };
  const pick = results.find(r => r.fits) ?? results.at(-1);
  return { recommended: pick, allTight: !pick.fits, estimated: false, results };
}

const sum = r => Object.values(r.areas).reduce((s, a) => s + a.garment_cm, 0);

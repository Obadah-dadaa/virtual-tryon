// Reads garment screenshots with Claude and returns a structured garment spec.
import Anthropic from '@anthropic-ai/sdk';
import { z } from 'zod';
import { zodOutputFormat } from '@anthropic-ai/sdk/helpers/zod';

const SizeRow = z.object({
  label: z.string(),
  bust_cm: z.number().nullable(),
  waist_cm: z.number().nullable(),
  hips_cm: z.number().nullable(),
  length_cm: z.number().nullable(),
});

export const GarmentSpec = z.object({
  type: z.enum(['dress', 'top', 'jacket', 'skirt', 'pants', 'other']),
  name: z.string(),
  color_hex: z.string(),
  pattern: z.enum(['solid', 'stripes', 'checks', 'houndstooth', 'dots', 'other']),
  pattern_hex: z.string().nullable(),
  sleeve: z.enum(['none', 'short', 'elbow', 'three_quarter', 'long']),
  fabric: z.string().nullable(),
  stretch: z.enum(['none', 'low', 'high']),
  length_cm: z.number().nullable(),
  chart_kind: z.enum(['body', 'garment', 'unknown']),
  sizes: z.array(SizeRow),
  notes: z.string(),
});

const PROMPT = `These screenshots show one clothing item from an online store, and maybe its size chart and fabric details.
Describe the item:
- type: dress, top, jacket (blazer, cardigan, coat or anything worn open at the front), skirt, pants or other.
- name: a short Arabic description (e.g. "فستان قطن بكم قصير").
- color_hex: its main color.
- pattern: solid, stripes, checks (gingham/plaid), houndstooth, dots, or other (florals, prints).
- pattern_hex: the pattern's second color, or null for solid.
- sleeve: none (sleeveless/strapless), short, elbow, three_quarter or long. For skirts and pants use none.
- fabric: the composition exactly as written, or null if not shown.
- stretch: "high" if it has elastane/spandex/lycra or is knit/jersey, "low" for slight stretch, "none" for woven fabric without elastane. Guess from the photo only if nothing is written.
- length_cm: total garment length if shown, else your best estimate for the shown model.
- sizes: every row of the size chart, converted to centimetres (inches x 2.54). Circumferences only: if the chart gives flat/half widths, double them. If a cell is a range, use its midpoint. Empty list if no chart is visible.
- chart_kind: "body" if the chart lists body measurements, "garment" if it lists the item's own measurements, "unknown" if no chart.
- notes: in Arabic, one or two sentences on what you could not read or had to guess.
Never invent size chart numbers that are not visible.`;

const client = new Anthropic();

// images: [{ media_type, data(base64) }]
export async function extractGarment(images) {
  const response = await client.messages.parse({
    model: 'claude-opus-5-5',
    max_tokens: 16000,
    messages: [{
      role: 'user',
      content: [
        ...images.map(img => ({ type: 'image', source: { type: 'base64', media_type: img.media_type, data: img.data } })),
        { type: 'text', text: PROMPT },
      ],
    }],
    output_config: { format: zodOutputFormat(GarmentSpec) },
  });
  if (response.stop_reason === 'refusal') throw new Error('Claude declined to read these images.');
  if (!response.parsed_output) throw new Error(`Could not read the garment (stop: ${response.stop_reason}).`);
  return response.parsed_output;
}

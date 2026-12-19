// Local web server: page + /api/tryon (screenshots -> Claude -> size math -> Blender render).
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { extractGarment, GarmentSpec } from './extract.mjs';
import { recommend, garmentCirc } from './fit.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(here, 'out');
fs.mkdirSync(OUT, { recursive: true });

// Newest Blender under Program Files, else `blender` on PATH (Linux/macOS); BLENDER overrides.
function findBlender() {
  const root = 'C:\\Program Files\\Blender Foundation';
  const dirs = fs.existsSync(root) ? fs.readdirSync(root).sort((a, b) => a.localeCompare(b, undefined, { numeric: true })) : [];
  const exe = dirs.map(d => path.join(root, d, 'blender.exe')).filter(fs.existsSync).at(-1);
  return exe ?? 'blender';
}
const BLENDER = process.env.BLENDER ?? findBlender();
// Python env with SD-Turbo for the photo-like image; optional, skipped when not installed.
const PYTHON = [path.join(here, '.venv', 'Scripts', 'python.exe'), path.join(here, '.venv', 'bin', 'python')].find(fs.existsSync);
const PORT = Number(process.env.PORT ?? 5173);
const RENDERABLE = ['dress', 'top', 'jacket', 'skirt'];
const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'];
const LIMITS = { height: [120, 220], bust: [50, 200], waist: [40, 200], hips: [50, 220], shoulder: [25, 70] };
const LABELS = { height: 'الطول', bust: 'الصدر', waist: 'الخصر', hips: 'الورك', shoulder: 'عرض الكتف' };

function readJson(req, max = 25e6) {
  return new Promise((resolve, reject) => {
    let size = 0; const chunks = [];
    req.on('data', c => { size += c.length; if (size > max) { reject(new Error('الصور كبيرة كتير')); req.destroy(); } else chunks.push(c); });
    req.on('end', () => { try { resolve(JSON.parse(Buffer.concat(chunks))); } catch { reject(new Error('طلب غير صالح')); } });
  });
}

// Garment typed in by hand: same shape Claude returns, with sane numbers (they size the Blender mesh).
function manualGarment(g) {
  const parsed = GarmentSpec.safeParse(g);
  if (!parsed.success) throw new Error('معلومات القطعة ناقصة أو غلط');
  const ok = (v, lo, hi) => v == null || (v >= lo && v <= hi);
  const { sizes, length_cm } = parsed.data;
  if (!ok(length_cm, 10, 200) || sizes.length > 12 || !sizes.every(r =>
    ['bust_cm', 'waist_cm', 'hips_cm'].every(k => ok(r[k], 30, 300)) && ok(r.length_cm, 10, 200))) {
    throw new Error('أرقام جدول المقاسات لازم تكون بالسنتي: المحيط بين 30 و 300، والطول بين 10 و 200');
  }
  return parsed.data;
}

function validate({ body, images, garment }) {
  const b = {};
  for (const [k, [lo, hi]] of Object.entries(LIMITS)) {
    const v = Number(body?.[k]);
    if (k === 'shoulder' && !body?.[k]) continue;
    if (!(v >= lo && v <= hi)) throw new Error(`قياس ${LABELS[k]} لازم يكون بين ${lo} و ${hi} سم`);
    b[k] = v;
  }
  if (garment) return { body: b, garment: manualGarment(garment) };
  if (!Array.isArray(images) || !images.length || images.length > 4) throw new Error('ابعت من صورة لـ 4 صور');
  for (const img of images) {
    if (!IMAGE_TYPES.includes(img?.media_type) || typeof img.data !== 'string') throw new Error('نوع الصورة مش مدعوم');
  }
  return { body: b, images };
}

const run = (cmd, args, done) => new Promise(resolve =>
  execFile(cmd, args, { timeout: 5 * 60e3, maxBuffer: 50e6 }, (err, stdout, stderr) => {
    if (err || !stdout.includes(done)) console.error(cmd, err?.message, stderr?.slice(-2000));
    resolve(!err && stdout.includes(done));
  }));

async function render(job) {
  const id = randomUUID();
  const input = path.join(OUT, `${id}.json`);
  fs.writeFileSync(input, JSON.stringify(job));
  try {
    const ok = await run(BLENDER, ['-b', '--factory-startup', '-P', path.join(here, 'blender', 'tryon.py'), '--', input, path.join(OUT, id)], 'TRYON_DONE');
    if (!ok) throw new Error('Blender فشل بالرسم');
    const renders = { look: `/out/${id}_look.png`, fit: `/out/${id}_fit.png` };
    // The photo-like image is extra: if it fails, the Blender images still come back.
    if (PYTHON && await run(PYTHON, [path.join(here, 'realistic.py'), path.join(OUT, `${id}_look.png`), path.join(OUT, `${id}_real.png`), input], 'REAL_DONE')) {
      renders.real = `/out/${id}_real.png`;
    }
    return renders;
  } finally {
    fs.rmSync(input, { force: true });
  }
}

async function tryon(payload) {
  const { body, images, garment: manual } = validate(payload);
  // Claude's numbers go through the same bounds as typed ones: they size the Blender mesh.
  const garment = manual ?? manualGarment(await extractGarment(images));
  const fit = recommend(body, garment);
  let renders = null;
  if (RENDERABLE.includes(garment.type)) {
    const row = fit.recommended ? garment.sizes.find(r => r.label === fit.recommended.size) : null;
    const circ = a => (row ? garmentCirc(row, a, garment) : null);
    renders = await render({
      ...body, type: garment.type, color_hex: garment.color_hex,
      pattern: garment.pattern, pattern_hex: garment.pattern_hex, stretch: garment.stretch, sleeve: garment.sleeve,
      length_cm: row?.length_cm ?? garment.length_cm,
      garment: { bust: circ('bust'), waist: circ('waist'), hips: circ('hips') },
      status: Object.fromEntries(Object.entries(fit.recommended?.areas ?? {}).map(([k, v]) => [k, v.status])),
    });
  }
  return { garment, fit, renders };
}

// Only this machine may use the server: other sites (CSRF) and DNS-rebinding hosts are refused.
const LOCAL_HOSTS = [`localhost:${PORT}`, `127.0.0.1:${PORT}`];
const isLocal = req => LOCAL_HOSTS.includes(req.headers.host) &&
  (!req.headers.origin || LOCAL_HOSTS.some(h => req.headers.origin === `http://${h}`));
let busy = false; // one render at a time: each one uses the whole CPU for minutes

http.createServer(async (req, res) => {
  const send = (code, type, data) => { res.writeHead(code, { 'Content-Type': type }); res.end(data); };
  if (!isLocal(req)) return send(403, 'text/plain', 'Forbidden');
  try {
    if (req.method === 'GET' && req.url === '/') return send(200, 'text/html; charset=utf-8', fs.readFileSync(path.join(here, 'index.html')));
    const m = req.method === 'GET' && req.url.match(/^\/out\/([\w-]+\.png)$/);
    if (m && fs.existsSync(path.join(OUT, m[1]))) return send(200, 'image/png', fs.readFileSync(path.join(OUT, m[1])));
    if (req.method === 'POST' && req.url === '/api/tryon') {
      if (!req.headers['content-type']?.startsWith('application/json')) return send(415, 'text/plain', 'JSON only');
      if (busy) return send(429, 'application/json', JSON.stringify({ error: 'في تجربة تانية شغالة، استني دقيقتين وجربي مرة تانية' }));
      busy = true;
      try {
        return send(200, 'application/json', JSON.stringify(await tryon(await readJson(req))));
      } finally {
        busy = false;
      }
    }
    send(404, 'text/plain', 'Not found');
  } catch (e) {
    console.error(e);
    send(400, 'application/json', JSON.stringify({ error: e.message }));
  }
}).listen(PORT, '127.0.0.1', () => console.log(`http://localhost:${PORT}`));

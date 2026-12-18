# Virtual try-on (مانيكان)

Local web app: a user enters body measurements and a garment (screenshot or manual entry), gets a
recommended size and images of a mannequin with her measurements wearing the garment.
The UI and user-facing messages are in Levantine Arabic; keep them that way.

## Pipeline (server.mjs, POST /api/tryon)
1. `extract.mjs` - Claude (`claude-opus-5-5`, structured output via Zod 4) reads screenshots into a
   `GarmentSpec`. Skipped when the request carries a manual `garment` (validated with the same schema).
2. `fit.mjs` - pure size math: ease = garment circumference - body; tested in `fit.test.mjs` (`npm test`).
3. `blender/tryon.py` - headless Blender 5.3: mannequin from measurements (A-pose arms), garment as a
   voxel-remeshed solid cut open at neck/hem/sleeves, cloth sim, renders `<id>_look.png` and `<id>_fit.png`.
4. `realistic.py` - optional SD-Turbo img2img on CPU (`.venv`), `<id>_real.png`. Failure here is non-fatal.

## Run
- Setup once on Windows: `powershell -ExecutionPolicy Bypass -File setup.ps1`
- `npm start` -> http://localhost:5173. Claude reading needs `ANTHROPIC_API_KEY` in `.env` (never commit it).
- Test Blender alone: `blender -b --factory-startup -P blender/tryon.py -- spec.json out/prefix`
  (pass absolute paths; Blender resolves relative ones against C:\).

## Limits
Renders dresses, tops and skirts only (pants: size only). Fit accuracy has not been checked against real garments.

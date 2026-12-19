# Makes the Blender render look like a photo with SD-Turbo (img2img, runs on the CPU, free, offline).
# Low strength keeps the mannequin's pose and the garment's fit; it only adds realistic light and fabric.
# Run: .venv/Scripts/python realistic.py in.png out.png spec.json
import json, sys
import torch
from diffusers import AutoPipelineForImage2Image
from PIL import Image

src, dst, spec_path = sys.argv[1:4]
spec = json.load(open(spec_path, encoding='utf-8'))

COLORS = {
    'black': (0, 0, 0), 'white': (255, 255, 255), 'grey': (128, 128, 128), 'red': (200, 30, 30),
    'burgundy': (110, 20, 40), 'pink': (240, 150, 180), 'orange': (240, 130, 30), 'yellow': (240, 210, 40),
    'beige': (215, 195, 160), 'brown': (110, 70, 40), 'green': (40, 140, 60), 'olive': (110, 110, 50),
    'light blue': (140, 180, 230), 'blue': (40, 80, 200), 'navy blue': (25, 40, 90), 'purple': (110, 50, 150),
}


def color_name(hex_):
    try:
        rgb = tuple(int(hex_.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return ''
    return min(COLORS, key=lambda n: sum((a - b) ** 2 for a, b in zip(COLORS[n], rgb)))


SLEEVES = {'none': 'sleeveless', 'short': 'short sleeves', 'elbow': 'elbow-length sleeves',
           'three_quarter': 'three-quarter sleeves', 'long': 'long sleeves'}
garment = {'dress': 'dress', 'top': 'blouse', 'jacket': 'open blazer jacket', 'skirt': 'skirt',
           'pants': 'trousers'}.get(spec['type'], 'garment')
sleeve = SLEEVES.get(spec.get('sleeve'), '') if spec['type'] in ('dress', 'top', 'jacket') else ''
PATTERNS = {'stripes': 'striped', 'checks': 'gingham check', 'houndstooth': 'houndstooth', 'dots': 'polka dot'}
colors = color_name(spec.get('color_hex', ''))
if spec.get('pattern') in PATTERNS:
    colors = f"{colors} and {color_name(spec.get('pattern_hex') or '')} {PATTERNS[spec['pattern']]}".replace(' and  ', ' ')
prompt = (f"professional fashion photo of a white retail store mannequin wearing a {colors} "
          f"{garment} with {sleeve}, realistic fabric texture and folds, soft studio lighting, "
          "light grey studio background, photorealistic, high detail").replace(' with ,', ',')

# shortcut: loads the model on every call (most of the ~1-2 min on a CPU); keep one Python worker alive if this gets heavy use.
pipe = AutoPipelineForImage2Image.from_pretrained('stabilityai/sd-turbo', dtype=torch.float32)
img = Image.open(src).convert('RGB')
size = img.size
out = pipe(prompt, image=img.resize((480, 640), Image.LANCZOS), num_inference_steps=2, strength=0.5,
           guidance_scale=0.0, generator=torch.Generator().manual_seed(7)).images[0]
out.resize(size, Image.LANCZOS).save(dst)
print('REAL_DONE')

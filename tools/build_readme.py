"""README + previews for both collections, and a staging folder of release-named hard links for one tag.

  python -I tools/build_readme.py [--videos DIR] [--stage DIR --tag v2.0]

v1.0 (Originals) keeps its table exactly; v2.0 (Classic Collection) is added beneath it in the same format.
"""
import argparse, json, os, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def _ffbin():   # FFMPEG_BIN, else the WinGet Gyan build, else ffmpeg on PATH
    import glob, shutil
    if os.environ.get('FFMPEG_BIN'): return os.environ['FFMPEG_BIN']
    g = sorted(glob.glob(os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WinGet', 'Packages', 'Gyan.FFmpeg*', 'ffmpeg-*', 'bin')))
    return g[-1] if g else os.path.dirname(shutil.which('ffmpeg') or 'ffmpeg')
FFB = _ffbin()
FF, FP = os.path.join(FFB, 'ffmpeg.exe'), os.path.join(FFB, 'ffprobe.exe')
SLUG = 'akilluminati47/alienware-remix-wallpapers'
SITE = 'https://alienware-remix.pages.dev'

COLLECTIONS = [
    ('v1.0', 'Originals — v1.0', [
        ('Hex AlienFX Deep Blue', 'Hex grid + chrome head in AWCC / SteelSeries GG blues (#0026FF, #00098A, #0000FF)'),
        ('Hex AlienFX Aurora Blue', 'Hex grid + chrome head, aurora blues only (no pink)'),
        ('Hex AlienFX', 'Hex grid + chrome head, stock AlienFX colours'),
        ('Negative Space', 'Black head over a pulsing aurora band'),
        ('Silver Minimal', 'Brushed silver, light running along the disc edge; lettering left exactly as engraved'),
        ('Dunes Hover', 'Aurora over the dunes, head hovering'),
        ('Dunes Ambient', 'Aurora over the dunes, no logo'),
        ('Dreamscape', 'Dreamscape Dawn, head lit clean of the starfield'),
        ('Monolith', "Glowing pillar in a night desert; the astronaut's shadow sways with the pillar's light"),
        ('Portal Aurora Borealis', 'Portal under the northern lights'),
        ('Portal Iridescent Magic', 'Iridescent portal'),
    ]),
    ('v2.0', 'Classic Collection — v2.0', [
        ('Nebula Head', 'Nebula churning inside the chrome dome, smoky blue corona turning behind it'),
        ('Red HUD', 'The HUD wakes up: radar sweep, chasers round the measured rings, level meters, energy packets along the arc'),
        ('Circuit Mandala', 'Pulses leave the head and run out along every traced branch of the circuit'),
        ('Blue Mech', 'Energy core throbbing under the mech; rays and sparks stream out behind it, never across the head'),
        ('Chrome Eclipse', 'Black chrome head eclipsing a white corona; a diamond-ring glint circles the rim'),
        ('Chrome Glow', 'Studio strip light sweeping the chrome; the cyan rim glow breathes'),
        ('White Head', 'White head on black with a breathing backlit halo; head redrawn from a traced outline'),
        ('Brushed Head', 'Anisotropic sheen sweeping the brushed metal along its grain; paper extended for 21:9'),
        ('Wordmark Black', 'Soft light drifting behind the wordmark; lettering redrawn exactly and never lit'),
        ('Wordmark White', 'Window light drifting across the paper; lettering redrawn exactly'),
    ]),
]
PREVIEW_AT = {'Hex AlienFX Deep Blue': 0.5, 'Hex AlienFX Aurora Blue': 0.5, 'Hex AlienFX': 0.5}


def probe(p):
    j = json.loads(subprocess.run([FP, '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height:format=duration',
                                   '-of', 'json', p], capture_output=True, text=True, check=True).stdout)
    return j['streams'][0]['width'], j['streams'][0]['height'], float(j['format']['duration'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--videos', default=os.path.join(os.path.expanduser('~'), 'Pictures', 'Alienware Remix'))
    ap.add_argument('--stage'); ap.add_argument('--tag')
    a = ap.parse_args()

    files = {}
    for f in sorted(os.listdir(a.videos)):
        if f.endswith('.mp4') and ' - ' in f and not f.endswith('.partial.mp4'):
            scene, variant = f[:-4].split(' - ', 1)
            files.setdefault(scene, {})['uw' if variant.startswith('Ultrawide') else 'wide'] = (f, variant)

    os.makedirs(os.path.join(ROOT, 'previews'), exist_ok=True)
    if a.stage: os.makedirs(a.stage, exist_ok=True)
    sections, staged = [], []
    for tag, title, scenes in COLLECTIONS:
        dl = f'https://github.com/{SLUG}/releases/download/{tag}'
        rows = []
        for scene, note in scenes:
            if scene not in files: print('missing', scene); continue
            cells, base = [], None
            for kind, label in (('wide', '16:9'), ('uw', 'Ultrawide')):
                if kind not in files[scene]: continue
                f, variant = files[scene][kind]; p = os.path.join(a.videos, f)
                w, h, dur = probe(p); base = base or (p, dur)
                asset = f'{scene.replace(" ", "-")}_{variant.replace(" ", "-")}.mp4'
                cells.append(f'[{label} {w}×{h}]({dl}/{asset}) ({os.path.getsize(p) / 2**20:.0f} MB)')
                if a.stage and a.tag == tag:
                    link = os.path.join(a.stage, asset)
                    if os.path.exists(link): os.remove(link)
                    os.link(p, link); staged.append(link)
            prev = f'previews/{scene.replace(" ", "-")}.jpg'
            if not os.path.exists(os.path.join(ROOT, prev)):
                subprocess.run([FF, '-hide_banner', '-v', 'error', '-y', '-ss', str(PREVIEW_AT.get(scene, 4.0)), '-i', base[0],
                                '-frames:v', '1', '-vf', 'scale=960:-2:flags=lanczos', '-q:v', '3', os.path.join(ROOT, prev)], check=True)
            rows.append(f'| <img src="{prev}" width="320"> | **{scene}**<br>{note} | {"<br>".join(cells)} | {base[1]:.0f} s |')
        sections.append(f"""## {title}

Files: [{tag} release](https://github.com/{SLUG}/releases/tag/{tag})

| Preview | Wallpaper | Downloads | Loop |
|---|---|---|---|
""" + '\n'.join(rows))

    readme = f"""# Alienware Remix — animated wallpapers

Seamless looping, 60 fps animated versions of Alienware wallpapers, rendered from the original art with
custom WebGL shaders. Every animated element is periodic over the loop, so the last frame flows straight
back into the first — set them to loop in Wallpaper Engine, Lively Wallpaper or any player.

**▶ Watch them all in the browser: [{SITE.split('//')[1]}]({SITE})** — live previews, a monitor showroom and every download.

> **Unofficial fan remix.** Not affiliated with, endorsed by or sponsored by Dell Technologies or Alienware.
> The source wallpapers and the Alienware name and alien-head logo belong to Dell Inc.; these animated
> versions are shared for personal desktop use.

**Download:** the files are on the [v1.0](https://github.com/{SLUG}/releases/tag/v1.0) and
[v2.0](https://github.com/{SLUG}/releases/tag/v2.0) releases — full quality, straight from the renderer
(H.264, ~60–150 Mbit/s), not re-compressed like a streaming upload.

""" + '\n\n'.join(sections) + """

## Notes

- 16:9 files are 3840×2160 (Dunes: 2560×1440); ultrawide files are 4096×1728 (21:9) except Silver Minimal, which is 3440×1440.
- The Hex and Negative Space heads are redrawn from exact outlines and rendered 2× supersampled, so the
  edges stay clean at 4K.
- Classic Collection: each wallpaper was measured before it was animated — ring centres refined to sub-pixel,
  the circuit traced into a line network, heads and the mech segmented — so the light moves on the art's own
  lines. Wordmarks are traced, removed from the plate and redrawn from their outline; no effect touches them.
- Classic Collection ultrawides extend the art (mirrored symmetry, rays continued, paper grain synthesised) instead of cropping it.
- H.264 High profile, BT.709, yuv420p — plays everywhere, hardware-decoded on any recent GPU.
- The website lives in `web/` and is built by `tools/build_site.py` (AV1 + H.264 previews under Cloudflare Pages' file limit).
"""
    with open(os.path.join(ROOT, 'README.md'), 'w', encoding='utf-8', newline='\n') as fh: fh.write(readme)
    print(f'README written; staged {len(staged)} files' + (f' for {a.tag} in {a.stage}' if a.stage else ''))


if __name__ == '__main__':
    main()

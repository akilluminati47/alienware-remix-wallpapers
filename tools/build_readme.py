"""README + previews for the v3.0 complete collection, and a staging folder of release-named hard links.

  python -I tools/build_readme.py [--videos DIR] [--stage DIR]

v3.0 re-renders the whole set from source (one studio light, one clock); both collections share the one release.
v1.0 (Originals) and v2.0 (Classic Collection) stay up as earlier releases and are linked under "Earlier releases".
Previews are re-extracted whenever the source video is newer than the preview.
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
TAG = 'v3.0'

COLLECTIONS = [
    ('Classic Collection', [
        ('Nebula Head', 'Nebula churning inside the chrome dome, smoky blue corona turning behind it; the studio key glides over the rim'),
        ('Red HUD', 'The HUD wakes up: radar sweep, chasers round the measured rings, level meters, energy packets along the arc'),
        ('Circuit Mandala', 'Pulses leave the head and run out along every traced branch of the circuit'),
        ('Blue Mech', 'Energy core throbbing under the mech; rays and sparks stream out behind it, never across the head'),
        ('Chrome Eclipse', 'Black chrome head eclipsing a white corona; the studio key glides over the chrome'),
        ('Chrome Glow', 'A softbox reflection glides over the chrome on neural surface normals; the cyan rim glow breathes'),
        ('White Head', 'The flat white head dozes off and wakes up: it nods, dims and closes its eyes, then lifts and opens them'),
        ('Modern Head', 'New in v3: the modern alien head waking from the dark, timed after Alienware\'s own wake animation'),
        ('Brushed Head', 'Anisotropic sheen following the studio key along the brushed grain; paper extended for 21:9'),
        ('Wordmark Black', 'Soft light drifting behind the wordmark; lettering redrawn exactly and never lit'),
        ('Wordmark White', 'Window light drifting across the paper; lettering redrawn exactly'),
    ]),
    ('Originals', [
        ('Hex AlienFX Deep Blue', 'Hex grid + chrome head in AWCC / SteelSeries GG blues (#0026FF, #00098A, #0000FF)'),
        ('Hex AlienFX Aurora Blue', 'Hex grid + chrome head, aurora blues only (no pink); now in ultrawide'),
        ('Hex AlienFX', 'Hex grid + chrome head, stock AlienFX colours; now in ultrawide'),
        ('Negative Space', 'Black head over a pulsing aurora band'),
        ('Silver Minimal', 'Brushed silver, light running along the disc edge; lettering left exactly as engraved'),
        ('Dunes Hover', 'Aurora over the dunes, head hovering; 16:9 now native 4K'),
        ('Dunes Ambient', 'Aurora over the dunes, no logo; 16:9 now native 4K'),
        ('Dreamscape', 'Dreamscape Dawn, head lit clean of the starfield'),
        ('Monolith', "Glowing pillar in a night desert; the astronaut's shadow stays anchored, like a real shadow under a huge light"),
        ('Portal Aurora Borealis', 'Portal under the northern lights'),
        ('Portal Iridescent Magic', 'Iridescent portal'),
    ]),
]
PREVIEW_AT = {'Hex AlienFX Deep Blue': 0.5, 'Hex AlienFX Aurora Blue': 0.5, 'Hex AlienFX': 0.5}


def probe(p):
    j = json.loads(subprocess.run([FP, '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height:format=duration',
                                   '-of', 'json', p], capture_output=True, text=True, check=True).stdout)
    return j['streams'][0]['width'], j['streams'][0]['height'], float(j['format']['duration'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--videos', default=os.path.join(os.path.expanduser('~'), 'Pictures', 'Alienware Remix v3'))
    ap.add_argument('--stage')
    a = ap.parse_args()

    files = {}
    for f in sorted(os.listdir(a.videos)):
        if f.endswith('.mp4') and ' - ' in f and not f.endswith('.partial.mp4'):
            scene, variant = f[:-4].split(' - ', 1)
            files.setdefault(scene, {})['uw' if variant.startswith('Ultrawide') else 'wide'] = (f, variant)

    os.makedirs(os.path.join(ROOT, 'previews'), exist_ok=True)
    if a.stage: os.makedirs(a.stage, exist_ok=True)
    dl = f'https://github.com/{SLUG}/releases/download/{TAG}'
    sections, staged, missing = [], [], []
    for title, scenes in COLLECTIONS:
        rows = []
        for scene, note in scenes:
            if scene not in files: missing.append(scene); print('missing', scene); continue
            cells, base = [], None
            for kind, label in (('wide', '16:9'), ('uw', 'Ultrawide')):
                if kind not in files[scene]: missing.append(f'{scene} ({kind})'); continue
                f, variant = files[scene][kind]; p = os.path.join(a.videos, f)
                w, h, dur = probe(p); base = base or (p, dur)
                asset = f'{scene.replace(" ", "-")}_{variant.replace(" ", "-")}.mp4'
                cells.append(f'[{label} {w}×{h}]({dl}/{asset}) ({os.path.getsize(p) / 2**20:.0f} MB)')
                if a.stage:
                    link = os.path.join(a.stage, asset)
                    if os.path.exists(link): os.remove(link)
                    os.link(p, link); staged.append(link)
            prev = f'previews/{scene.replace(" ", "-")}.jpg'; pp = os.path.join(ROOT, prev)
            if not os.path.exists(pp) or os.path.getmtime(pp) < os.path.getmtime(base[0]):
                subprocess.run([FF, '-hide_banner', '-v', 'error', '-y', '-ss', str(PREVIEW_AT.get(scene, 4.0)), '-i', base[0],
                                '-frames:v', '1', '-vf', 'scale=960:-2:flags=lanczos', '-q:v', '3', pp], check=True)
            rows.append(f'| <img src="{prev}" width="320"> | **{scene}**<br>{note} | {"<br>".join(cells)} | {base[1]:.0f} s |')
        sections.append(f"""### {title}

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

**Download:** every file is on the [{TAG} release](https://github.com/{SLUG}/releases/tag/{TAG}) — full quality,
straight from the renderer (H.264, up to 150 Mbit/s), not re-compressed like a streaming upload.

## {TAG} — the complete collection, re-lit

v3 re-renders the whole set from the original art, in native 4K and ultrawide, with one studio light and one
clock: a single softbox glides over every head on the same 20-second loop, and every glow breathes on the same
beat. White Head now dozes off and wakes up, and the modern head joins the collection.

""" + '\n\n'.join(sections) + f"""

## Notes

- Every wallpaper comes as 16:9 3840×2160 and ultrawide 4096×1728, 20-second loop, 60 fps.
- **One light, one clock.** Head surface normals are estimated offline with a neural depth model
  (Depth Anything V2) fused with an exact inflated dome from the traced outline; the shaders light them with
  one shared softbox key (GGX specular, a studio environment for the chrome). Star sparkles, orbiting
  hotspots and glare bands on their own timers are gone.
- **The wake.** White Head and Modern Head nod, dim and close their eyes, then lift and open them. The nod is
  a ray-marched 3D relief of the head, so it foreshortens like a real object; awake, it is the exact flat logo.
- The Hex, Negative Space, White Head and Modern Head edges are redrawn from exact outlines and rendered 2×
  supersampled, so they stay clean at 4K.
- Classic Collection: each wallpaper was measured before it was animated — ring centres refined to sub-pixel,
  the circuit traced into a line network, heads and the mech segmented — so the light moves on the art's own
  lines. Wordmarks are traced, removed from the plate and redrawn from their outline; no effect touches them.
- Ultrawides extend the art (mirrored symmetry, rays continued, paper grain synthesised) instead of cropping it.
- H.264 High profile, BT.709, yuv420p — plays everywhere, hardware-decoded on any recent GPU.
- The website lives in `web/` and is built by `tools/build_site.py` (AV1 + H.264 previews under Cloudflare Pages' file limit).

## Earlier releases

- [v2.0 — Classic Collection](https://github.com/{SLUG}/releases/tag/v2.0) and
  [v1.0 — Originals](https://github.com/{SLUG}/releases/tag/v1.0): the first renders, kept for reference.
  v3.0 replaces both.
"""
    with open(os.path.join(ROOT, 'README.md'), 'w', encoding='utf-8', newline='\n') as fh: fh.write(readme)
    print(f'README written; staged {len(staged)} files' + (f' in {a.stage}' if a.stage else '') + (f'; MISSING {missing}' if missing else ''))


if __name__ == '__main__':
    main()

"""README + previews, and a staging folder of release-named hard links for the newest release.

  python -I tools/build_readme.py [--videos TAG=DIR ...] [--stage DIR]

Every release stays up on GitHub. Each wallpaper is listed once, linked to its newest render (the first folder in
VIDEO_SETS that has it); --stage collects only the files of the newest release (TAG).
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
PICS = os.path.join(os.path.expanduser('~'), 'Pictures')
VIDEO_SETS = [('v4.0', os.path.join(PICS, 'Alienware Remix v4')), ('v3.0', os.path.join(PICS, 'Alienware Remix v3'))]   # newest first
TAG = VIDEO_SETS[0][0]

COLLECTIONS = [
    ('Classic Collection', [
        ('White Head', 'The classic flat white head, eyes open, a soft halo breathing behind it; the line work exactly as drawn'),
        ('Nebula Head', 'Nebula held still inside the chrome dome, smoky blue corona turning behind it; the painted top-right glare plays as a glint'),
        ('Red HUD', 'The HUD wakes up: radar sweep, chasers round the measured rings, level meters, energy packets along the arc'),
        ('Circuit Mandala', 'Pulses leave the head and run out along every traced branch of the circuit'),
        ('Blue Mech', 'Energy core throbbing under the mech; rays and sparks stream out behind it, never across the head'),
        ('Chrome Eclipse', 'Black chrome head eclipsing a white corona; the painted top-right glare plays as a glint'),
        ('Chrome Glow', 'Cyan glow radiating out from the head\'s outline; the eyes light up as if lit from behind the glass'),
        ('Brushed Head', 'Anisotropic sheen following the light along the brushed grain; paper extended for 21:9'),
        ('Wordmark Black', 'Soft light drifting behind the wordmark; lettering redrawn exactly and never lit'),
        ('Wordmark White', 'Window light drifting across the paper; lettering redrawn exactly'),
    ]),
    ('Modern Collection', [
        ('Modern Head', 'Today\'s alien head in white, eyes open, a soft halo breathing behind it; redrawn from its traced outline'),
        ('Hex AlienFX Deep Blue', 'Hex grid + chrome head in AWCC / SteelSeries GG blues (#0026FF, #00098A, #0000FF)'),
        ('Hex AlienFX Aurora Blue', 'Hex grid + chrome head, aurora blues only (no pink)'),
        ('Hex AlienFX', 'Hex grid + chrome head, stock AlienFX colours'),
        ('Negative Space', 'Black head over a pulsing aurora band'),
        ('Silver Minimal', 'Brushed silver, light running along the disc edge; lettering left exactly as engraved'),
        ('Dunes Hover', 'Aurora over the dunes; the head, rebuilt from its traced outline, hovers with its eyes breathing; native 4K'),
        ('Dunes Ambient', 'Aurora over the dunes, no logo; native 4K'),
        ('Dreamscape', 'Dreamscape Dawn; the head rebuilt from its traced outline, eyes breathing with a soft glow'),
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
    ap.add_argument('--videos', nargs='+', metavar='TAG=DIR', help='render folders, newest first (default: VIDEO_SETS)')
    ap.add_argument('--stage')
    a = ap.parse_args()

    sets = [tuple(x.split('=', 1)) for x in a.videos] if a.videos else VIDEO_SETS
    files = {}   # scene -> {kind: (file, variant, folder, tag)} from the newest folder that has the scene
    for tag, folder in sets:
        found = {}
        for f in sorted(os.listdir(folder)):
            if f.endswith('.mp4') and ' - ' in f and not f.endswith('.partial.mp4'):
                scene, variant = f[:-4].split(' - ', 1)
                found.setdefault(scene, {})['uw' if variant.startswith('Ultrawide') else 'wide'] = (f, variant, folder, tag)
        for scene, kinds in found.items(): files.setdefault(scene, kinds)

    os.makedirs(os.path.join(ROOT, 'previews'), exist_ok=True)
    if a.stage: os.makedirs(a.stage, exist_ok=True)
    sections, staged, missing = [], [], []
    for title, scenes in COLLECTIONS:
        rows = []
        for scene, note in scenes:
            if scene not in files: missing.append(scene); print('missing', scene); continue
            cells, base = [], None
            for kind, label in (('wide', '16:9'), ('uw', 'Ultrawide')):
                if kind not in files[scene]: missing.append(f'{scene} ({kind})'); continue
                f, variant, folder, tag = files[scene][kind]; p = os.path.join(folder, f)
                w, h, dur = probe(p); base = base or (p, dur)
                asset = f'{scene.replace(" ", "-")}_{variant.replace(" ", "-")}.mp4'
                cells.append(f'[{label} {w}×{h}](https://github.com/{SLUG}/releases/download/{tag}/{asset}) ({os.path.getsize(p) / 2**20:.0f} MB)')
                if a.stage and tag == TAG:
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

    readme = f"""# Alienware Remix: animated wallpapers

Seamless looping, 60 fps animated versions of Alienware wallpapers, rendered from the original art with
custom WebGL shaders. Every animated element is periodic over the loop, so the last frame flows straight
back into the first. Set them to loop in Wallpaper Engine, Lively Wallpaper or any player.

**▶ Watch them all in the browser: [{SITE.split('//')[1]}]({SITE})**: live previews, a monitor showroom and every download.

> **Unofficial fan remix.** Not affiliated with, endorsed by or sponsored by Dell Technologies or Alienware.
> The source wallpapers and the Alienware name and alien-head logo belong to Dell Inc.; these animated
> versions are shared for personal desktop use.

**Download:** every file is a GitHub release asset in full quality, straight from the renderer (H.264, up to
150 Mbit/s), not re-compressed like a streaming upload. The tables link each wallpaper's newest render; every
release stays up.

## {TAG}: only the light the art has

v4 keeps to one rule: nothing moves on a head that the art itself doesn't light. Chrome Eclipse and Nebula Head
drop the moving studio reflection and play their own painted top-right glare as a glint, and the nebula inside
the dome now stays exactly as painted. Chrome Glow's glow radiates slowly out from the head's outline and its eyes
light up as if lit from behind the glass. White Head and Modern Head stay awake with their eyes open, and the eye
corners are clean, so the line work is exactly as drawn. Dreamscape's and Dunes Hover's heads are rebuilt from
their traced outlines, filled with the art's own gradient.
The collections are now Classic (the older wallpapers, White Head first) and Modern (today's head, the Aurora,
Command Center and Arena art, Modern Head first). The other 15 wallpapers are unchanged from v3.0.

""" + '\n\n'.join(sections) + f"""

## Notes

- Every wallpaper comes as 16:9 3840×2160 and ultrawide 4096×1728, 20-second loop, 60 fps.
- **Painted highlights lead.** Head surface normals are estimated offline with a neural depth model
  (Depth Anything V2) fused with an exact inflated dome from the traced outline, so a light can move over a head
  like over a real object. Where the art already has a painted glare, that glare is kept and plays instead.
- **One clock.** Every glow, beam and particle runs on the same 20-second loop; nothing runs on its own timer.
- The Hex, Negative Space, White Head, Modern Head and Dreamscape head edges are redrawn from exact outlines and rendered 2×
  supersampled, so they stay clean at 4K.
- Classic Collection: each wallpaper was measured before it was animated (ring centres refined to sub-pixel,
  the circuit traced into a line network, heads and the mech segmented), so the light moves on the art's own
  lines. Wordmarks are traced, removed from the plate and redrawn from their outline; no effect touches them.
- Ultrawides extend the art (mirrored symmetry, rays continued, paper grain synthesised) instead of cropping it.
- H.264 High profile, BT.709, yuv420p. Plays everywhere, hardware-decoded on any recent GPU.
- The website lives in `web/` and is built by `tools/build_site.py` (AV1 + H.264 previews under Cloudflare Pages' file limit).

## Earlier releases

- [v3.0 The complete collection, re-lit](https://github.com/{SLUG}/releases/tag/v3.0): all 22 wallpapers; the
  15 not changed in v4 are linked from there.
- [v2.0 Classic Collection](https://github.com/{SLUG}/releases/tag/v2.0) and
  [v1.0 Originals](https://github.com/{SLUG}/releases/tag/v1.0): the first renders, kept for reference.
"""
    with open(os.path.join(ROOT, 'README.md'), 'w', encoding='utf-8', newline='\n') as fh: fh.write(readme)
    print(f'README written; staged {len(staged)} files' + (f' in {a.stage}' if a.stage else '') + (f'; MISSING {missing}' if missing else ''))


if __name__ == '__main__':
    main()

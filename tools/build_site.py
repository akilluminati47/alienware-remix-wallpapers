"""Build the Cloudflare Pages site (site/) from web/ and the rendered videos.

  python -I tools/build_site.py [--videos TAG=DIR ...] [--media DIR] [--shots DIR] [--jobs N] [--no-encode]

Each scene is served from the newest render folder that has it (VIDEO_SETS, newest first); its downloads point at
that folder's GitHub release. The site itself shows no version numbers.

Media is encoded once into .media-cache/ (keyed by source size + mtime) and hard-linked into site/media:
  poster.webp   1600 px still at the README preview time
  hover.mp4     960 px H.264 (cards: plays on hover / in view)
  av1.mp4       2560 px AV1 10-bit (theatre, hero, monitor showroom)
  h264.mp4      1920 px H.264 (fallback where AV1 doesn't decode)
Every file stays under Cloudflare Pages' 25 MiB limit; the full-quality renders are GitHub release assets.
"""
import argparse, base64, hashlib, html, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB, SITE, CACHE = (os.path.join(ROOT, d) for d in ('web', 'site', '.media-cache-v3'))
def _ffbin():   # FFMPEG_BIN, else the WinGet Gyan build, else ffmpeg on PATH
    import glob, shutil
    if os.environ.get('FFMPEG_BIN'): return os.environ['FFMPEG_BIN']
    g = sorted(glob.glob(os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WinGet', 'Packages', 'Gyan.FFmpeg*', 'ffmpeg-*', 'bin')))
    return g[-1] if g else os.path.dirname(shutil.which('ffmpeg') or 'ffmpeg')
FFB = _ffbin()
FF, FP = os.path.join(FFB, 'ffmpeg.exe'), os.path.join(FFB, 'ffprobe.exe')
SLUG = 'akilluminati47/alienware-remix-wallpapers'
REPO_URL = f'https://github.com/{SLUG}'
SITE_URL = 'https://alienware-remix.pages.dev/'
LINKS_URL = 'https://links.akilluminati47.pages.dev/'
LIMIT = 24 * 2**20

# ───────────────────────────── catalogue ─────────────────────────────
C, M = 'classic', 'modern'
COL_NAME = {C: 'Classic', M: 'Modern'}
CATALOG = [
    # Each scene is served from its newest render (VIDEO_SETS below); GitHub keeps every release.
    # Classic Collection: the older Alienware wallpapers. The white head leads.
    dict(title='White Head', col=C, tone='#f4f6fb', blurb='The classic flat white head on black, eyes open, a soft halo breathing behind it.',
         moves=['The exact flat logo, redrawn from its traced outline so every line stays crisp', 'A soft halo breathes behind the head',
                'Haze and fine dust drift through the dark, never over the head']),
    dict(title='Nebula Head', col=C, tone='#5b7bff', blurb='A nebula held still inside the chrome dome, a smoky corona turning behind it.',
         moves=['The painted glare on the top-right rim flares into a glint twice per loop', 'Smoky blue corona turns slowly, flickers and breathes',
                'The nebula inside the dome stays exactly as painted', 'Violet eyes breathe with a soft glow']),
    dict(title='Red HUD', col=C, tone='#ff2a2a', blurb='The heads-up display wakes up: radar, chasers, level meters and energy packets.',
         moves=['Radar beam sweeps the main dial twice per loop', 'Dashes chase round the measured rings; tick bars run like a level meter',
                'Energy packets race along the thick arc and down the dot line', 'The red dot pings on the shared beat; an orange glow ripples down the pendant chains']),
    dict(title='Circuit Mandala', col=C, tone='#3fb4ff', blurb='Energy leaves the head and runs out along every branch of the circuit.',
         moves=['Pulses follow the traced line network outward from the head', 'White-hot fronts with fading blue wakes, two trains at different speeds',
                'The head halo flashes as each pulse leaves', 'Bright nodes flare; both lines of lettering untouched']),
    dict(title='Blue Mech', col=C, tone='#2f7dff', blurb='A mech crouched over an energy core that never stops throbbing.',
         moves=['The core throbs on the shared beat and blooms', 'Rays stream outward and slowly turn behind the mech',
                'Sparks fly out along the rays (never across the head)', 'Armour arcs crackle and the eyes breathe']),
    dict(title='Chrome Eclipse', col=C, tone='#e8ecf4', blurb='A black chrome head eclipsing a white corona.',
         moves=['The painted glare on the top-right rim flares into a glint twice per loop', 'Corona streamers flicker and sway',
                'The whole corona breathes on the shared clock', 'Faint stars twinkle far out; the head stays exactly as painted']),
    dict(title='Chrome Glow', col=C, tone='#36c8ff', blurb='A chrome head with cyan eyes, its glow radiating slowly out from the outline.',
         moves=['A ring of cyan glow radiates out from the exact outline of the head', 'The eyes light up as if lit from behind the glass',
                'The rim glow swells on the beat, twice per loop; the chrome itself never moves', 'Fine cyan dust far out in the dark']),
    dict(title='Brushed Head', col=C, tone='#c9cdd6', blurb='A brushed-metal head on pale paper, catching a sheen along its grain.',
         moves=['An anisotropic sheen follows the light along the grain', 'Soft window light drifts across the paper with the same light',
                'Chrome eyes catch the light, never a random glint', 'Paper extended for 21:9 with synthesised grain']),
    dict(title='Wordmark Black', col=C, tone='#dfe3ea', blurb='The wordmark on black with a light drifting behind the letters.',
         moves=['A soft light drifts along behind the lettering', 'Faint volumetric streaks fan out from it',
                'Haze and fine dust drift through the beam', 'Lettering redrawn exactly from its outline, never lit']),
    dict(title='Wordmark White', col=C, tone='#f3f3f1', blurb='The wordmark on paper with window light drifting across.',
         moves=['Window light with soft mullions drifts across the paper', 'Dust floats through the lit pane',
                'A gentle falloff breathes with the light', 'Lettering redrawn exactly from its outline']),
    # Modern Collection: today's alien head, the Aurora and Command Center art and the Alienware Arena wallpapers. The white head leads.
    dict(title='Modern Head', col=M, tone='#e9f1ff', blurb="Today's alien head in white on black, eyes open, a soft halo breathing behind it.",
         moves=['Traced from the logo and redrawn at 4K from its outline, 2x supersampled', 'A soft halo breathes behind the head',
                'Haze and fine dust drift through the dark, never over the head']),
    dict(title='Hex AlienFX Deep Blue', col=M, tone='#1f46ff', blurb='Hex grid and chrome head re-lit in deep AlienFX blues (#0026FF · #00098A · #0000FF).',
         moves=['Four AlienFX waves ripple through the hex grid per loop', 'The chrome head catches one soft light, with no orbiting hotspot',
                'Palette taken from real AWCC / GG lighting profiles']),
    dict(title='Hex AlienFX Aurora Blue', col=M, tone='#3d8bff', blurb='The hex-grid scene in aurora blues only, no pink.',
         moves=['Aurora-blue waves ripple through the hex grid', 'Head outlines redrawn from exact contours, 2x supersampled']),
    dict(title='Hex AlienFX', col=M, tone='#b44dff', blurb='The hex grid in stock AlienFX colours around the chrome head.',
         moves=['Cyan, violet, magenta and blue sweep the hex grid', 'Head outlines redrawn from exact contours, 2x supersampled']),
    dict(title='Negative Space', col=M, tone='#4de0c4', blurb='A black head over a pulsing aurora band.',
         moves=['The aurora band pulses and flows', 'A soft backlight moves behind the head, drawn from sub-pixel contours, 2x supersampled']),
    dict(title='Silver Minimal', col=M, tone='#d7dbe2', blurb='Light runs along the edge of a brushed-silver disc.',
         moves=['A highlight runs round the disc edge', 'The engraving is left exactly as it is']),
    dict(title='Dunes Hover', col=M, tone='#46b3ff', blurb='Aurora ribbons over moonlit dunes, the head hovering above.',
         moves=['Aurora ribbons flow across the sky', "The head is rebuilt from its traced outline, filled with the art's own gradient",
                'It hovers over the dunes while its eyes breathe with a soft glow', 'Native 4K from the original art']),
    dict(title='Dunes Ambient', col=M, tone='#3aa0ff', blurb='The dunes and aurora alone, with no logo.',
         moves=['Aurora ribbons flow over the dunes', 'Nothing else: a calm, logo-free loop in native 4K']),
    dict(title='Dreamscape', col=M, tone='#8a6bff', blurb='Dreamscape Dawn: aurora and drifting stars over the dunes, the head floating in the light.',
         moves=['Stars drift and twinkle', 'The head is rebuilt from its traced outline, filled with a gradient measured from the art',
                'It hovers gently while its eyes breathe with a soft glow']),
    dict(title='Monolith', col=M, tone='#ffb35c', blurb='A glowing pillar in a night desert; the astronaut’s shadow holds still under its slow light.',
         moves=['The pillar light breathes', 'The shadow stays anchored to the painted one and drifts only slightly, like a real shadow under a huge light']),
    dict(title='Portal Aurora Borealis', col=M, tone='#3dffb0', blurb='A portal beneath shifting northern lights.',
         moves=['Northern lights drift and fold', 'Reflections shimmer below']),
    dict(title='Portal Iridescent Magic', col=M, tone='#ff6bd5', blurb='An iridescent portal ring of shifting colour.',
         moves=['Iridescent colour flows round the ring', 'Light shimmers through the scene']),
]
# Newest first: a scene is served (preview + download) from the first folder that has its render; the tag is the
# GitHub release that holds those files. The site never shows a version.
PICS = os.path.join(os.path.expanduser('~'), 'Pictures')
VIDEO_SETS = [('v4.0', os.path.join(PICS, 'Alienware Remix v4')), ('v3.0', os.path.join(PICS, 'Alienware Remix v3'))]
POSTER_AT = {'Hex AlienFX Deep Blue': 0.5, 'Hex AlienFX Aurora Blue': 0.5, 'Hex AlienFX': 0.5}
HERO = ['Nebula Head', 'Red HUD', 'Dunes Hover', 'Circuit Mandala', 'Chrome Eclipse', 'Monolith', 'Blue Mech']
# og.gif reel (Discord / social embeds): (title, start s). Picked for colour range and low GIF cost: busy noise fields
# (Circuit Mandala, the portals) double the file size.
OG_SEQ = [('Nebula Head', 3.0), ('Red HUD', 2.0), ('Dunes Hover', 4.0), ('Hex AlienFX', 4.0), ('Chrome Eclipse', 5.0)]
OG = dict(w=800, h=420, fps=10, body=8, xf=3, hold=8, bayer=4, ver=1)

# monitors: screen edges in the 2000x1514 renders (px); curved screens bow top/bottom (quadratic in x).
# Re-measured 2026-12-08 from luminance profiles across each edge (sub-pixel crossings, least-squares fit):
# the AW3425DWM bottom had traced the bottom of the chin (1044.5), so the picture covered the chin and its
# lettering; the glass ends at 1009.5 + 10.4*u^2 (fit RMS 0.16 px). AW3225QF top/left/right/bottom tightened to
# the bezel's inner edge (were up to 1 px into it). AW2725DM measured as it was.
MONITORS = [
    dict(id='aw2725dm', name='AW2725DM', size='27″ QHD', aspect='wide', file='Asserts_Monitor_Front_AW2725DM_2000_1514.png',
         x0=171.5, x1=1846.5, top=(132.5, 0.0), bot=(1077.5, 0.0)),
    dict(id='aw3225qf', name='AW3225QF', size='32″ 4K QD-OLED', aspect='wide', file='Monitor_Front_AW3225QF_2000_1514.png',
         x0=181.0, x1=1818.0, top=(101.0, 0.0), bot=(1022.0, 0.0)),
    dict(id='aw3425dwm', name='AW3425DWM', size='34″ curved ultrawide', aspect='uw', file='Asserts_Monitor_Front_AW3425DWM_2000_1514.png',
         x0=96.5, x1=1902.5, top=(266.0, -14.0), bot=(1009.5, 10.4)),
]


def slugify(t): return re.sub(r'[^a-z0-9]+', '-', t.lower()).strip('-')
def run(cmd):   # idle priority: never slow the renderer
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=getattr(subprocess, "IDLE_PRIORITY_CLASS", 0))


def probe(p):
    j = json.loads(subprocess.run([FP, '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height:format=duration',
                                   '-of', 'json', p], capture_output=True, text=True, check=True).stdout)
    return j['streams'][0]['width'], j['streams'][0]['height'], float(j['format']['duration'])


ENC_VER = {'av1.mp4': 'crf20'}   # bump to re-encode one kind


def fresh(out, src):
    """cache hit if out exists and its stamp matches the source (and the encoder settings version)"""
    st = out + '.stamp'; key = f'{os.path.getsize(src)}:{int(os.path.getmtime(src))}' + ENC_VER.get(os.path.basename(out), '')
    return os.path.exists(out) and os.path.exists(st) and open(st).read() == key, (lambda: open(st, 'w').write(key))


def encode_variant(src, d, at):
    os.makedirs(d, exist_ok=True)
    jobs = {
        'poster.webp': lambda o: [FF, '-v', 'error', '-y', '-ss', str(at), '-i', src, '-frames:v', '1', '-vf', 'scale=1600:-2:flags=lanczos',
                                  '-c:v', 'libwebp', '-quality', '88', '-compression_level', '6', o],
        'lqip.jpg': lambda o: [FF, '-v', 'error', '-y', '-ss', str(at), '-i', src, '-frames:v', '1', '-vf', 'scale=32:-2:flags=area', '-q:v', '6', o],
        'hover.mp4': lambda o: [FF, '-v', 'error', '-y', '-i', src, '-an', '-vf', 'scale=960:-2:flags=lanczos', '-c:v', 'libx264', '-preset', 'slow',
                                '-crf', '25', '-maxrate', '3M', '-bufsize', '6M', '-pix_fmt', 'yuv420p', '-g', '60', '-movflags', '+faststart', o],
        'h264.mp4': lambda o: [FF, '-v', 'error', '-y', '-i', src, '-an', '-vf', 'scale=1920:-2:flags=lanczos', '-c:v', 'libx264', '-preset', 'slow',
                               '-crf', '18', '-maxrate', '9M', '-bufsize', '18M', '-pix_fmt', 'yuv420p', '-g', '120', '-movflags', '+faststart', o],
    }
    for name, cmd in jobs.items():
        o = os.path.join(d, name); ok, stamp = fresh(o, src)
        if not ok: run(cmd(o)); stamp()
    o = os.path.join(d, 'av1.mp4'); ok, stamp = fresh(o, src)
    if not ok:
        for crf in (20, 24, 28, 32):
            run([FF, '-v', 'error', '-y', '-i', src, '-an', '-vf', 'scale=2560:-2:flags=lanczos', '-c:v', 'libsvtav1', '-preset', '4', '-crf', str(crf),
                 '-g', '120', '-pix_fmt', 'yuv420p10le', '-svtav1-params', 'tune=0:scd=0', '-movflags', '+faststart', o])
            if os.path.getsize(o) <= LIMIT: break
        stamp()
    for name in ('h264.mp4', 'hover.mp4'):
        assert os.path.getsize(os.path.join(d, name)) <= LIMIT, (d, name)
    w, h, _ = probe(os.path.join(d, 'av1.mp4'))
    return {'av1_wh': [w, h]}


def build_monitors(media):
    import numpy as np, cv2
    out = []
    for m in MONITORS:
        d = os.path.join(CACHE, 'monitors'); os.makedirs(d, exist_ok=True)
        o = os.path.join(d, m['id'] + '.webp')
        src = os.path.join(media, 'Monitor Renders', m['file'])
        if not os.path.exists(o) or os.path.getmtime(o) < os.path.getmtime(__file__):
            im = cv2.imread(src, cv2.IMREAD_UNCHANGED)
            H, W = im.shape[:2]; ss = 4
            yy, xx = np.mgrid[0:H * ss, 0:W * ss].astype(np.float32) / ss
            cx, hw = (m['x0'] + m['x1']) / 2, (m['x1'] - m['x0']) / 2
            u2 = ((xx - cx) / hw) ** 2
            inside = (xx > m['x0']) & (xx < m['x1']) & (yy > m['top'][0] + m['top'][1] * u2) & (yy < m['bot'][0] + m['bot'][1] * u2)
            hole = cv2.resize(inside.astype(np.float32), (W, H), interpolation=cv2.INTER_AREA)
            a = im[..., 3].astype(np.float32) * (1 - hole)
            im[..., 3] = np.clip(a + 0.5, 0, 255).astype(np.uint8)
            cv2.imwrite(o, im, [cv2.IMWRITE_WEBP_QUALITY, 92])
        out.append({k: m[k] for k in ('id', 'name', 'size', 'aspect', 'x0', 'x1', 'top', 'bot')} | {'img': f'assets/img/monitors/{m["id"]}.webp', 'w': 2000, 'h': 1514})
    return out


def build_static_images(media, shots):
    import numpy as np, cv2
    d = os.path.join(CACHE, 'img'); os.makedirs(d, exist_ok=True)
    from PIL import Image
    # the clean 256 px head of alien_head_light.ico (the AW Remix Renderer's icon); the old .png was 113x158
    ico = Image.open(os.path.join(media, 'Logos & Icons', 'alien_head_light.ico'))
    ico.size = max(ico.info.get('sizes') or [ico.size])
    head = cv2.cvtColor(np.array(ico.convert('RGBA')), cv2.COLOR_RGBA2BGRA)
    ys, xs = np.nonzero(head[..., 3] > 8); head = head[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    sq = max(head.shape[:2]); fav = Image.new('RGBA', (sq, sq), (0, 0, 0, 0))
    fav.paste(Image.fromarray(cv2.cvtColor(head, cv2.COLOR_BGRA2RGBA)), ((sq - head.shape[1]) // 2, (sq - head.shape[0]) // 2))
    fav.save(os.path.join(d, 'favicon.ico'), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    for size, name in ((96, 'head-96.webp'), (256, 'head-256.webp')):
        r = cv2.resize(head, (int(head.shape[1] * size / head.shape[0]), size), interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(d, name), r, [cv2.IMWRITE_WEBP_QUALITY, 95])
    for size, name in ((32, 'favicon-32.png'), (180, 'apple-touch-icon.png'), (512, 'icon-512.png')):
        canvas = np.zeros((size, size, 4), np.uint8)
        if name != 'favicon-32.png': canvas[..., :3] = (14, 10, 8); canvas[..., 3] = 255
        s = int(size * (0.94 if name == 'favicon-32.png' else 0.72)); r = cv2.resize(head, (int(head.shape[1] * s / head.shape[0]), s), interpolation=cv2.INTER_AREA)
        y0, x0 = (size - r.shape[0]) // 2, (size - r.shape[1]) // 2
        a = r[..., 3:4] / 255.0; reg = canvas[y0:y0 + r.shape[0], x0:x0 + r.shape[1]]
        reg[..., :3] = (r[..., :3] * a + reg[..., :3] * (1 - a)).astype(np.uint8); reg[..., 3] = np.maximum(reg[..., 3], r[..., 3])
        cv2.imwrite(os.path.join(d, name), canvas)
    # making-of figures from the renderer's analysis output
    for src, name, w, g in (('classic/redhud_geom.png', 'mo-geometry.webp', 1600, 1), ('classic/circuit_lines.png', 'mo-circuit.webp', 1600, 1),
                            ('v3/mo_normals.png', 'mo-normals.webp', 1600, 1),
                            ('classic/mech_sam.png', 'mo-segment.webp', 960, 1), ('classic_redhud_diff.png', 'mo-motion.webp', 960, 0.72),
                            ('classic/wordblack_compare.png', 'mo-sdf.webp', 1400, 1)):
        p = os.path.join(shots, src)
        if os.path.exists(p):
            im = cv2.imread(p); im = cv2.resize(im, (w, int(im.shape[0] * w / im.shape[1])), interpolation=cv2.INTER_AREA) if im.shape[1] > w else im
            if g != 1: im = (np.power(im / 255.0, g) * 255 + 0.5).astype(np.uint8)   # lift a dark difference image
            cv2.imwrite(os.path.join(d, name), im, [cv2.IMWRITE_WEBP_QUALITY, 86])
    # ambient page background: the Command Center aurora animation, small and soft (it is blurred anyway)
    amb = os.path.join(media, 'Videos & Animations', 'DarkAnimationBackground.mp4')
    for name, cmd in (('ambient.mp4', ['-c:v', 'libx264', '-preset', 'slow', '-crf', '30', '-pix_fmt', 'yuv420p', '-movflags', '+faststart']),):
        o = os.path.join(d, name)
        if not os.path.exists(o):
            run([FF, '-v', 'error', '-y', '-i', amb, '-an', '-vf', 'scale=640:-2:flags=area,fps=30', *cmd, o])
    return d


def build_og_gif(walls):
    """og.gif for Discord / social embeds: an 800x420 crossfading reel of OG_SEQ under the site lockup (~1.4 MB).
    Built from the cached 1920 px H.264 encodes; a temporal hold keeps near-static pixels byte-identical so the GIF stays small."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    W, H, FPS, BODY, XF = (OG[k] for k in ('w', 'h', 'fps', 'body', 'xf'))
    seq = [(t, at, os.path.join(CACHE, slugify(t), 'wide', 'h264.mp4')) for t, at in OG_SEQ]
    seq = [s for s in seq if os.path.exists(s[2]) and any(w['title'] == s[0] for w in walls)]
    if not seq:   # partial build (renders still coming in): reel whatever is encoded
        seq = [(w['title'], 4.0, p) for w in walls[:5] for p in [os.path.join(CACHE, w['slug'], 'wide', 'h264.mp4')] if os.path.exists(p)]
    out = os.path.join(CACHE, 'og', 'og.gif'); st = out + '.stamp'
    key = json.dumps([OG, len(walls)] + [(t, at, os.path.getsize(p), int(os.path.getmtime(p))) for t, at, p in seq])
    if os.path.exists(out) and os.path.exists(st) and open(st).read() == key: return out, [t for t, _, _ in seq]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    n = BODY + 2 * XF

    def clip(p, at):
        raw = subprocess.run([FF, '-v', 'error', '-ss', str(at), '-i', p, '-frames:v', str(n), '-vf',
                              f'fps={FPS},scale={W}:-2:flags=lanczos,crop={W}:{H}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                             capture_output=True, check=True).stdout
        c = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.float32)
        assert len(c) == n, (p, len(c)); return c

    fd = os.path.join(WEB, 'assets', 'fonts')
    def font(name, size, wght):
        f = ImageFont.truetype(os.path.join(fd, name), size)
        try: f.set_variation_by_axes([wght])
        except Exception: pass
        return f
    sans, mono_f = 'space-grotesk-latin-wght-normal.woff2', 'jetbrains-mono-latin-wght-normal.woff2'
    bold, light, mono = font(sans, 30, 700), font(sans, 30, 400), font(mono_f, 12, 500)
    # base layer: bottom shade + ALIENWARE REMIX lockup (tracked, like the site nav) + facts line
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    a = np.broadcast_to(np.clip((y - 0.55) / 0.45, 0, 1) ** 1.6 * 0.78, (H, W))
    im = Image.fromarray(np.dstack([np.full((H, W), c, np.float32) for c in (5, 6, 11)] + [a * 255]).astype(np.uint8), 'RGBA')
    d = ImageDraw.Draw(im); x = 28
    for word, f, col in (('ALIENWARE', bold, (240, 243, 250, 255)), ('REMIX', light, (63, 224, 255, 255))):
        for ch in word: d.text((x, H - 74), ch, font=f, fill=col); x += d.textlength(ch, font=f) + 6.5
        x += 9
    d.text((30, H - 32), f'{len(walls)} ANIMATED WALLPAPERS  ·  4K + ULTRAWIDE  ·  60 FPS', font=mono, fill=(170, 178, 197, 255))
    base = np.asarray(im, np.float32); ba, bc = base[..., 3:] / 255, base[..., :3]

    def label(t):   # wallpaper name, bottom right: a coverage mask, tinted cyan in frame()
        m = Image.new('L', (W, H), 0); dl = ImageDraw.Draw(m); s = t.upper()
        dl.text((W - 28 - dl.textlength(s, font=mono), H - 32), s, font=mono, fill=255)
        return np.asarray(m, np.float32)[..., None] / 255
    cyan = np.array([63, 224, 255], np.float32)
    def frame(rgb, labs):
        f = rgb * (1 - ba) + bc * ba
        for m, k in labs:
            if k > 0: f = f * (1 - m * k) + cyan * (m * k)
        return f

    clips, labels = [clip(p, at) for _, at, p in seq], [label(t) for t, _, _ in seq]
    frames = []
    for i, c in enumerate(clips):   # body, then a smoothstep crossfade into the next clip; the last fades into the first
        j = (i + 1) % len(clips)
        frames += [frame(x, [(labels[i], 1)]) for x in c[XF:XF + BODY]]
        for k in range(XF):
            w = (k + 1) / (XF + 1); w = w * w * (3 - 2 * w)   # the old name fades out, then the new one fades in
            frames.append(frame(c[XF + BODY + k] * (1 - w) + clips[j][k] * w, [(labels[i], 1 - 2 * w), (labels[j], 2 * w - 1)]))
    for i in range(1, len(frames)):
        held = np.abs(frames[i] - frames[i - 1]).max(-1, keepdims=True) < OG['hold']
        frames[i] = np.where(held, frames[i - 1], frames[i])
    raw = b''.join(np.clip(f + 0.5, 0, 255).astype(np.uint8).tobytes() for f in frames)
    subprocess.run([FF, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-framerate', str(FPS), '-i', '-',
                    '-filter_complex', f'split[a][b];[a]palettegen=max_colors=256:stats_mode=full[p];'
                    f'[b][p]paletteuse=dither=bayer:bayer_scale={OG["bayer"]}:diff_mode=rectangle', '-loop', '0', out],
                   input=raw, check=True, creationflags=getattr(subprocess, 'IDLE_PRIORITY_CLASS', 0))
    open(st, 'w').write(key)
    return out, [t for t, _, _ in seq]


def discord_embed(walls, gif, alt):
    """Discord's Component Embed (inline JSON in index.html; the Open Graph tags stay the fallback). Max 3000 bytes."""
    n_c = sum(w['col'] == C for w in walls)
    button = lambda label, url: {'type': 2, 'style': 5, 'label': label, 'url': url}
    lines = [f'- **{len(walls)} wallpapers in two sets.** Classic ({n_c}): the older heads, HUD and wordmarks. Modern ({len(walls) - n_c}): today\'s head, the Aurora and Arena art.',
             '- **Seamless loops.** 60 fps, built so the last frame flows into the first.',
             '- **4K + ultrawide.** Up to 3840×2160 and 4096×1728, at full bitrate.',
             '- **Preview first.** Play any loop in the browser, full screen or on an Alienware monitor in the showroom.',
             '- **Free.** For Wallpaper Engine, Lively Wallpaper or any video wallpaper app.']
    payload = {'component': {'type': 17, 'accent_color': 0x3FE0FF, 'components': [
        {'type': 10, 'content': f'# [Alienware Remix]({SITE_URL})'},
        {'type': 10, 'content': 'Animated wallpapers that breathe. Seamless loops remixed from Alienware art, free in 4K and ultrawide.'},
        {'type': 12, 'items': [{'media': {'url': gif}, 'description': alt.split(': ', 1)[-1]}]},
        {'type': 10, 'content': "# What's inside"},
        {'type': 10, 'content': '\n'.join(lines)},
        {'type': 1, 'components': [button('Browse the wallpapers', SITE_URL), button('Download', f'{REPO_URL}/releases'),
                                   button('GitHub', REPO_URL), button('Links', 'https://links.akilluminati47.pages.dev')]},
        {'type': 10, 'content': 'An unofficial fan project. Not affiliated with Dell Technologies or Alienware.'}]}}
    text = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    size = len(text.encode('utf-8'))
    if size > 3000: raise SystemExit(f'build_site: the Discord embed is {size} bytes; the limit is 3000')
    print(f'Discord embed: {size} bytes')
    return text


def card_html(w, aspect):
    v = w['variants'].get(aspect) or w['variants'].get('wide') or next(iter(w['variants'].values()))   # partial builds
    has_uw = 'uw' in w['variants']
    dl = ''.join(f'<a class="chip-dl" href="{html.escape(x["url"])}" title="{x["label"]} · {x["mb"]:.0f} MB">{x["short"]}<small>{x["mb"]:.0f} MB</small></a>'
                 for x in w['variants'].values())
    return f'''<article class="card" data-slug="{w['slug']}" data-col="{w['col']}" data-uw="{int(has_uw)}" style="--tone:{w['tone']}">
  <a class="card-media" href="#w={w['slug']}" aria-label="Open {html.escape(w['title'])}" style="background-image:url({v['lqip']})">
    <img src="{v['poster']}" alt="{html.escape(w['title'])}, animated wallpaper still" loading="lazy" decoding="async" width="1600" height="{round(1600 * v['h'] / v['w'])}">
    <video muted loop playsinline preload="none" disablepictureinpicture tabindex="-1" aria-hidden="true"></video>
    <span class="card-badges"><span>{v['short']}</span><span>60 fps</span><span>{w['loop']:.0f} s loop</span></span>
    <span class="card-play" aria-hidden="true"></span>
  </a>
  <div class="card-body">
    <div class="card-head"><h3>{html.escape(w['title'])}</h3></div>
    <p>{html.escape(w['blurb'])}</p>
    <div class="card-dl">{dl}</div>
  </div>
</article>'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--videos', nargs='+', metavar='TAG=DIR', help='render folders, newest first (default: VIDEO_SETS)')
    ap.add_argument('--media', default=os.path.join(os.path.expanduser('~'), 'Pictures', 'Alienware Media'))
    ap.add_argument('--shots', default=os.environ.get('AW_REMIX_SHOTS', os.path.join(ROOT, '..', '.aw-remix', 'shots')))
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--no-encode', action='store_true')
    a = ap.parse_args()

    sets = [tuple(x.split('=', 1)) for x in a.videos] if a.videos else VIDEO_SETS
    files = {}   # scene -> (release tag, folder, {kind: file}) from the newest folder that has the scene
    for tag, folder in sets:
        found = {}
        for f in sorted(os.listdir(folder)):
            if f.endswith('.mp4') and ' - ' in f and not f.endswith('.partial.mp4'):
                scene, variant = f[:-4].split(' - ', 1); found.setdefault(scene, {})['uw' if variant.startswith('Ultrawide') else 'wide'] = f
        for scene, kinds in found.items(): files.setdefault(scene, (tag, folder, kinds))
    walls, tasks = [], []
    for e in CATALOG:
        if e['title'] not in files: print('missing', e['title']); continue
        tag, folder, kinds = files[e['title']]
        w = dict(slug=slugify(e['title']), title=e['title'], col=e['col'], tag=tag, tone=e['tone'], blurb=e['blurb'], moves=e['moves'], variants={})
        for kind in ('wide', 'uw'):
            f = kinds.get(kind)
            if not f: continue
            p = os.path.join(folder, f); W, H, dur = probe(p)
            variant = f[:-4].split(' - ', 1)[1]
            asset = f'{e["title"].replace(" ", "-")}_{variant.replace(" ", "-")}.mp4'
            short = ('4K' if W >= 3840 else 'QHD') if kind == 'wide' else '21:9'
            label = f'{"16:9" if kind == "wide" else "Ultrawide"} {W}×{H}'
            d = os.path.join(CACHE, w['slug'], kind)
            base = f'media/{w["slug"]}/{kind}/'
            w['loop'] = dur
            w['variants'][kind] = dict(w=W, h=H, short=short, label=label, mb=os.path.getsize(p) / 2**20, asset=asset,
                                       url=f'{REPO_URL}/releases/download/{tag}/{asset}',
                                       poster=base + 'poster.webp', hover=base + 'hover.mp4', av1=base + 'av1.mp4', h264=base + 'h264.mp4')
            tasks.append((p, d, POSTER_AT.get(e['title'], 4.0), w['variants'][kind]))
        walls.append(w)

    if not a.no_encode:
        def job(t):
            p, d, at, v = t; v.update(encode_variant(p, d, at)); print('  ok', os.path.relpath(d, CACHE), flush=True)
        with ThreadPoolExecutor(a.jobs) as ex: list(ex.map(job, tasks))
    if a.no_encode:   # only publish what is already encoded
        done = lambda d: all(os.path.exists(os.path.join(d, n + '.stamp')) for n in ('poster.webp', 'lqip.jpg', 'hover.mp4', 'h264.mp4', 'av1.mp4'))
        for w in walls: w['variants'] = {k: v for k, v in w['variants'].items() if done(os.path.join(CACHE, w['slug'], k))}
        walls = [w for w in walls if 'wide' in w['variants']]
        tasks = [t for t in tasks if done(t[1])]
    for p, d, at, v in tasks:
        for k in ('poster', 'hover', 'av1', 'h264'):   # cache-bust: /media is served immutable
            f = os.path.join(d, v[k].rsplit('/', 1)[1])
            if os.path.exists(f): v[k] += '?v=' + hashlib.sha1(f'{os.path.getsize(f)}:{os.path.getmtime(f)}'.encode()).hexdigest()[:8]
        lq = os.path.join(d, 'lqip.jpg')
        v['lqip'] = 'data:image/jpeg;base64,' + base64.b64encode(open(lq, 'rb').read()).decode() if os.path.exists(lq) else ''
        if 'av1_wh' not in v and os.path.exists(os.path.join(d, 'av1.mp4')): v['av1_wh'] = list(probe(os.path.join(d, 'av1.mp4'))[:2])

    monitors = build_monitors(a.media)
    imgd = build_static_images(a.media, a.shots)

    # ── assemble site/
    if os.path.exists(SITE): shutil.rmtree(SITE)
    shutil.copytree(WEB, SITE, ignore=shutil.ignore_patterns('index.html'))
    os.makedirs(os.path.join(SITE, 'assets', 'img', 'monitors'), exist_ok=True)
    for f in os.listdir(imgd): os.link(os.path.join(imgd, f), os.path.join(SITE, 'assets', 'img', f))
    for m in MONITORS: os.link(os.path.join(CACHE, 'monitors', m['id'] + '.webp'), os.path.join(SITE, 'assets', 'img', 'monitors', m['id'] + '.webp'))
    for w in walls:
        for kind in w['variants']:
            dst = os.path.join(SITE, 'media', w['slug'], kind); os.makedirs(dst, exist_ok=True)
            for n in ('poster.webp', 'hover.mp4', 'av1.mp4', 'h264.mp4'):
                s = os.path.join(CACHE, w['slug'], kind, n)
                if os.path.exists(s): os.link(s, os.path.join(dst, n))
    for f in ('favicon.ico', 'favicon-32.png', 'apple-touch-icon.png', 'icon-512.png'):
        shutil.copy(os.path.join(imgd, f), os.path.join(SITE, f))
    og_path, og_names = build_og_gif(walls)
    shutil.copy(og_path, os.path.join(SITE, 'og.gif'))
    og_img = f'{SITE_URL}og.gif?v=' + hashlib.sha1(open(og_path, 'rb').read()).hexdigest()[:8]
    og_alt = f'Alienware Remix: {", ".join(og_names[:-1])} and {og_names[-1]} crossfade in a looping reel of animated wallpapers.'

    # ── data + html
    def short(w): return {k: w[k] for k in ('slug', 'title', 'col', 'tone', 'blurb', 'moves', 'loop', 'variants')}
    hero = [slugify(t) for t in HERO if any(w['title'] == t for w in walls)] or [w['slug'] for w in walls[:5]]   # partial build: any
    data = dict(walls=[short(w) for w in walls], monitors=monitors, hero=hero, repo=REPO_URL)
    print('served from:', {t: sum(w['tag'] == t for w in walls) for t, _ in sets})
    n_files = sum(len(w['variants']) for w in walls)
    gb = sum(v['mb'] for w in walls for v in w['variants'].values()) / 1024
    mbs = [v['mb'] for w in walls for v in w['variants'].values()]
    mb_range = f'{int(min(mbs) // 10 * 10)}–{int(-(-max(mbs) // 10) * 10)} MB'
    tpl = open(os.path.join(WEB, 'index.html'), encoding='utf-8').read()
    ver = hashlib.sha1((open(os.path.join(WEB, 'assets', 'app.css'), 'rb').read() + open(os.path.join(WEB, 'assets', 'app.js'), 'rb').read())).hexdigest()[:10]
    rep = {
        '{{DATA}}': json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/'),
        '{{CARDS_CLASSIC}}': '\n'.join(card_html(w, 'wide') for w in walls if w['col'] == C),
        '{{CARDS_MODERN}}': '\n'.join(card_html(w, 'wide') for w in walls if w['col'] == M),
        '{{N_WALLS}}': str(len(walls)), '{{N_FILES}}': str(n_files), '{{N_CLASSIC}}': str(sum(w['col'] == C for w in walls)),
        '{{N_MODERN}}': str(sum(w['col'] == M for w in walls)), '{{GB}}': f'{gb:.1f}', '{{VER}}': ver, '{{REPO}}': REPO_URL,
        '{{RELEASES}}': f'{REPO_URL}/releases', '{{LINKS}}': LINKS_URL, '{{MB_RANGE}}': mb_range,
        '{{HERO_POSTER}}': next((w['variants']['wide']['poster'] for w in walls if w['slug'] == data['hero'][0]), ''),
        '{{SITE}}': SITE_URL, '{{OG_IMG}}': og_img, '{{OG_ALT}}': html.escape(og_alt),
        '{{OG_W}}': str(OG['w']), '{{OG_H}}': str(OG['h']),
        '{{DISCORD_EMBED}}': discord_embed(walls, og_img, og_alt),
    }
    for k, v in rep.items(): tpl = tpl.replace(k, v)
    assert '{{' not in tpl, re.findall(r'\{\{\w+\}\}', tpl)
    open(os.path.join(SITE, 'index.html'), 'w', encoding='utf-8').write(tpl)
    total = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(SITE) for f in fs)
    big = [os.path.join(r, f) for r, _, fs in os.walk(SITE) for f in fs if os.path.getsize(os.path.join(r, f)) > 25 * 2**20]
    print(f'site: {len(walls)} wallpapers, {n_files} files, {total / 2**20:.0f} MiB, over-limit {big}')


if __name__ == '__main__':
    main()

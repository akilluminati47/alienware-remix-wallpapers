"""Build the Cloudflare Pages site (site/) from web/ and the rendered videos.

  python -I tools/build_site.py [--videos DIR] [--media DIR] [--shots DIR] [--jobs N]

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
WEB, SITE, CACHE = (os.path.join(ROOT, d) for d in ('web', 'site', '.media-cache'))
def _ffbin():   # FFMPEG_BIN, else the WinGet Gyan build, else ffmpeg on PATH
    import glob, shutil
    if os.environ.get('FFMPEG_BIN'): return os.environ['FFMPEG_BIN']
    g = sorted(glob.glob(os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WinGet', 'Packages', 'Gyan.FFmpeg*', 'ffmpeg-*', 'bin')))
    return g[-1] if g else os.path.dirname(shutil.which('ffmpeg') or 'ffmpeg')
FFB = _ffbin()
FF, FP = os.path.join(FFB, 'ffmpeg.exe'), os.path.join(FFB, 'ffprobe.exe')
SLUG = 'akilluminati47/alienware-remix-wallpapers'
REPO_URL = f'https://github.com/{SLUG}'
LIMIT = 24 * 2**20

# ───────────────────────────── catalogue ─────────────────────────────
C, O = 'classic', 'originals'
CATALOG = [
    # Classic Collection — v2.0
    dict(title='Nebula Head', col=C, tone='#5b7bff', blurb='A nebula churns inside the chrome dome while a smoky corona turns behind it.',
         moves=['Nebula warps in place inside the dome, specks twinkle', 'Smoky blue corona rotates and flickers',
                'A light band climbs and falls along the chrome rim', 'Violet eyes pulse with a gliding glint']),
    dict(title='Red HUD', col=C, tone='#ff2a2a', blurb='The heads-up display wakes up: radar, chasers, level meters and energy packets.',
         moves=['Radar beam sweeps the main dial twice per loop', 'Dashes chase round the measured rings; tick bars run like a level meter',
                'Energy packets race along the thick arc and down the dot line', 'The red dot pings; an orange glow ripples down the pendant chains']),
    dict(title='Circuit Mandala', col=C, tone='#3fb4ff', blurb='Energy leaves the head and runs out along every branch of the circuit.',
         moves=['Pulses follow the traced line network outward from the head', 'White-hot fronts with fading blue wakes, two trains at different speeds',
                'The head halo flashes as each pulse leaves', 'Bright nodes flare; both lines of lettering untouched']),
    dict(title='Blue Mech', col=C, tone='#2f7dff', blurb='A mech crouched over an energy core that never stops throbbing.',
         moves=['The core throbs and blooms', 'Rays stream outward and slowly turn behind the mech',
                'Sparks fly out along the rays (never across the head)', 'Armour arcs crackle, the eyes flare']),
    dict(title='Chrome Eclipse', col=C, tone='#e8ecf4', blurb='A black chrome head eclipsing a white corona, with a diamond ring running round it.',
         moves=['Corona streamers flicker and sway', 'A diamond-ring glint circles the rim once per loop',
                'The whole corona breathes', 'Glints catch in the chrome eyes; faint stars far out']),
    dict(title='Chrome Glow', col=C, tone='#36c8ff', blurb='Studio light sweeps a chrome head with cyan eyes and a breathing rim glow.',
         moves=['A strip light reflected in the dome sweeps across and back', 'The cyan rim glow breathes with arcs running round it',
                'Eyes pulse with a glint gliding over the glass', 'Fine cyan dust far out in the dark']),
    dict(title='White Head', col=C, tone='#f4f6fb', blurb='The flat white head on black, backlit by a halo that breathes.',
         moves=['A halo breathes with a brighter arc orbiting once per loop', 'Haze and dust drift through the dark, never over the head',
                'A reflection glides across the black glass eyes', 'Head redrawn from a traced outline, 2x supersampled']),
    dict(title='Brushed Head', col=C, tone='#c9cdd6', blurb='A brushed-metal head on pale paper, catching a sheen along its grain.',
         moves=['An anisotropic sheen sweeps the metal, broken up by the grain', 'Soft window light drifts across the paper',
                'Chrome eyes catch glints', 'Paper extended for 21:9 with synthesised grain']),
    dict(title='Wordmark Black', col=C, tone='#dfe3ea', blurb='The wordmark on black with a light drifting behind the letters.',
         moves=['A soft light drifts along behind the lettering', 'Faint volumetric streaks fan out from it',
                'Haze and fine dust drift through the beam', 'Lettering redrawn exactly from its outline, never lit']),
    dict(title='Wordmark White', col=C, tone='#f3f3f1', blurb='The wordmark on paper with window light drifting across.',
         moves=['Window light with soft mullions drifts across the paper', 'Dust floats through the lit pane',
                'A gentle falloff breathes with the light', 'Lettering redrawn exactly from its outline']),
    # Originals — v1.0
    dict(title='Hex AlienFX Deep Blue', col=O, tone='#1f46ff', blurb='Hex grid and chrome head re-lit in deep AlienFX blues (#0026FF · #00098A · #0000FF).',
         moves=['Light ripples through the hex grid', 'The chrome head catches moving reflections', 'Palette taken from real AWCC / GG lighting profiles']),
    dict(title='Hex AlienFX Aurora Blue', col=O, tone='#3d8bff', blurb='The hex-grid scene in aurora blues only — no pink.',
         moves=['Aurora-blue light ripples through the hex grid', 'Head outlines redrawn from exact contours, 2x supersampled']),
    dict(title='Hex AlienFX', col=O, tone='#b44dff', blurb='The hex grid in stock AlienFX colours around the chrome head.',
         moves=['Cyan, violet, magenta and blue sweep the hex grid', 'Head outlines redrawn from exact contours, 2x supersampled']),
    dict(title='Negative Space', col=O, tone='#4de0c4', blurb='A black head over a pulsing aurora band.',
         moves=['The aurora band pulses and flows', 'The head is drawn from sub-pixel contours, 2x supersampled']),
    dict(title='Silver Minimal', col=O, tone='#d7dbe2', blurb='Light runs along the edge of a brushed-silver disc.',
         moves=['A highlight runs round the disc edge', 'The engraving is left exactly as it is']),
    dict(title='Dunes Hover', col=O, tone='#46b3ff', blurb='Aurora ribbons over moonlit dunes, the head hovering above.',
         moves=['Aurora ribbons flow across the sky', 'The head hovers gently over the dunes']),
    dict(title='Dunes Ambient', col=O, tone='#3aa0ff', blurb='The dunes and aurora alone — no logo.',
         moves=['Aurora ribbons flow over the dunes', 'Nothing else — a calm, logo-free loop']),
    dict(title='Dreamscape', col=O, tone='#8a6bff', blurb='Dreamscape Dawn: a drifting starfield over a glowing horizon.',
         moves=['Stars drift and twinkle', 'The head is lit clean of the starfield']),
    dict(title='Monolith', col=O, tone='#ffb35c', blurb='A glowing pillar in a night desert; the astronaut’s shadow sways with its light.',
         moves=['The pillar light breathes', 'The painted shadow moves with the light (depth-fitted ground plane)']),
    dict(title='Portal Aurora Borealis', col=O, tone='#3dffb0', blurb='A portal beneath shifting northern lights.',
         moves=['Northern lights drift and fold', 'Reflections shimmer below']),
    dict(title='Portal Iridescent Magic', col=O, tone='#ff6bd5', blurb='An iridescent portal ring of shifting colour.',
         moves=['Iridescent colour flows round the ring', 'Light shimmers through the scene']),
]
TAGS = {C: 'v2.0', O: 'v1.0'}
POSTER_AT = {'Hex AlienFX Deep Blue': 0.5, 'Hex AlienFX Aurora Blue': 0.5, 'Hex AlienFX': 0.5}
HERO = ['Nebula Head', 'Red HUD', 'Dunes Hover', 'Circuit Mandala', 'Chrome Eclipse', 'Monolith', 'Blue Mech']

# monitors: screen edges in the 2000x1514 renders (px); curved screens bow top/bottom (quadratic in x)
MONITORS = [
    dict(id='aw2725dm', name='AW2725DM', size='27″ QHD', aspect='wide', file='Asserts_Monitor_Front_AW2725DM_2000_1514.png',
         x0=171.5, x1=1846.5, top=(132.5, 0.0), bot=(1077.5, 0.0)),
    dict(id='aw3225qf', name='AW3225QF', size='32″ 4K QD-OLED', aspect='wide', file='Monitor_Front_AW3225QF_2000_1514.png',
         x0=180.5, x1=1817.5, top=(100.0, 0.0), bot=(1021.5, 0.0)),
    dict(id='aw3425dwm', name='AW3425DWM', size='34″ curved ultrawide', aspect='uw', file='Asserts_Monitor_Front_AW3425DWM_2000_1514.png',
         x0=96.5, x1=1902.5, top=(266.0, -14.0), bot=(1044.5, 11.0)),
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
    head = cv2.imread(os.path.join(media, 'Logos & Icons', 'alien_head_light.png'), cv2.IMREAD_UNCHANGED)
    ys, xs = np.nonzero(head[..., 3] > 8); head = head[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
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


def card_html(w, aspect):
    v = w['variants'].get(aspect) or w['variants']['wide']
    has_uw = 'uw' in w['variants']
    dl = ''.join(f'<a class="chip-dl" href="{html.escape(x["url"])}" title="{x["label"]} · {x["mb"]:.0f} MB">{x["short"]}<small>{x["mb"]:.0f} MB</small></a>'
                 for x in w['variants'].values())
    return f'''<article class="card" data-slug="{w['slug']}" data-col="{w['col']}" data-uw="{int(has_uw)}" style="--tone:{w['tone']}">
  <a class="card-media" href="#w={w['slug']}" aria-label="Open {html.escape(w['title'])}" style="background-image:url({v['lqip']})">
    <img src="{v['poster']}" alt="{html.escape(w['title'])} — animated wallpaper still" loading="lazy" decoding="async" width="1600" height="{round(1600 * v['h'] / v['w'])}">
    <video muted loop playsinline preload="none" disablepictureinpicture tabindex="-1" aria-hidden="true"></video>
    <span class="card-badges"><span>{v['short']}</span><span>60 fps</span><span>{w['loop']:.0f} s loop</span></span>
    <span class="card-play" aria-hidden="true"></span>
  </a>
  <div class="card-body">
    <div class="card-head"><h3>{html.escape(w['title'])}</h3><span class="card-tag">{w['tag']}</span></div>
    <p>{html.escape(w['blurb'])}</p>
    <div class="card-dl">{dl}</div>
  </div>
</article>'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--videos', default=os.path.join(os.path.expanduser('~'), 'Pictures', 'Alienware Remix'))
    ap.add_argument('--media', default=os.path.join(os.path.expanduser('~'), 'Pictures', 'Alienware Media'))
    ap.add_argument('--shots', default=os.environ.get('AW_REMIX_SHOTS', os.path.join(ROOT, '..', '.aw-remix', 'shots')))
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--no-encode', action='store_true')
    a = ap.parse_args()

    files = {}
    for f in sorted(os.listdir(a.videos)):
        if f.endswith('.mp4') and ' - ' in f and not f.endswith('.partial.mp4'):
            scene, variant = f[:-4].split(' - ', 1); files.setdefault(scene, {})['uw' if variant.startswith('Ultrawide') else 'wide'] = f
    walls, tasks = [], []
    for e in CATALOG:
        if e['title'] not in files: print('missing', e['title']); continue
        w = dict(slug=slugify(e['title']), title=e['title'], col=e['col'], tag=TAGS[e['col']], tone=e['tone'], blurb=e['blurb'], moves=e['moves'], variants={})
        for kind in ('wide', 'uw'):
            f = files[e['title']].get(kind)
            if not f: continue
            p = os.path.join(a.videos, f); W, H, dur = probe(p)
            variant = f[:-4].split(' - ', 1)[1]
            asset = f'{e["title"].replace(" ", "-")}_{variant.replace(" ", "-")}.mp4'
            short = ('4K' if W >= 3840 else 'QHD') if kind == 'wide' else '21:9'
            label = f'{"16:9" if kind == "wide" else "Ultrawide"} {W}×{H}'
            d = os.path.join(CACHE, w['slug'], kind)
            base = f'media/{w["slug"]}/{kind}/'
            w['loop'] = dur
            w['variants'][kind] = dict(w=W, h=H, short=short, label=label, mb=os.path.getsize(p) / 2**20, asset=asset,
                                       url=f'{REPO_URL}/releases/download/{TAGS[e["col"]]}/{asset}',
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
    for f in ('favicon-32.png', 'apple-touch-icon.png', 'icon-512.png'):
        shutil.copy(os.path.join(imgd, f), os.path.join(SITE, f))

    # ── data + html
    def short(w): return {k: w[k] for k in ('slug', 'title', 'col', 'tag', 'tone', 'blurb', 'moves', 'loop', 'variants')}
    data = dict(walls=[short(w) for w in walls], monitors=monitors, hero=[slugify(t) for t in HERO if any(w['title'] == t for w in walls)],
                repo=REPO_URL, releases={t: f'{REPO_URL}/releases/tag/{t}' for t in TAGS.values()})
    n_files = sum(len(w['variants']) for w in walls)
    gb = sum(v['mb'] for w in walls for v in w['variants'].values()) / 1024
    tpl = open(os.path.join(WEB, 'index.html'), encoding='utf-8').read()
    ver = hashlib.sha1((open(os.path.join(WEB, 'assets', 'app.css'), 'rb').read() + open(os.path.join(WEB, 'assets', 'app.js'), 'rb').read())).hexdigest()[:10]
    rep = {
        '{{DATA}}': json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/'),
        '{{CARDS_CLASSIC}}': '\n'.join(card_html(w, 'wide') for w in walls if w['col'] == C),
        '{{CARDS_ORIGINALS}}': '\n'.join(card_html(w, 'wide') for w in walls if w['col'] == O),
        '{{N_WALLS}}': str(len(walls)), '{{N_FILES}}': str(n_files), '{{N_CLASSIC}}': str(sum(w['col'] == C for w in walls)),
        '{{N_ORIGINALS}}': str(sum(w['col'] == O for w in walls)), '{{GB}}': f'{gb:.1f}', '{{VER}}': ver, '{{REPO}}': REPO_URL,
        '{{REL_V2}}': data['releases']['v2.0'], '{{REL_V1}}': data['releases']['v1.0'],
        '{{HERO_POSTER}}': next((w['variants']['wide']['poster'] for w in walls if w['slug'] == data['hero'][0]), ''),
    }
    for k, v in rep.items(): tpl = tpl.replace(k, v)
    assert '{{' not in tpl, re.findall(r'\{\{\w+\}\}', tpl)
    open(os.path.join(SITE, 'index.html'), 'w', encoding='utf-8').write(tpl)
    # og image: hero poster cropped to 1200x630
    import cv2
    hp = os.path.join(SITE, rep['{{HERO_POSTER}}'].split('?')[0])
    if os.path.exists(hp):
        im = cv2.imread(hp); h = int(im.shape[1] * 630 / 1200); y0 = (im.shape[0] - h) // 2
        cv2.imwrite(os.path.join(SITE, 'og.jpg'), cv2.resize(im[y0:y0 + h], (1200, 630), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 88])
    total = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(SITE) for f in fs)
    big = [os.path.join(r, f) for r, _, fs in os.walk(SITE) for f in fs if os.path.getsize(os.path.join(r, f)) > 25 * 2**20]
    print(f'site: {len(walls)} wallpapers, {n_files} files, {total / 2**20:.0f} MiB, over-limit {big}')


if __name__ == '__main__':
    main()

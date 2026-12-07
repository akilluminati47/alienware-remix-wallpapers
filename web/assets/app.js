/* Alienware Remix — fan site runtime. No dependencies. */
(() => {
'use strict';
document.documentElement.classList.add('js');
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const D = JSON.parse($('#wp-data').textContent);
const W = new Map(D.walls.map(w => [w.slug, w]));
const ORDER = D.walls.map(w => w.slug);
const MON = new Map(D.monitors.map(m => [m.id, m]));
const mq = q => matchMedia(q).matches;
const RM = mq('(prefers-reduced-motion: reduce)');
const TOUCH = mq('(hover: none), (pointer: coarse)');
const SMALL = () => innerWidth < 900;
const SAVE = !!(navigator.connection && navigator.connection.saveData);
const RVFC = 'requestVideoFrameCallback' in HTMLVideoElement.prototype;
const variant = (w, a) => w.variants[a] || w.variants.wide;
const fmtMB = mb => mb >= 1000 ? (mb / 1024).toFixed(2) + ' GB' : Math.round(mb) + ' MB';
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch {} } };
const play = v => { v._want = true; const p = v.play(); return p && p.catch ? p.catch(() => {}) : Promise.resolve(); };
const pause = v => { v._want = false; v.pause(); };

/* ── codec: AV1 10-bit where it decodes smoothly, H.264 otherwise ── */
let codec = 'h264';
const codecReady = (async () => {
  const t = document.createElement('video');
  if (!t.canPlayType('video/mp4; codecs="av01.0.12M.10"')) return;
  try {
    const r = await navigator.mediaCapabilities.decodingInfo({ type: 'file',
      video: { contentType: 'video/mp4; codecs="av01.0.12M.10"', width: 2560, height: 1440, bitrate: 8e6, framerate: 60 } });
    if (r.supported && (r.smooth || r.powerEfficient)) codec = 'av1';
  } catch { codec = 'av1'; }
})();
const webSrc = v => codec === 'av1' ? v.av1 : v.h264;
const FALLBACK = new Map();
D.walls.forEach(w => Object.values(w.variants).forEach(v => FALLBACK.set(v.av1, v.h264)));
let av1Fails = 0;
function guard(video) {   // AV1 error: retry once (decoders can hiccup), then H.264 for this video; two failures drop the site to H.264
  video.addEventListener('error', () => {
    const s = video.getAttribute('src');
    if (!FALLBACK.has(s)) return;
    const e = video.error, t = video.currentTime;
    console.warn('AV1 playback error', s, e && e.code, e && e.message);
    let next = s;
    if (video._retried === s) { next = FALLBACK.get(s); if (++av1Fails >= 2) codec = 'h264'; }
    video._retried = s;
    video.addEventListener('loadedmetadata', () => { try { video.currentTime = t; } catch {} }, { once: true });
    video.src = next; if (video._want) play(video);
  });
}

/* calls fn(video) once per presented frame of whichever video is bound */
class Frames {
  constructor(fn) { this.fn = fn; this.gen = 0; }
  bind(v) {
    const g = ++this.gen; if (!v) return;
    if (RVFC) {
      const cb = () => { if (g !== this.gen) return; this.fn(v); v.requestVideoFrameCallback(cb); };
      v.requestVideoFrameCallback(cb);
      if (v.readyState >= 2) this.fn(v);
    } else {
      let last = -1;
      const loop = () => { if (g !== this.gen) return; if (v.readyState >= 2 && v.currentTime !== last) { last = v.currentTime; this.fn(v); } requestAnimationFrame(loop); };
      requestAnimationFrame(loop);
    }
  }
  unbind() { this.gen++; }
}

/* ── toast ── */
const toastEl = $('.toast'); let toastT;
function toast(msg) { toastEl.textContent = msg; toastEl.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => toastEl.classList.remove('on'), 2600); }

/* ── nav, hero parallax, section tracking ── */
const nav = $('#nav'), hero = $('.hero');
let scrollQ = false;
function onScroll() {
  if (scrollQ) return; scrollQ = true;
  requestAnimationFrame(() => {
    scrollQ = false; const y = scrollY;
    nav.classList.toggle('solid', y > 24);
    if (!RM) hero.style.setProperty('--hs', Math.min(1, y / innerHeight).toFixed(3));
  });
}
addEventListener('scroll', onScroll, { passive: true }); onScroll();
const navLinks = new Map($$('.nav-links a').map(a => [a.getAttribute('href').slice(1), a]));
const jumps = new Map($$('[data-jump]').map(a => [a.dataset.jump, a]));
const secIn = new Map(['classic', 'originals', 'showroom', 'making', 'setup'].map(id => [id, false]));
const secIO = new IntersectionObserver(es => {
  es.forEach(e => secIn.set(e.target.id, e.isIntersecting));
  const cur = [...secIn].filter(([, v]) => v).map(([k]) => k).pop() || null;
  navLinks.forEach((a, id) => a.classList.toggle('on', id === cur));
  jumps.forEach((a, id) => a.classList.toggle('on', id === cur));
}, { rootMargin: '-45% 0px -50% 0px' });
secIn.forEach((_, id) => { const el = document.getElementById(id); if (el) secIO.observe(el); });

/* ── reveal + count-up ── */
const reveal = el => el.classList.add('in');
if (RM || !('IntersectionObserver' in window)) $$('.reveal, .card').forEach(reveal);
else {
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { reveal(e.target); io.unobserve(e.target); } }), { rootMargin: '0px 0px -6% 0px', threshold: 0.06 });
  $$('.reveal').forEach(el => io.observe(el));
  $$('.grid').forEach(g => $$('.card', g).forEach((c, i) => { c.style.setProperty('--d', (i % 3) * 0.07 + 's'); io.observe(c); }));
}
const cntIO = new IntersectionObserver(es => es.forEach(e => {
  if (!e.isIntersecting) return; cntIO.unobserve(e.target);
  const el = e.target, to = parseFloat(el.dataset.count), dec = +el.dataset.dec || 0;
  if (RM || !isFinite(to)) return;
  const t0 = performance.now(), dur = 1500;
  const step = t => { const k = Math.min(1, (t - t0) / dur), e3 = 1 - Math.pow(1 - k, 3); el.textContent = (to * e3).toFixed(dec); if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}), { threshold: 0.6 });
$$('[data-count]').forEach(el => cntIO.observe(el));

/* ── global aspect (16:9 / 21:9) ── */
let aspect = store.get('awr-aspect') || (screen.width / screen.height > 2.05 ? 'uw' : 'wide');
const aspBtns = $$('.seg-aspect .seg-b');

/* ── cards: poster → hover clip ── */
const cards = $$('.card').map(el => ({ el, w: W.get(el.dataset.slug), media: $('.card-media', el), img: $('.card-media img', el), video: $('video', el), badge: $('.card-badges span', el), on: false }));
cards.forEach(c => c.video.addEventListener('playing', () => { if (c.on) c.media.classList.add('playing'); }));
function cardApply(c) {
  const v = variant(c.w, aspect), only = aspect === 'uw' && !c.w.variants.uw;
  c.media.classList.toggle('contain', only);
  if (c.img.getAttribute('src') !== v.poster) { c.img.src = v.poster; c.media.style.backgroundImage = `url(${v.lqip})`; }
  c.badge.textContent = only ? '16:9 only' : v.short;
  c.src = v.hover;
  const cur = c.video.getAttribute('src');
  if (cur && cur !== v.hover) { c.media.classList.remove('playing'); c.video.src = v.hover; if (c.on) play(c.video); }
}
function cardOn(c) {
  if (c.on || SAVE) return; c.on = true; c.el.classList.add('live');
  if (!c.video.getAttribute('src')) c.video.src = c.src;
  play(c.video);
}
function cardOff(c) { if (!c.on) return; c.on = false; c.el.classList.remove('live'); c.media.classList.remove('playing'); pause(c.video); }
function cardsOff() { cards.forEach(cardOff); }
if (TOUCH) {   // phones: the card nearest the middle of the screen plays, one at a time
  const vis = new Map();
  const pick = () => {
    if (th.open) return;
    let best = null, bd = 1e9;
    vis.forEach((r, c) => { if (r < 0.6) return; const b = c.el.getBoundingClientRect(), d = Math.abs(b.top + b.height / 2 - innerHeight / 2); if (d < bd) { bd = d; best = c; } });
    cards.forEach(c => c === best ? cardOn(c) : cardOff(c));
  };
  const io = new IntersectionObserver(es => { es.forEach(e => vis.set(cards.find(c => c.media === e.target), e.intersectionRatio)); pick(); }, { threshold: [0, 0.3, 0.6, 0.8, 1] });
  cards.forEach(c => io.observe(c.media));
} else {
  cards.forEach(c => {
    c.el.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') cardOn(c); });
    c.el.addEventListener('pointerleave', () => cardOff(c));
    c.el.addEventListener('focusin', () => cardOn(c));
    c.el.addEventListener('focusout', e => { if (!c.el.contains(e.relatedTarget)) cardOff(c); });
  });
}
function setAspect(a, save) {
  aspect = a; if (save) store.set('awr-aspect', a);
  document.body.classList.toggle('uwmode', a === 'uw');
  aspBtns.forEach(b => { const on = b.dataset.aspect === a; b.classList.toggle('on', on); b.setAttribute('aria-checked', on); });
  cards.forEach(cardApply);
  if (sr.ready) { const want = a === 'uw' ? 'aw3425dwm' : 'aw3225qf'; if (sr.mon.aspect !== a) srSet(sr.slug, want); }
}
aspBtns.forEach(b => b.addEventListener('click', () => setAspect(b.dataset.aspect, true)));

/* ── hero: crossfading playlist ── */
const heroVs = $$('.hero-v'), np = $('.np');
const npTitle = $('.np-open'), npMeta = $('.np-meta'), npBar = $('.np-bar i'), npDl = $('.np-dl'), npPause = $('.np-pause');
let hi = 0, hcur = 0, heroPaused = RM, heroVisible = true, heroStarted = false;
heroVs.forEach(guard);
const heroAspect = () => innerWidth / innerHeight > 2.2 ? 'uw' : 'wide';
const heroSrc = w => { const v = variant(w, heroAspect()); return SMALL() || SAVE ? v.hover : webSrc(v); };
function heroMeta(w) {
  const v = variant(w, heroAspect());
  npTitle.textContent = w.title; npTitle.href = '#w=' + w.slug;
  npMeta.textContent = `${w.col === 'classic' ? 'Classic' : 'Originals'} ${w.tag} · ${Object.values(w.variants).map(x => x.short).join(' + ')} · ${Math.round(w.loop)} s loop`;
  npDl.href = v.url; npDl.textContent = 'Download ' + v.short; npDl.title = `${v.label} · ${fmtMB(v.mb)}`;
}
function heroLoad(el, w) { if (el.dataset.slug === w.slug && el.getAttribute('src') === heroSrc(w)) return; el.dataset.slug = w.slug; el._adv = false; el.preload = 'auto'; el.src = heroSrc(w); }
const heroActive = () => heroVs[hcur];
function heroShow(i) {
  hi = (i + D.hero.length) % D.hero.length;
  const w = W.get(D.hero[hi]), next = heroVs[1 - hcur], cur = heroVs[hcur];
  heroLoad(next, w); next._adv = false;
  try { next.currentTime = 0; } catch {}
  heroMeta(w);
  if (heroPaused || !heroVisible || th.open) { next.classList.add('on'); cur.classList.remove('on'); pause(cur); hcur = 1 - hcur; heroFrames.bind(next); return; }
  play(next).then(() => {
    if (heroVs[1 - hcur] !== next) return;
    next.classList.add('on'); cur.classList.remove('on'); hcur = 1 - hcur; heroFrames.bind(next);
    setTimeout(() => { if (!cur.classList.contains('on')) { pause(cur); heroLoad(cur, W.get(D.hero[(hi + 1) % D.hero.length])); } }, 1600);
  });
}
heroVs.forEach(el => {
  el.addEventListener('timeupdate', () => {
    if (el !== heroActive() || heroPaused || el._adv || !el.duration) return;
    if (el.currentTime > el.duration - 1.45) { el._adv = true; heroShow(hi + 1); }
  });
  el.addEventListener('ended', () => { if (el === heroActive() && !el._adv) { el._adv = true; heroShow(hi + 1); } });
});
const heroFrames = new Frames(v => npBar.style.setProperty('--p', (v.currentTime / (v.duration || 20)).toFixed(4)));
function heroRun(on) {   // play/pause whatever is on screen without touching the user's pause state
  const el = heroActive();
  if (on && !heroPaused && heroVisible && !th.open && heroStarted) { play(el); heroFrames.bind(el); } else pause(el);
}
function heroSetPaused(p) {
  heroPaused = p; np.classList.toggle('paused', p); npPause.classList.toggle('paused', p);
  npPause.setAttribute('aria-label', p ? 'Play' : 'Pause');
  if (!heroStarted && !p) heroStart(); else heroRun(!p);
}
function heroStart() {
  heroStarted = true; const w = W.get(D.hero[0]), el = heroVs[0];
  heroLoad(el, w); heroMeta(w); heroFrames.bind(el);
  if (!heroPaused) play(el).then(() => { el.classList.add('on'); heroLoad(heroVs[1], W.get(D.hero[1 % D.hero.length])); });
}
const heroSkip = d => { if (!heroStarted) { heroPaused = false; np.classList.remove('paused'); npPause.classList.remove('paused'); heroStarted = true; } else if (heroPaused) heroSetPaused(false); heroShow(hi + d); };
$('.np-next').addEventListener('click', () => heroSkip(1));
$('.np-prev').addEventListener('click', () => heroSkip(-1));
npPause.addEventListener('click', () => heroSetPaused(!heroPaused));
new IntersectionObserver(es => { heroVisible = es[0].isIntersecting; heroRun(heroVisible); }, { threshold: 0.05 }).observe(hero);

/* ── WebGL monitor: the video mapped onto the measured (and curved) panel ── */
const VS = 'attribute vec2 p;attribute vec2 st;varying vec2 v;void main(){v=st;gl_Position=vec4(p,0.,1.);}';
const FS = `#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
uniform sampler2D tex;uniform vec4 fit;uniform float on;varying vec2 v;
void main(){
  vec2 uv=v*fit.xy+fit.zw;
  vec2 q=step(vec2(0.),uv)*step(uv,vec2(1.));
  vec3 c=texture2D(tex,clamp(uv,0.,1.)).rgb*q.x*q.y;
  float sheen=(1.-smoothstep(0.,1.,distance(v,vec2(.2,-.3))))*.05;
  c=mix(vec3(.012,.013,.02),c,on)+sheen*(.4+.6*on);
  gl_FragColor=vec4(c,1.);
}`;
class MonitorView {
  constructor(el) {
    this.el = el; this.on = 0; this.va = 16 / 9; this.sa = 16 / 9; this.n = 0;
    this.cv = document.createElement('canvas');
    this.img = new Image(); this.img.className = 'mon-frame'; this.img.alt = ''; this.img.decoding = 'async'; this.img.draggable = false;
    el.append(this.cv, this.img);
    const o = { alpha: true, premultipliedAlpha: true, antialias: true };
    const gl = this.gl = this.cv.getContext('webgl2', o) || this.cv.getContext('webgl', o);
    if (!gl) { this.fail = true; return; }
    this.gl2 = typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext;
    const sh = (t, s) => { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); return x; };
    const p = gl.createProgram();
    gl.attachShader(p, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) { this.fail = true; return; }
    gl.useProgram(p);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    const ap = gl.getAttribLocation(p, 'p'), at = gl.getAttribLocation(p, 'st');
    gl.enableVertexAttribArray(ap); gl.vertexAttribPointer(ap, 2, gl.FLOAT, false, 16, 0);
    gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 16, 8);
    this.uFit = gl.getUniformLocation(p, 'fit'); this.uOn = gl.getUniformLocation(p, 'on');
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([3, 3, 5, 255]));
    for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_MIN_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    new ResizeObserver(() => this.resize()).observe(el);
  }
  setMonitor(m) {
    this.m = m; if (this.img.getAttribute('src') !== m.img) this.img.src = m.img;
    this.sa = m.aspect === 'uw' ? 3440 / 1440 : 16 / 9;
    if (this.fail) return this.placeFallback();
    const curved = m.top[1] !== 0 || m.bot[1] !== 0, TH = 0.22, N = curved ? 72 : 1, pad = 1.5;
    const cx = (m.x0 + m.x1) / 2, hw = (m.x1 - m.x0) / 2, out = [];
    for (let i = 0; i <= N; i++) {
      // a cylinder seen head-on: screen x ∝ sin(φ), so the picture is spread by φ, not by x
      const u = -1 + 2 * i / N, x = cx + (hw + pad) * u, X = x / 1000 - 1;
      const s = curved ? (Math.asin(u * Math.sin(TH)) / TH + 1) / 2 : (u + 1) / 2;
      const yt = m.top[0] + m.top[1] * u * u - pad, yb = m.bot[0] + m.bot[1] * u * u + pad;
      out.push(X, 1 - yt / 757, s, 0, X, 1 - yb / 757, s, 1);
    }
    const gl = this.gl; gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(out), gl.STATIC_DRAW); this.n = out.length / 4;
    this.draw();
  }
  setVideoAspect(va) { this.va = va; this.draw(); if (this.fail) this.placeFallback(); }
  placeFallback() {   // no WebGL: lay the <video> itself into the screen hole
    const m = this.m, v = this.fbVideo; if (!m || !v) return;
    Object.assign(v.style, { left: m.x0 / 20 + '%', top: m.top[0] / 15.14 + '%', width: (m.x1 - m.x0) / 20 + '%', height: (m.bot[0] - m.top[0]) / 15.14 + '%', opacity: 1, objectFit: 'cover' });
  }
  upload(v) {
    if (this.fail) return;
    if (v.readyState < 2) return;
    const gl = this.gl;
    try { gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, v); } catch { return; }
    if (this.gl2) { gl.generateMipmap(gl.TEXTURE_2D); if (!this.mip) { gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); this.mip = true; } }
    if (this.on < 1 && !this.fading) this.fadeIn(); else this.draw();
  }
  fadeIn() {
    this.fading = true; const t0 = performance.now();
    const step = t => { this.on = RM ? 1 : Math.min(1, (t - t0) / 650); this.draw(); if (this.on < 1) requestAnimationFrame(step); else this.fading = false; };
    requestAnimationFrame(step);
  }
  dim() { this.on = 0; this.draw(); }
  resize() {
    if (this.fail) return;
    const r = this.el.getBoundingClientRect(), d = Math.min(devicePixelRatio || 1, 2);
    const w = Math.round(r.width * d), h = Math.round(r.height * d);
    if (w && h && (this.cv.width !== w || this.cv.height !== h)) { this.cv.width = w; this.cv.height = h; this.draw(); }
  }
  draw() {
    if (this.fail || !this.n) return;
    const gl = this.gl, r = this.va / this.sa, cover = Math.abs(Math.log(r)) < 0.18;
    let sx = 1, sy = 1;
    if (cover) { if (r > 1) sx = 1 / r; else sy = r; } else { if (r > 1) sy = r; else sx = 1 / r; }
    gl.viewport(0, 0, this.cv.width, this.cv.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform4f(this.uFit, sx, sy, (1 - sx) / 2, (1 - sy) / 2); gl.uniform1f(this.uOn, this.on);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, this.n);
  }
}
const glow = c => { const x = c.getContext('2d', { alpha: false }); return v => { try { x.drawImage(v, 0, 0, c.width, c.height); } catch {} }; };

/* ── showroom ── */
const srEl = $('.sr-stage .monitor'), srMons = $('.sr-mons'), srRail = $('.sr-rail'), srCap = $('.sr-cap');
const sr = { ready: false, visible: false, slug: (D.hero.includes('red-hud') ? 'red-hud' : D.hero[0]), mon: null, video: null, mv: null };
D.monitors.forEach(m => {
  const b = document.createElement('button'); b.className = 'seg-b'; b.dataset.id = m.id; b.setAttribute('role', 'radio');
  b.innerHTML = `${m.name} <small>${m.size}</small>`; b.addEventListener('click', () => srSet(sr.slug, m.id)); srMons.append(b);
});
D.walls.forEach(w => {
  const b = document.createElement('button'); b.className = 'sr-item'; b.dataset.slug = w.slug; b.setAttribute('role', 'option');
  b.innerHTML = `<img src="${w.variants.wide.poster}" alt="" loading="lazy" decoding="async"><span>${w.title}</span>`;
  b.addEventListener('click', () => srSet(w.slug, sr.mon.id)); srRail.append(b);
});
function srInit() {
  if (sr.ready) return; sr.ready = true;
  const v = sr.video = document.createElement('video');
  v.muted = true; v.loop = true; v.playsInline = true; v.setAttribute('playsinline', ''); v.preload = 'auto'; v.className = 'src-v'; v.setAttribute('aria-hidden', 'true');
  guard(v); srEl.append(v);
  sr.mv = new MonitorView(srEl); sr.mv.fbVideo = v;
  const g = glow($('.sr-glow canvas'));
  sr.frames = new Frames(x => { sr.mv.upload(x); g(x); });
  sr.frames.bind(v);
  srSet(sr.slug, 'aw3425dwm');   // the curved ultrawide is the showpiece
  srEl.addEventListener('click', () => openWall(sr.slug, sr.mon.aspect === 'uw' && W.get(sr.slug).variants.uw ? 'uw' : 'wide', true));
  srEl.setAttribute('role', 'button'); srEl.setAttribute('tabindex', '0'); srEl.setAttribute('aria-label', 'Open in the player');
  srEl.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); srEl.click(); } });
}
function srSet(slug, monId) {
  const w = W.get(slug), m = MON.get(monId); sr.slug = slug; sr.mon = m;
  const v = variant(w, m.aspect), src = SMALL() || SAVE ? v.hover : webSrc(v);
  sr.mv.setMonitor(m); sr.mv.setVideoAspect(v.w / v.h);
  if (sr.video.getAttribute('src') !== src) { sr.mv.dim(); sr.video.src = src; sr.frames.bind(sr.video); }
  if (sr.visible && !th.open) play(sr.video);
  $$('.seg-b', srMons).forEach(b => { const on = b.dataset.id === m.id; b.classList.toggle('on', on); b.setAttribute('aria-checked', on); });
  $$('.sr-item', srRail).forEach(b => { const on = b.dataset.slug === slug; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
  const fitNote = m.aspect === 'uw' && !w.variants.uw ? ' · 16:9 version, pillarboxed' : m.aspect === 'uw' ? ' · ultrawide version' : '';
  srCap.innerHTML = `<b>${w.title}</b> on the ${m.name} · ${m.size}${fitNote}`;
}
function srRun(on) { if (!sr.ready) return; if (on && sr.visible && !th.open) play(sr.video); else pause(sr.video); }
new IntersectionObserver(es => es.forEach(e => {
  if (e.isIntersecting) srInit();
  sr.visible = e.isIntersecting && e.intersectionRatio > 0; srRun(true);
}), { rootMargin: '300px 0px' }).observe($('.sr-stage'));

/* ── theatre ── */
const th = $('#theater'), thV = $('.th-v'), thFrame = $('.th-frame'), thMonEl = $('.th-mon'), thBar = $('.th-time i'), thPlay = $('.th-play');
const thSeg = { a: $$('.th-aspect .seg-b'), v: $$('.th-view .seg-b'), q: $$('.th-q .seg-b') };
const T = { slug: null, a: 'wide', view: 'full', q: 'web', pushed: false, mv: null };
guard(thV);
const thGlow = glow($('.th-ambi canvas'));
const thFrames = new Frames(v => { thGlow(v); if (T.view === 'mon' && T.mv) T.mv.upload(v); thBar.style.setProperty('--p', (v.currentTime / (v.duration || 20)).toFixed(4)); });
new ResizeObserver(() => {   // the monitor keeps its 2000:1514 frame inside whatever space the stage has
  const w = thFrame.clientWidth, h = thFrame.clientHeight;
  if (w && h) thMonEl.style.width = Math.min(w, h * 2000 / 1514) + 'px';
}).observe(thFrame);
thV.addEventListener('waiting', () => thFrame.classList.add('loading'));
thV.addEventListener('loadstart', () => thFrame.classList.add('loading'));
['playing', 'canplay'].forEach(ev => thV.addEventListener(ev, () => thFrame.classList.remove('loading')));
thV.addEventListener('play', () => thPlay.classList.remove('paused'));
thV.addEventListener('pause', () => thPlay.classList.add('paused'));
thV.addEventListener('loadedmetadata', () => { if (thV._seekTo != null) { try { thV.currentTime = thV._seekTo % (thV.duration || 20); } catch {} thV._seekTo = null; } });
thV.addEventListener('error', () => {
  if (T.q !== 'orig') return;
  T.q = 'web'; toast('The original could not stream here. Use Download instead.'); thRender();
});
function background(on) { heroRun(on); srRun(on); if (!on) cardsOff(); ambient && (on ? ambient.play().catch(() => {}) : ambient.pause()); }
function openWall(slug, a, m) { location.hash = `w=${slug}` + (a === 'uw' ? '&a=uw' : '') + (m ? '&m=1' : ''); }
function thOpen(slug, o = {}) {
  const w = W.get(slug); if (!w) return;
  const keepTime = T.slug === slug && th.open;
  T.slug = slug;
  T.a = o.a && w.variants[o.a] ? o.a : w.variants[T.a] && th.open ? T.a : (w.variants[aspect] ? aspect : 'wide');
  if (o.m !== undefined) T.view = o.m ? 'mon' : 'full';
  if (!keepTime) T.q = 'web';
  if (!th.open) { th.showModal(); document.documentElement.classList.add('lock'); background(false); }
  thRender(keepTime);
}
function thSync() { history.replaceState(null, '', `#w=${T.slug}` + (T.a === 'uw' ? '&a=uw' : '') + (T.view === 'mon' ? '&m=1' : '')); }
function thRender(keepTime) {
  const w = W.get(T.slug), v = variant(w, T.a);
  th.style.setProperty('--tone', w.tone);
  $('.th-tag').textContent = `${w.col === 'classic' ? 'Classic' : 'Originals'} ${w.tag}`;
  $('.th-title h2').textContent = w.title;
  $('.th-blurb').textContent = w.blurb;
  $('.th-moves').innerHTML = w.moves.map(m => `<li>${m}</li>`).join('');
  $('.th-dl').innerHTML = Object.values(w.variants).map(x =>
    `<a class="dl-row" href="${x.url}" rel="noopener"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M6 10l6 6 6-6M4 21h16"/></svg>` +
    `<span><b>${x.label}</b><small>H.264 · 60 fps · ${Math.round(w.loop)} s seamless loop</small></span><em>${fmtMB(x.mb)}</em></a>`).join('');
  const frames = Math.round(w.loop * 60).toLocaleString('en-US');
  const prev = T.q === 'orig' && T.view !== 'mon' ? `Original · H.264 ${v.w}×${v.h}` : SMALL() || SAVE ? 'H.264 960 px' : codec === 'av1' ? `AV1 10-bit · ${v.av1_wh ? v.av1_wh.join('×') : '2560 px'}` : 'H.264 · 1920 px';
  $('.th-spec').innerHTML = [
    ['Collection', `${w.col === 'classic' ? 'Classic Collection' : 'Originals'} · ${w.tag}`],
    ['Files', Object.values(w.variants).map(x => x.label).join('<br>')],
    ['Loop', `${w.loop.toFixed(1)} s · ${frames} frames · 60 fps`],
    ['Video', 'H.264 High · BT.709 · MP4'],
    ['Playing', prev],
  ].map(([k, x]) => `<dt>${k}</dt><dd>${x}</dd>`).join('');
  const segOn = (list, key, val) => list.forEach(b => { const on = b.dataset[key] === val; b.classList.toggle('on', on); b.setAttribute('aria-checked', on); b.setAttribute('role', 'radio'); });
  thSeg.a.forEach(b => b.disabled = !w.variants[b.dataset.a]);
  segOn(thSeg.a, 'a', T.a); segOn(thSeg.v, 'v', T.view); segOn(thSeg.q, 'q', T.view === 'mon' ? 'web' : T.q);
  thSeg.q.forEach(b => b.disabled = T.view === 'mon' && b.dataset.q === 'orig');
  // source
  const src = T.q === 'orig' && T.view !== 'mon' ? v.url : SMALL() || SAVE ? v.hover : webSrc(v);
  if (thV.getAttribute('src') !== src) { thV._seekTo = keepTime ? thV.currentTime : null; thV.src = src; if (T.mv) T.mv.dim(); thFrames.bind(thV); }
  play(thV);
  // monitor view
  const mon = T.view === 'mon';
  thMonEl.hidden = !mon; thFrame.classList.toggle('mon', mon);
  if (mon) {
    if (!T.mv) { T.mv = new MonitorView(thMonEl); T.mv.fbVideo = null; }
    T.mv.setMonitor(MON.get(T.a === 'uw' ? 'aw3425dwm' : 'aw3225qf')); T.mv.setVideoAspect(v.w / v.h); T.mv.resize();
    if (T.mv.fail) { T.view = 'full'; thMonEl.hidden = true; thFrame.classList.remove('mon'); }
    else T.mv.upload(thV);
  }
  thSync();
}
function thStep(d) { const i = ORDER.indexOf(T.slug); thOpen(ORDER[(i + d + ORDER.length) % ORDER.length]); }
th.addEventListener('close', () => {
  pause(thV); thFrames.unbind(); thV.removeAttribute('src'); thV.load();
  document.documentElement.classList.remove('lock');
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  if (/(^|[#&])w=/.test(location.hash)) {
    if (T.pushed) { T.pushed = false; history.back(); } else history.replaceState(null, '', location.pathname + location.search);
  }
  T.slug = null; background(true);
});
th.addEventListener('click', e => { if (e.target === th) th.close(); });
$('.th-close').addEventListener('click', () => th.close());
$('.th-prev').addEventListener('click', () => thStep(-1));
$('.th-next').addEventListener('click', () => thStep(1));
thPlay.addEventListener('click', () => thV.paused ? play(thV) : pause(thV));
thSeg.a.forEach(b => b.addEventListener('click', () => { if (!b.disabled) { T.a = b.dataset.a; thRender(true); } }));
thSeg.v.forEach(b => b.addEventListener('click', () => { T.view = b.dataset.v; thRender(true); }));
thSeg.q.forEach(b => b.addEventListener('click', () => {
  if (b.disabled || T.q === b.dataset.q) return; T.q = b.dataset.q;
  if (T.q === 'orig') toast('Streaming the full-bitrate render from GitHub: it is large, so give it a moment.');
  thRender(true);
}));
const fs = () => document.fullscreenElement ? document.exitFullscreen() : thFrame.requestFullscreen && thFrame.requestFullscreen().catch(() => {});
$('.th-fs').addEventListener('click', fs);
thFrame.addEventListener('dblclick', fs);
$('.th-copy').addEventListener('click', () => {
  const url = location.origin + location.pathname + `#w=${T.slug}` + (T.a === 'uw' ? '&a=uw' : '');
  (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject()).then(() => toast('Link copied'), () => toast(url));
});
th.addEventListener('keydown', e => {
  if (e.altKey || e.ctrlKey || e.metaKey) return;
  const k = e.key, onCtl = e.target.closest('button, a');
  if (k === 'ArrowRight') thStep(1);
  else if (k === 'ArrowLeft') thStep(-1);
  else if (k === ' ' && !onCtl) thV.paused ? play(thV) : pause(thV);
  else if (k === 'f' || k === 'F') fs();
  else if (k === 'm' || k === 'M') { T.view = T.view === 'mon' ? 'full' : 'mon'; thRender(true); }
  else if ((k === 'a' || k === 'A') && W.get(T.slug).variants.uw) { T.a = T.a === 'uw' ? 'wide' : 'uw'; thRender(true); }
  else return;
  e.preventDefault();
});

/* ── routing: #w=slug[&a=uw][&m=1] ── */
function route(fromNav) {
  const h = new URLSearchParams(location.hash.slice(1)), slug = h.get('w');
  if (slug && W.has(slug)) { if (!th.open && fromNav) T.pushed = true; thOpen(slug, { a: h.get('a') || undefined, m: h.get('m') === '1' }); }
  else if (th.open) { T.pushed = false; th.close(); }
}
addEventListener('hashchange', () => route(true));

/* ── ambient page video ── */
const ambient = $('.ambient');
if (ambient && (RM || SAVE)) { ambient.removeAttribute('autoplay'); ambient.pause(); }

/* ── boot ── */
setAspect(aspect, false);
np.classList.toggle('paused', heroPaused); npPause.classList.toggle('paused', heroPaused);
heroMeta(W.get(D.hero[0]));
codecReady.then(() => {
  if (!RM) heroStart();
  if (location.hash.includes('w=')) route(false);
});
})();

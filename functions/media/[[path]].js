// Byte-range support for the preview videos. Pages' static asset server answers a Range request with the
// whole file (200); Safari will not play <video> without 206 partial responses, and seeking is slower.
export async function onRequest({ request, next }) {
  const range = request.headers.get('Range');
  const res = await next();
  if (!range || res.status !== 200 || !res.body || request.method !== 'GET') return res;
  const m = /^bytes=(\d*)-(\d*)$/.exec(range.trim());
  if (!m) return res;
  let size = Number(res.headers.get('Content-Length')), buf = null;
  if (!size) { buf = new Uint8Array(await res.arrayBuffer()); size = buf.byteLength; }   // no length: buffer (≤ 24 MiB)
  if (!size) return res;
  let start, end;
  if (m[1] === '') {                       // suffix range: the last N bytes
    const n = Number(m[2]); if (!n) return res;
    start = Math.max(0, size - n); end = size - 1;
  } else {
    start = Number(m[1]); end = m[2] === '' ? size - 1 : Math.min(Number(m[2]), size - 1);
  }
  const h = new Headers(res.headers);
  h.set('Accept-Ranges', 'bytes');
  h.delete('Content-Encoding');
  if (start >= size || start > end) {
    if (!buf) res.body.cancel();
    return new Response(null, { status: 416, headers: { 'Content-Range': `bytes */${size}`, 'Accept-Ranges': 'bytes' } });
  }
  h.set('Content-Range', `bytes ${start}-${end}/${size}`);
  h.set('Content-Length', String(end - start + 1));
  const body = buf ? buf.subarray(start, end + 1) : start === 0 && end === size - 1 ? res.body : slice(res.body, start, end + 1);
  return new Response(body, { status: 206, headers: h });
}

function slice(body, start, stop) {
  let pos = 0;
  return body.pipeThrough(new TransformStream({
    transform(chunk, ctl) {
      const a = pos, b = pos + chunk.byteLength; pos = b;
      if (b > start && a < stop) ctl.enqueue(chunk.subarray(Math.max(0, start - a), Math.min(chunk.byteLength, stop - a)));
      if (b >= stop) ctl.terminate();
    },
  }));
}

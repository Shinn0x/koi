// Koi's page server: checks the key, serves the page, and passes /api to the helper on this computer.
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path';
import { timingSafeEqual, createHash } from 'node:crypto'; import { fileURLToPath } from 'node:url';

const TYPES = { html: 'text/html; charset=utf-8', css: 'text/css; charset=utf-8', js: 'text/javascript; charset=utf-8', svg: 'image/svg+xml', png: 'image/png', woff2: 'font/woff2', txt: 'text/plain; charset=utf-8' };
const TEXT = 'text/plain; charset=utf-8';
const VIEW = { md: TEXT, txt: TEXT, csv: TEXT, tsv: TEXT, html: TYPES.html, svg: TYPES.svg, png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', webp: 'image/webp', pdf: 'application/pdf' };
const PAGE_RULES = "default-src 'none'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data: blob:; connect-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
// A file an agent made may hold anything: it can show itself, but not run scripts or load things from elsewhere.
const FILE_RULES = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; frame-ancestors 'self'";
const PDF_RULES = "frame-ancestors 'self'";  // browsers' own PDF viewers don't start inside a sandbox
const LOCKED = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Koi needs its key</title><style>body{font:1rem/1.6 Inter,system-ui,sans-serif;color:#1a1a1a;background:#fff;display:grid;place-content:center;min-height:90vh;margin:0;padding:1rem}main{max-width:26rem;border:1.5px solid #1a1a1a;border-radius:24px;padding:2rem;box-shadow:-8px 8px 0 #ffb08a}h1{font-size:1.75rem;line-height:1.1;letter-spacing:-.025em;margin:0 0 .75rem}p{margin:.5rem 0;color:#57534e}code{background:#f5f5f4;color:#1a1a1a;border-radius:8px;padding:.15rem .5rem}</style><main><h1>Koi needs its key</h1><p>In a terminal on the computer where Koi runs, type:</p><p><code>koi url</code></p><p>Then open the address it shows.</p></main></html>`;
const LIMIT = 200000;

const digest = s => createHash('sha256').update(s).digest();
const same = (a, b) => timingSafeEqual(digest(a), digest(b));

export function start({ run, web, port, host }) {
  const root = path.resolve(web);
  const key = () => { try { return fs.readFileSync(path.join(run, 'key'), 'utf8').trim(); } catch { return ''; } };
  const allowed = given => { const k = key(); return !!k && !!given && same(given, k); };

  const send = (res, status, body, headers = {}) => { res.writeHead(status, { 'Content-Security-Policy': PAGE_RULES, 'Cache-Control': 'no-store', ...headers }); res.end(body); };
  const sorry = (res, status, error) => send(res, status, JSON.stringify({ error }), { 'Content-Type': 'application/json' });
  const locked = res => send(res, 401, LOCKED, { 'Content-Type': TYPES.html, 'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'" });

  function page(res, pathname) {
    const file = path.resolve(root, '.' + (pathname === '/' ? '/index.html' : pathname));
    if (!file.startsWith(root + path.sep) || pathname.includes('\0')) return sorry(res, 404, 'Not found.');
    fs.readFile(file, (err, data) => err ? sorry(res, 404, 'Not found.') : send(res, 200, data, { 'Content-Type': TYPES[path.extname(file).slice(1)] ?? 'application/octet-stream', 'Cache-Control': 'no-cache' }));
  }

  function fileHeaders(from, download) {
    const name = /filename\*=UTF-8''(\S+)/.exec(from['content-disposition'] ?? '')?.[1] ?? 'file', type = VIEW[name.split('.').pop().toLowerCase()], show = type && !download;
    return { 'Content-Type': type ?? 'application/octet-stream', 'Content-Length': from['content-length'], 'Content-Disposition': `${show ? 'inline' : 'attachment'}; filename*=UTF-8''${name}`, 'Content-Security-Policy': type === VIEW.pdf ? PDF_RULES : FILE_RULES };
  }

  function api(req, res, pathname, download, body) {
    const isFile = /^\/agents\/[^/]+\/files\/[^/]+$/.test(pathname);
    const up = http.request({ socketPath: path.join(run, 'koi.sock'), path: pathname, method: req.method, headers: body ? { 'Content-Type': 'application/json', 'Content-Length': body.length } : {} }, from => {
      const headers = isFile && from.statusCode === 200 ? fileHeaders(from.headers, download) : { 'Content-Type': from.headers['content-type'] ?? 'application/json' };
      res.writeHead(from.statusCode, { 'Content-Security-Policy': PAGE_RULES, 'Cache-Control': 'no-store', ...headers }); res.flushHeaders(); from.pipe(res); from.on('error', () => res.destroy());
    });
    up.on('error', () => res.headersSent ? res.destroy() : sorry(res, 503, 'Koi’s helper isn’t running. Start it with: koi up'));
    res.on('close', () => up.destroy()); up.end(body);
  }

  const server = http.createServer(async (req, res) => {
    res.setHeader('X-Content-Type-Options', 'nosniff'); res.setHeader('Referrer-Policy', 'no-referrer'); res.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
    // Only names that always mean this computer, so another site can't point its own name here.
    if (!/^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(req.headers.host ?? '')) return sorry(res, 403, 'Open Koi at localhost.');
    if (!['GET', 'HEAD', 'POST'].includes(req.method)) return sorry(res, 405, 'Koi doesn’t do that.');
    let pathname; const [raw, query = ''] = req.url.split('?'), params = new URLSearchParams(query);
    try { pathname = decodeURIComponent(raw); } catch { return sorry(res, 404, 'Not found.'); }

    if (pathname === '/' && allowed(params.get('key'))) return send(res, 303, '', { Location: '/', 'Set-Cookie': `koi_${req.headers.host.match(/:(\d+)$/)?.[1] ?? 80}=${key()}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000` });
    const isApi = pathname.startsWith('/api/');
    // Browsers share cookies between ports, so each Koi has its own name and looks for its own key.
    if (![...(req.headers.cookie ?? '').matchAll(/(?:^|;\s*)koi_\d+=([^;]*)/g)].some(c => allowed(c[1]))) return isApi ? sorry(res, 401, 'Koi needs its key. Run koi url and open the address it shows.') : locked(res);
    if (!isApi) return req.method === 'POST' ? sorry(res, 405, 'Koi doesn’t do that.') : page(res, pathname);

    // Only these plain addresses go through. /hook, which Claude Code itself uses, must not.
    if (!/^\/api\/(events|folders|agents(\/[\w-]+)*)$/.test(raw)) return sorry(res, 404, 'Koi doesn’t know that address.');
    if (req.method !== 'POST') return api(req, res, raw.slice(4), params.has('download'));
    if (req.headers.origin !== `http://${req.headers.host}`) return sorry(res, 403, 'That request came from another site.');
    const parts = []; let size = 0;
    try { for await (const c of req) { size += c.length; if (size <= LIMIT) parts.push(c); else if (size > LIMIT * 20) return req.destroy(); } } catch { return; }
    if (size > LIMIT) return sorry(res, 413, 'That message is too long.');
    api(req, res, raw.slice(4), false, Buffer.concat(parts));
  });
  return new Promise((done, fail) => { server.once('error', fail); server.listen(port, host, () => done(server)); });
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (process.argv[2] === 'install') await import('./installer.mjs');
  else {
    for (const s of ['SIGTERM', 'SIGINT']) process.on(s, () => process.exit(0));
    await start({ run: process.env.KOI_RUN ?? '/koi', web: process.env.KOI_WEB ?? fileURLToPath(new URL('../web/dist', import.meta.url)), port: 4747, host: '0.0.0.0' }); console.log('Koi’s page is ready. Run koi url to see its address.');
  }
}

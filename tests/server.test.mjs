import { test, before, after } from 'node:test'; import assert from 'node:assert/strict';
import http from 'node:http'; import net from 'node:net'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
import { start } from '../server/server.mjs';

const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'koi-')), run = path.join(dir, 'run'), web = path.join(dir, 'web'), KEY = 'k'.repeat(43), COOKIE = `koi_1=${KEY}`;
let helper, server, port, seen = [], pushed;
const files = { a1: ['doc', 'nöte.md', '# Hi'], a2: ['page', 'x.html', '<script>1</script>'], a3: ['image', 'x.svg', '<svg/>'], a4: ['doc', 'x.pdf', '%PDF'], a5: ['file', 'x.zip', 'PK'], a6: ['doc', 'x.docx', 'PK'] };

before(async () => {
  fs.mkdirSync(run); fs.mkdirSync(path.join(web, 'fonts'), { recursive: true }); fs.writeFileSync(path.join(run, 'key'), KEY + '\n'); fs.writeFileSync(path.join(web, 'index.html'), '<h1>Koi</h1>'); fs.writeFileSync(path.join(web, 'main.js'), '1'); fs.writeFileSync(path.join(dir, 'secret.txt'), 'no');
  helper = http.createServer(async (q, r) => {
    let body = ''; for await (const c of q) body += c; seen.push({ method: q.method, url: q.url, body, headers: q.headers });
    if (q.url === '/events') { r.writeHead(200, { 'Content-Type': 'text/event-stream' }); r.write('event: all\ndata: []\n\n'); pushed = r; return; }
    const f = files[q.url.split('/').pop()];
    if (f) { r.writeHead(200, { 'X-Koi-Kind': f[0], 'Content-Length': Buffer.byteLength(f[2]), 'Content-Disposition': `attachment; filename*=UTF-8''${encodeURIComponent(f[1])}` }); return r.end(f[2]); }
    r.writeHead(q.url.endsWith('/remove') ? 409 : 202, { 'Content-Type': 'application/json' }); r.end(q.url.endsWith('/remove') ? '{"error":"Stop it first."}' : '{"ok":1}');
  }); await new Promise(d => helper.listen(path.join(run, 'koi.sock'), d));
  server = await start({ run, web, port: 0, host: '127.0.0.1' }); port = server.address().port;
});
after(() => { for (const s of [server, helper].filter(Boolean)) { s.closeAllConnections(); s.close(); } fs.rmSync(dir, { recursive: true }); });

const ask = (url, { method = 'GET', headers = {}, body, on = port } = {}) => new Promise((done, fail) => { const q = http.request({ port: on, path: url, method, headers: { host: `localhost:${on}`, ...headers } }, r => { let d = ''; r.setEncoding('utf8'); r.on('data', c => d += c); r.on('end', () => done({ status: r.statusCode, headers: r.headers, body: d })); }); q.on('error', fail); q.end(body); });
const get = (url, h = {}) => ask(url, { headers: { cookie: COOKIE, ...h } });
const post = (url, body, h = {}) => ask(url, { method: 'POST', body: JSON.stringify(body), headers: { cookie: COOKIE, origin: `http://localhost:${port}`, 'content-type': 'application/json', ...h } });

test('without the key, a page says how to get in', async () => { for (const [u, h] of [['/', {}], ['/main.js', {}], ['/', { cookie: 'koi_1=wrong' }], ['/?key=wrong', {}]]) { const r = await ask(u, { headers: h }); assert.equal(r.status, 401); assert.match(r.body, /koi url/); assert.doesNotMatch(r.body, /k{43}/); } });
test('without the key, the API answers in JSON and nothing reaches the helper', async () => { seen = []; const r = await ask('/api/folders'); assert.equal(r.status, 401); assert.ok(JSON.parse(r.body).error); assert.equal(seen.length, 0); });
test('the key in the address becomes a private cookie', async () => { const r = await ask(`/?key=${KEY}`); assert.equal(r.status, 303); assert.equal(r.headers.location, '/'); const c = r.headers['set-cookie'][0]; for (const p of [`koi_${port}=${KEY}`, 'HttpOnly', 'SameSite=Strict', 'Path=/']) assert.ok(c.includes(p), p); });
test('two Kois on one browser do not log each other out', async () => {
  const name = async on => (await ask(`/?key=${KEY}`, { headers: { host: `localhost:${on}` } })).headers['set-cookie'][0].split('=')[0]; assert.notEqual(await name(4747), await name(4748));
  assert.equal((await get('/', { cookie: `koi_4747=another-koi; koi_4748=${KEY}` })).status, 200);
});
test('the page and its files load with the key', async () => { const r = await get('/'); assert.equal(r.status, 200); assert.match(r.body, /Koi/); assert.match(r.headers['content-type'], /text\/html/); assert.match((await get('/main.js')).headers['content-type'], /javascript/); });
test('only localhost is served', async () => { for (const host of ['evil.com', `evil.com:${port}`, 'localhost.evil.com']) assert.equal((await get('/', { host })).status, 403, host); for (const host of [`127.0.0.1:${port}`, 'localhost:9999', `[::1]:${port}`]) assert.equal((await get('/', { host })).status, 200, host); });
test('an empty host is refused', async () => { const said = await new Promise(d => { let t = ''; net.connect(port, '127.0.0.1').on('data', c => t += c).on('close', () => d(t)).write(`GET / HTTP/1.1\r\nHost:\r\nCookie: ${COOKIE}\r\nConnection: close\r\n\r\n`); }); assert.match(said, /^HTTP\/1\.1 403/); });
test('other sites cannot send actions', async () => { seen = []; for (const origin of ['http://evil.com', 'http://localhost:3000', 'null', '']) assert.equal((await post('/api/agents/x/stop', {}, { origin })).status, 403, origin); assert.equal(seen.length, 0); });
test('actions pass through with their answer', async () => { seen = []; const r = await post('/api/agents/koi-1/send', { text: 'hé' }); assert.equal(r.status, 202); assert.equal(r.body, '{"ok":1}'); assert.deepEqual([seen[0].url, seen[0].body, seen[0].headers.cookie], ['/agents/koi-1/send', '{"text":"hé"}', undefined]); const no = await post('/api/agents/koi-1/remove', {}); assert.equal(no.status, 409); assert.equal(JSON.parse(no.body).error, 'Stop it first.'); });
test('the permission hook is not reachable from the page', async () => { seen = []; for (const u of ['/api/hook', '/api//hook', '/api/agents/../hook', '/api/%68ook', '/api/agents/%2e%2e/hook']) assert.equal((await post(u, {})).status, 404, u); assert.equal(seen.length, 0); });
test('live updates stream straight away', async () => { const got = await new Promise(done => { const q = http.get({ port, path: '/api/events', headers: { host: `localhost:${port}`, cookie: COOKIE } }, r => { let d = ''; r.setEncoding('utf8'); r.on('data', c => { d += c; if (d.includes('all')) pushed.write('event: gone\ndata: "x"\n\n'); if (d.includes('gone')) { q.destroy(); done([r.headers['content-type'], d]); } }); }); }); assert.match(got[0], /event-stream/); assert.match(got[1], /event: gone/); await new Promise(d => setTimeout(d, 100)); assert.ok(pushed.destroyed, 'the helper hears that the page left'); });
test('files outside the page folder are not served', async () => { for (const u of ['/../secret.txt', '/%2e%2e/secret.txt', '/..%2fsecret.txt', '/fonts', '/nope', '/%00', '/%']) assert.equal((await get(u)).status, 404, u); });
test('viewable files open safely, others only download', async () => {
  const f = id => get(`/api/agents/x/files/${id}`); let r = await f('a1'); assert.match(r.headers['content-type'], /text\/plain; charset=utf-8/); assert.match(r.headers['content-disposition'], /^inline/); assert.equal(r.body, '# Hi');
  for (const id of ['a2', 'a3']) { r = await f(id); assert.match(r.headers['content-security-policy'], /sandbox/); assert.match(r.headers['content-security-policy'], /default-src 'none'/); assert.doesNotMatch(r.headers['content-security-policy'], /script-src|allow-scripts/); }
  r = await f('a4'); assert.equal(r.headers['content-type'], 'application/pdf'); assert.match(r.headers['content-disposition'], /^inline/);
  for (const id of ['a5', 'a6']) { r = await f(id); assert.match(r.headers['content-disposition'], /^attachment/); assert.equal(r.headers['content-type'], 'application/octet-stream'); }
  r = await get('/api/agents/x/files/a1?download=1'); assert.equal(r.headers['content-disposition'], "attachment; filename*=UTF-8''n%C3%B6te.md");
});
test('every answer has the safety headers', async () => { for (const r of [await get('/'), await ask('/'), await get('/nope'), await get('/api/folders'), await get('/api/agents/x/files/a2')]) { assert.equal(r.headers['x-content-type-options'], 'nosniff'); assert.ok(r.headers['content-security-policy']); assert.equal(r.headers['referrer-policy'], 'no-referrer'); assert.equal(r.headers['cross-origin-resource-policy'], 'same-origin'); assert.equal(r.headers['x-powered-by'], undefined); } const c = (await get('/')).headers['content-security-policy']; assert.match(c, /script-src 'self';/); assert.doesNotMatch(c, /unsafe/); });
test('other methods and huge messages are refused', async () => { assert.equal((await ask('/', { method: 'DELETE', headers: { cookie: COOKIE } })).status, 405); assert.equal((await post('/api/agents/x/send', { text: 'x'.repeat(300000) })).status, 413); });
test('a missing helper is explained, and the page still loads', async () => { const empty = path.join(dir, 'empty'); fs.mkdirSync(empty); fs.writeFileSync(path.join(empty, 'key'), KEY); const s = await start({ run: empty, web, port: 0, host: '127.0.0.1' }); try { const on = s.address().port, h = { cookie: COOKIE }; assert.equal((await ask('/', { on, headers: h })).status, 200); const r = await ask('/api/folders', { on, headers: h }); assert.equal(r.status, 503); assert.match(JSON.parse(r.body).error, /helper isn’t running/); fs.rmSync(path.join(empty, 'key')); assert.equal((await ask('/', { on, headers: { cookie: 'koi=' } })).status, 401); } finally { s.closeAllConnections(); s.close(); } });

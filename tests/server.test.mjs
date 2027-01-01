import { test, before, after } from 'node:test'; import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import http from 'node:http'; import net from 'node:net'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
import { start } from './page_server.mjs';

const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'koi-')), run = path.join(dir, 'run'), web = path.join(dir, 'web'), KEY = 'k'.repeat(43), COOKIE = `koi_1=${KEY}`;
let helper, server, port, seen = [], pushed;
const files = { a1: ['doc', 'nöte.md', '# Hi'], a2: ['page', 'x.html', '<script>1</script>'], a3: ['image', 'x.svg', '<svg/>'], a4: ['doc', 'x.pdf', '%PDF'], a5: ['file', 'x.zip', 'PK'], a6: ['doc', 'x.docx', 'PK'] }, shots = { 'b4f2e2d3-e20f-0': ['image/png', '\x89PNG'], '2a4ece4d3084': ['image/webp', 'RIFF'], bad: ['image/svg+xml', '<svg onload=alert(1)>'], worse: ['text/html', '<script>1</script>'], huge: ['image/png', 'x'.repeat(10 * 1024 * 1024 + 1)] };

before(async () => {
  fs.mkdirSync(run); fs.mkdirSync(path.join(web, 'fonts'), { recursive: true }); fs.writeFileSync(path.join(run, 'key'), KEY + '\n'); fs.writeFileSync(path.join(web, 'index.html'), '<h1>Koi</h1>'); fs.writeFileSync(path.join(web, 'main.js'), '1'); fs.writeFileSync(path.join(dir, 'secret.txt'), 'no');
  helper = http.createServer(async (q, r) => {
    let body = ''; for await (const c of q) body += c; seen.push({ method: q.method, url: q.url, body, headers: q.headers });
    if (q.url === '/events') { r.writeHead(200, { 'Content-Type': 'text/event-stream' }); r.write('event: all\ndata: []\n\n'); pushed = r; return; }
    const s = q.url.includes('/pictures/') && shots[q.url.split('/').pop()]; if (s) { r.writeHead(200, { 'Content-Type': s[0], 'Content-Length': Buffer.byteLength(s[1]) }); return r.end(s[1]); }
    const f = files[q.url.split('/').pop()];
    if (f) { r.writeHead(200, { 'X-Koi-Kind': f[0], 'Content-Length': Buffer.byteLength(f[2]), 'Content-Disposition': `attachment; filename*=UTF-8''${encodeURIComponent(f[1])}` }); return r.end(f[2]); }
    r.writeHead(q.url.endsWith('/remove') ? 409 : 202, { 'Content-Type': 'application/json' }); r.end(q.url.endsWith('/remove') ? '{"error":"Stop it first."}' : '{"ok":1}');
  }); await new Promise(d => helper.listen(path.join(run, 'koi.sock'), d));
  server = await start({ run, web }); port = server.port;
});
after(() => { server?.close(); helper?.closeAllConnections(); helper?.close(); fs.rmSync(dir, { recursive: true }); });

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
test('only localhost is served', async () => { for (const host of ['evil.com', `evil.com:${port}`, 'localhost.evil.com']) assert.equal((await get('/', { host })).status, 403, host); for (const host of ['localhost:9999', 'localhost']) assert.equal((await get('/', { host })).status, 200, host); });
test('the page always moves to localhost, and leaves no key behind', async () => { // previews run at 127.0.0.1, and a browser sends a cookie to every port of one name
  for (const host of [`127.0.0.1:${port}`, `[::1]:${port}`]) for (const u of ['/', `/?key=${KEY}`, '/main.js']) { const r = await get(u, { host }); assert.equal(r.status, 303, host + u); assert.equal(r.headers.location, `http://localhost:${port}${u}`); assert.deepEqual(r.headers['set-cookie'], ['koi_1=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0']); }
  const bare = await ask('/', { headers: { host: '127.0.0.1' } }); assert.equal(bare.headers.location, 'http://localhost/'); assert.equal(bare.headers['set-cookie'], undefined);
});
test('a request without a version is dropped without a word', async () => { const said = await new Promise(d => { let t = ''; const c = net.connect(port, '127.0.0.1').on('data', x => { t += x; }).on('close', () => d(t)); c.write('GET /\r\n\r\n'); }); assert.equal(said, ''); assert.equal(server.wrong, ''); });
test('an empty host is refused', async () => { const said = await new Promise(d => { let t = ''; net.connect(port, '127.0.0.1').on('data', c => t += c).on('close', () => d(t)).write(`GET / HTTP/1.1\r\nHost:\r\nCookie: ${COOKIE}\r\nConnection: close\r\n\r\n`); }); assert.match(said, /^HTTP\/1\.1 403/); });
test('other sites cannot send actions', async () => { seen = []; for (const origin of ['http://evil.com', 'http://localhost:3000', 'null', '']) assert.equal((await post('/api/agents/x/stop', {}, { origin })).status, 403, origin); assert.equal(seen.length, 0); });
test('actions pass through with their answer', async () => { seen = []; const r = await post('/api/agents/koi-1/send', { text: 'hé' }); assert.equal(r.status, 202); assert.equal(r.body, '{"ok":1}'); assert.deepEqual([seen[0].url, seen[0].body, seen[0].headers.cookie], ['/agents/koi-1/send', '{"text":"hé"}', undefined]); const no = await post('/api/agents/koi-1/remove', {}); assert.equal(no.status, 409); assert.equal(JSON.parse(no.body).error, 'Stop it first.'); });
test('only the requests for rules pass through', async () => { seen = []; for (const u of ['read', 'save', 'undo', 'projects', 'write', 'write/look', 'write/stop', 'old', 'old/text']) assert.equal((await post(`/api/rules/${u}`, {})).status, 202, u); assert.equal(seen.length, 9); for (const u of ['', 'x', 'read/x', '../hook', 'old/text/x', 'write/x', 'write/look/x']) assert.equal((await post(`/api/rules/${u}`, {})).status, 404, u); assert.equal(seen.length, 9); });
test('the permission hook is not reachable from the page', async () => { seen = []; for (const u of ['/api/hook', '/api//hook', '/api/agents/../hook', '/api/%68ook', '/api/agents/%2e%2e/hook', '/api/told', '/api/alerts/../told']) assert.equal((await post(u, {})).status, 404, u); assert.equal(seen.length, 0); });
test('the model choice passes through', async () => { seen = []; assert.equal((await post('/api/model', { project: null, model: 'opus' })).status, 202); assert.equal(seen[0].url, '/model'); assert.equal((await post('/api/model/x', {})).status, 404); });
test('the usage numbers can only be read', async () => { seen = []; assert.equal((await post('/api/usage', { session: 'x' })).status, 404); assert.equal(seen.length, 0); await get('/api/usage'); assert.equal(seen.length, 1); });
test('alerts pass through', async () => { seen = []; for (const u of ['/api/alerts', '/api/alerts/test', '/api/alerts/ab12/claim']) assert.notEqual((await post(u, {})).status, 404, u); assert.equal(seen.length, 3); });
test('live updates stream straight away', async () => { const got = await new Promise(done => { const q = http.get({ port, path: '/api/events', headers: { host: `localhost:${port}`, cookie: COOKIE } }, r => { let d = ''; r.setEncoding('utf8'); r.on('data', c => { d += c; if (d.includes('all')) pushed.write('event: gone\ndata: "x"\n\n'); if (d.includes('gone')) { q.destroy(); done([r.headers['content-type'], d]); } }); }); }); assert.match(got[0], /event-stream/); assert.match(got[1], /event: gone/); await new Promise(d => setTimeout(d, 100)); assert.ok(pushed.destroyed, 'the helper hears that the page left'); });
test('files outside the page folder are not served', async () => { for (const u of ['/../secret.txt', '/%2e%2e/secret.txt', '/..%2fsecret.txt', '/fonts', '/nope', '/%00', '/%']) assert.equal((await get(u)).status, 404, u); });
test('viewable files open safely, others only download', async () => {
  const f = id => get(`/api/agents/x/files/${id}`); let r = await f('a1'); assert.match(r.headers['content-type'], /text\/plain; charset=utf-8/); assert.match(r.headers['content-disposition'], /^inline/); assert.equal(r.body, '# Hi');
  for (const id of ['a2', 'a3']) { const html = id === 'a2'; r = await f(id); const rules = r.headers['content-security-policy']; assert.match(rules, /^sandbox/); assert.match(rules, /default-src 'none'/); assert.doesNotMatch(rules, /allow-same-origin|allow-top|allow-popups|connect-src|\*/); assert.equal(/allow-scripts/.test(rules) && /script-src 'unsafe-inline';/.test(rules), html, id); assert.equal(/script/.test(rules), html, id); }
  r = await f('a4'); assert.equal(r.headers['content-type'], 'application/pdf'); assert.match(r.headers['content-disposition'], /^inline/);
  for (const id of ['a5', 'a6']) { r = await f(id); assert.match(r.headers['content-disposition'], /^attachment/); assert.equal(r.headers['content-type'], 'application/octet-stream'); }
  r = await get('/api/agents/x/files/a1?download=1'); assert.equal(r.headers['content-disposition'], "attachment; filename*=UTF-8''n%C3%B6te.md");
});
test('every answer has the safety headers', async () => { for (const r of [await get('/'), await ask('/'), await get('/nope'), await get('/api/folders'), await get('/api/agents/x/files/a2')]) { assert.equal(r.headers['x-content-type-options'], 'nosniff'); assert.ok(r.headers['content-security-policy']); assert.equal(r.headers['referrer-policy'], 'no-referrer'); assert.equal(r.headers['cross-origin-resource-policy'], 'same-origin'); assert.equal(r.headers['x-powered-by'], undefined); } const c = (await get('/')).headers['content-security-policy']; assert.match(c, /script-src 'self';/); assert.doesNotMatch(c, /unsafe/); });
test('other methods and huge messages are refused', async () => { assert.equal((await ask('/', { method: 'DELETE', headers: { cookie: COOKIE } })).status, 405); assert.equal((await post('/api/agents/x/send', { text: 'x'.repeat(300000) })).status, 413); });
test('a missing helper is explained, and the page still loads', async () => { const empty = path.join(dir, 'empty'); fs.mkdirSync(empty); fs.writeFileSync(path.join(empty, 'key'), KEY); const s = await start({ run: empty, web }); try { const on = s.port, h = { cookie: COOKIE }; assert.equal((await ask('/', { on, headers: h })).status, 200); const r = await ask('/api/folders', { on, headers: h }); assert.equal(r.status, 503); assert.match(JSON.parse(r.body).error, /helper isn’t running/); fs.rmSync(path.join(empty, 'key')); assert.equal((await ask('/', { on, headers: { cookie: 'koi=' } })).status, 401); } finally { s.close(); } });
test('a slow visitor does not hold up the others', async () => {
  const slow = net.connect(port, '127.0.0.1'); slow.on('error', () => {}); slow.write('GET / HTTP/1.1\r\nHost: local'); const streams = Array.from({ length: 8 }, () => http.get({ port, path: '/api/events', agent: false, headers: { host: `localhost:${port}`, cookie: COOKIE } }, r => r.resume()).on('error', () => {}));
  try { await new Promise(d => setTimeout(d, 100)); const t = Date.now(); assert.equal((await get('/')).status, 200); assert.ok(Date.now() - t < 1000); } finally { slow.destroy(); streams.forEach(q => q.destroy()); }
});
test('one connection can be used again after a refused message', async () => {
  const agent = new http.Agent({ keepAlive: true, maxSockets: 1 }), go = (path, method, headers, body) => new Promise((done, fail) => { const q = http.request({ port, path, method, agent, headers: { host: `localhost:${port}`, cookie: COOKIE, ...headers } }, r => { r.resume(); r.on('end', () => done(r.statusCode)); }); q.on('error', fail); q.end(body); });
  try { assert.equal(await go('/api/agents/x/stop', 'POST', { origin: 'http://evil.com', 'content-length': 34 }, 'GET /api/folders HTTP/1.1\r\nHost: x'.slice(0, 34)), 403); assert.equal(await go('/', 'GET', {}), 200); } finally { agent.destroy(); }
});
test('messages without a clear length are refused', async () => { seen = []; for (const h of ['Transfer-Encoding: chunked', 'Content-Length: -5', 'Content-Length: x', 'Content-Length: 2\r\nContent-Length: 9']) { const said = await new Promise(d => { let t = ''; net.connect(port, '127.0.0.1').on('data', c => t += c).on('error', () => {}).on('close', () => d(t)).write(`POST /api/agents/x/stop HTTP/1.1\r\nHost: localhost:${port}\r\nOrigin: http://localhost:${port}\r\nCookie: ${COOKIE}\r\n${h}\r\n\r\n`); }); assert.match(said, /^HTTP\/1\.1 400/, h); } assert.equal(seen.length, 0); });
test('pictures of a message: only real kinds, never run, with the key', async () => {
  for (const [id, kind, name] of [['b4f2e2d3-e20f-0', 'image/png', 'picture.png'], ['2a4ece4d3084', 'image/webp', 'picture.webp']]) { const r = await get(`/api/agents/koi-1/pictures/${id}`); assert.deepEqual([r.status, r.headers['content-type'], r.headers['x-content-type-options'], r.headers['cache-control'], r.headers['content-disposition']], [200, kind, 'nosniff', 'no-store', `inline; filename=${name}`]); assert.match(r.headers['content-security-policy'], /sandbox/); }
  assert.match((await get('/api/agents/koi-1/pictures/2a4ece4d3084?download=1')).headers['content-disposition'], /^attachment/);
  for (const id of ['bad', 'worse', 'huge']) { const r = await get(`/api/agents/koi-1/pictures/${id}`); assert.equal(r.status, 410, id); assert.match(r.headers['content-type'], /json/); }
  seen = []; for (const u of ['/api/agents/koi-1/pictures/../../key', '/api/agents/koi-1/pictures/x.png', '/api/agents/koi-1/pictures/%2e%2e%2fkey']) assert.equal((await get(u)).status, 404, u); assert.equal((await ask('/api/agents/koi-1/pictures/2a4ece4d3084')).status, 401); assert.equal(seen.length, 0);
});
test('a test that ends suddenly takes its page server along', async () => {
  const run = fs.mkdtempSync(path.join(os.tmpdir(), 'koi-page-')); try {
    fs.writeFileSync(path.join(run, 'key'), 'k'.repeat(43)); fs.writeFileSync(path.join(run, 'index.html'), 'x'); const code = `import { start } from ${JSON.stringify(new URL('./page_server.mjs', import.meta.url).href)}; const p = await start({ run: ${JSON.stringify(run)}, web: ${JSON.stringify(run)} }); console.log(p.port); setTimeout(() => process.kill(process.pid, 'SIGKILL'), 50);`;
    const port = +spawnSync(process.execPath, ['--input-type=module', '-e', code], { encoding: 'utf8', timeout: 15000 }).stdout; assert.ok(port > 0, 'it started');
    let up = true; for (let i = 0; i < 60 && up; i++) { up = await fetch(`http://127.0.0.1:${port}/`, { redirect: 'manual' }).then(() => true, () => false); if (up) await new Promise(r => setTimeout(r, 50)); } assert.equal(up, false, 'it still runs');
  } finally { fs.rmSync(run, { recursive: true, force: true }); }
});

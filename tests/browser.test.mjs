// A test that is cut off must not leave its browser behind: they filled a laptop's memory once.
import { test } from 'node:test'; import assert from 'node:assert/strict'; import { spawn, execFileSync } from 'node:child_process'; import fs from 'node:fs'; import readline from 'node:readline';
import { sleep } from './browser.mjs';
test('the browser ends with its test', { timeout: 50000 }, async () => {
  const p = spawn(process.execPath, ['--input-type=module', '-e', `import { open } from ${JSON.stringify(new URL('./browser.mjs', import.meta.url).href)}; const t = await open([]); console.log(t.dir); setInterval(() => {}, 1e6);`], { stdio: ['ignore', 'pipe', 'inherit'] });
  const dir = (await readline.createInterface({ input: p.stdout })[Symbol.asyncIterator]().next()).value, left = () => execFileSync('ps', ['-eo', 'pid,args']).toString().split('\n').filter(l => l.includes(dir)).length;
  assert.match(dir, /koi-page-/); assert.ok(left() > 2); p.kill('SIGKILL'); for (let i = 0; i < (process.env.CI ? 600 : 100) && (left() || fs.existsSync(dir)); i++) await sleep(100); assert.equal(left(), 0, 'programs left'); assert.ok(!fs.existsSync(dir), 'its folder is gone too');
});

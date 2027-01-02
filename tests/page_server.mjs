// Starts the real page server as its own program, the way the helper's computer and Docker do.
import { spawn } from 'node:child_process'; import { fileURLToPath } from 'node:url';
const program = fileURLToPath(new URL('../helper/page.py', import.meta.url));
/* A small shell stands between: when this test ends in any way, its line to us closes, and it ends the server. */
const GUARD = '"$@" 3<&- & p=$!; (cat <&3 >/dev/null; kill -9 $p) >/dev/null 2>&1 & wait $p';
export async function start({ run, web }) {
  const p = spawn('sh', ['-c', GUARD, 'sh', 'python3', program], { env: { ...process.env, KOI_RUN: run, KOI_WEB: web, KOI_HOST: '127.0.0.1', KOI_PORT: '0' }, stdio: ['ignore', 'pipe', 'pipe', 'pipe'] }); p.stdio[3].on('error', () => {}); let said = '', wrong = ''; p.stderr.on('data', d => { wrong += d; });
  const port = await new Promise((done, fail) => { p.stdout.on('data', d => { said += d; const m = /port (\d+)/.exec(said); if (m) done(+m[1]); }); p.once('exit', () => fail(new Error(`the page server stopped: ${wrong}`))); p.once('error', fail); });
  return { port, close: () => { p.stdio[3].destroy(); }, get wrong() { return wrong; } };
}

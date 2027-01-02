// Runs on Windows, started from Linux inside WSL by browser.mjs: opens Chrome there and passes its messages on, one in each line. When the line to Linux closes, Chrome ends and its folder goes.
import { spawn, spawnSync } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import readline from 'node:readline';
const sleep = ms => new Promise(r => setTimeout(r, ms)), dir = fs.mkdtempSync(path.join(os.tmpdir(), 'koi-chrome-'));
const b = spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', [...process.argv.slice(2), '--remote-debugging-port=0', `--user-data-dir=${dir}`, 'about:blank'], { stdio: 'ignore' });
let over = false; async function end() { if (over) return; over = true; spawnSync('taskkill', ['/T', '/F', '/PID', String(b.pid)], { stdio: 'ignore' }); for (let i = 0; i < 50; i++) try { fs.rmSync(dir, { recursive: true, force: true }); break; } catch { await sleep(100); } process.exit(0); }
b.on('exit', end); const early = []; let ws; const lines = readline.createInterface({ input: process.stdin }); lines.on('line', l => ws ? ws.send(l) : early.push(l)); lines.on('close', end);
const file = path.join(dir, 'DevToolsActivePort'), read = () => { try { return fs.readFileSync(file, 'utf8'); } catch { return ''; } }; while (!read().includes('\n')) await sleep(50);
const tab = await (await fetch(`http://127.0.0.1:${read().split('\n')[0]}/json/new?about:blank`, { method: 'PUT' })).json(), line = new WebSocket(tab.webSocketDebuggerUrl); await new Promise(r => { line.onopen = r; });
line.onmessage = e => process.stdout.write(e.data + '\n'); line.onclose = end; ws = line; for (const l of early) ws.send(l);

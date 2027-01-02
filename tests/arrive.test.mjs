// One sent message is one bubble, also after a reload, in two tabs, and when it never arrives.
import { describe } from 'node:test'; import assert from 'node:assert/strict'; import fs from 'node:fs';
import { open, sleep } from './browser.mjs'; import { part, q } from './one.mjs';

describe('it arrives once', { concurrency: process.env.CI ? 1 : 2 }, () => {
part('a reload right after sending', async t => {
  fs.writeFileSync(`${t.k.home}/late`, ''); await t.paste('red'); await t.type('Look at this'); await t.ev(`${q('.say .send')}.click()`); await sleep(120); await t.enter(); await t.shows('once', ['Look at this', 1]); await sleep(800); await t.shows('still once', ['Look at this', 1]); assert.equal(t.got(), 1);
});
part('two tabs', async t => {
  const other = await open([]); try { other.enter = () => other.c('Page.navigate', { url: `http://localhost:${t.k.port}/?key=${t.k.key}` }); await other.enter(); await other.is('second tab', `!!window.app && location.port==='${t.k.port}' && app.agents.length===1`, 15000); await other.ev('app.select(app.agents[0])');
    await t.paste('red'); await t.send('From one tab'); await t.shows('here', ['From one tab', 1]); await other.is('and there', `${t.mine}===${JSON.stringify(JSON.stringify([['From one tab', 1]]))} && !${q('.log .note')}`, 9000);
    fs.writeFileSync(`${t.k.home}/no-rows`, ''); await t.send('On its way'); await other.is('the other tab shows it too', `/On its way.*Sent/.test(${q('.log')}.textContent)`, 9000); fs.unlinkSync(`${t.k.home}/no-rows`); assert.equal(await other.ev(`document.querySelectorAll('.log > .you').length`), 2);
  } finally { await other.close(); }
});
part('it never arrives, and Retry', async t => {
  const box = `${q('.log')}.textContent`; fs.writeFileSync(`${t.k.home}/no-rows`, ''); await t.paste('red'); await t.send('Hello'); await t.is('sent', `/Hello.*Sent/.test(${box})`); await sleep(1500); assert.ok(await t.ev(`!/Failed/.test(${box})`), 'not failed at once');
  await t.is('failed, with the reason', `/Hello.*Failed\\. Koi typed it, but it never came/.test(${box}) && !!${q('.log .retry')} && document.querySelectorAll('.log > .you').length===1`, 28000); await sleep(200); await t.shot('double-failed'); await t.look('Dark mode'); await sleep(600); await t.shot('double-night'); await t.look('Clay'); await t.enter(); await t.is('also after a reload', `/Hello.*Failed/.test(${box}) && ${q('.log .shots img')}.naturalWidth===60`);
  fs.unlinkSync(`${t.k.home}/no-rows`); await t.ev(`{const b=${q('.log .retry')};b.click();b.click()}`); await t.shows('once', ['Hello', 1]); assert.equal(t.got(), 1);
});
part('a picture large, and one that is gone', async t => {
  await t.paste('red', 'blue'); await t.send('Two'); await t.shows('two', ['Two', 2]); await t.ev(`document.querySelectorAll('.log .shot')[1].focus()`); await t.key('Enter', 13, { text: '\r' }); await t.is('large', `${q('#viewer')}.open && ${q('#viewer img')}?.naturalWidth===60 && /Picture 2 of 2/.test(${q('#viewer')}.textContent) && ${q('#viewer img')}.alt==='Picture 2 of 2'`); await sleep(200); await t.shot('double-large');
  await t.key('Escape', 27); await t.is('Escape closes it, and the focus comes back', `!${q('#viewer')}.open && !!app.sel && document.activeElement===document.querySelectorAll('.log .shot')[1]`); await t.click('.log .shot'); await t.is('again', `${q('#viewer')}.open`); await t.press(8, 8); await t.is('a click beside it closes it', `!${q('#viewer')}.open && !!app.sel`);
  const f = fs.readdirSync(`${t.k.home}/projects/slug`)[0], log = `${t.k.home}/projects/slug/${f}`; fs.writeFileSync(log, fs.readFileSync(log, 'utf8').replace(/"data": "[^"]+"/, m => `"data": "${'!'.repeat(m.length - 10)}"`)); await t.enter(); await t.is('one is gone', `document.querySelectorAll('.log .shot.off').length===1 && /Image not available/.test(${q('.log .shot.off')}.textContent) && document.querySelectorAll('.log .shot img').length===1`); await sleep(200); await t.shot('double-gone');
  for (const [w, h] of [[390, 844], [320, 640]]) { await t.size(w, h); await sleep(250); assert.equal(await t.ev(`[...document.querySelectorAll('.log *')].filter(e=>e.checkVisibility()&&e.getBoundingClientRect().right>innerWidth-8).length`), 0, `${w}`); await t.shot(`double-${w}`); await t.click('button.shot'); await t.is('large on a phone', `(()=>{const r=${q('#viewer')}.getBoundingClientRect();return ${q('#viewer')}.open&&r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight&&${q('#viewer img')}?.naturalWidth===60})()`); await t.shot(`double-large-${w}`); await t.key('Escape', 27); }
});
});

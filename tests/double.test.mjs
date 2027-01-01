// One sent message is one bubble, whatever is in it.
import { describe } from 'node:test'; import assert from 'node:assert/strict';
import { open, sleep } from './browser.mjs'; import { part, q } from './one.mjs';

describe('one message, one bubble', { concurrency: process.env.CI ? 1 : 2 }, () => {
part('pictures', async t => {
  await t.paste('red'); await t.send('What is it?'); await t.shows('one picture', ['What is it?', 1]); assert.equal(await t.ev(`${q('.log > :last-child')}.className.includes('bot')`), true, 'in its place, above the answer');
  await t.paste('red', 'blue'); await t.send('And these?'); await t.shows('several', ['What is it?', 1], ['And these?', 2]);
  await t.paste('green'); await t.send(''); await t.shows('without text', ['What is it?', 1], ['And these?', 2], ['', 1]); assert.equal(t.got(), 3);
  await t.paste('green'); await t.send('One\ntwo\n\nthree\nfour'); await t.shows('with several lines', ['What is it?', 1], ['And these?', 2], ['', 1], ['One\ntwo\n\nthree\nfour', 1]);
  await t.enter(); await t.shows('after a reload', ['What is it?', 1], ['And these?', 2], ['', 1], ['One\ntwo\n\nthree\nfour', 1]); assert.equal(t.got(), 4);
});
part('text stays as you wrote it', async t => {
  const long = Array.from({ length: 60 }, (_, i) => `Line ${i} of a long text`).join('\n'), all = ['Hello', '[Image #1] I typed this', 'Look at @notes.md', 'one\n\n  two\nthree\nfour', long, '<b>bold</b> is a tag', '/mango please', '/context', '/nosuch thing']; const want = [];
  for (const v of all) { await t.send(v); want.push([v, 0]); await t.shows(v.slice(0, 30), ...want); }
  await t.paste('red'); await t.send('[Image #1] is typed, the picture is real'); want.push(['[Image #1] is typed, the picture is real', 1]); await t.shows('typed and real', ...want);
});
part('the same text twice', async t => { await t.send('Again'); await t.shows('one', ['Again', 0]); await t.send('Again'); await t.shows('two', ['Again', 0], ['Again', 0]); assert.equal(t.got(), 2); await sleep(700); await t.shows('and stays two', ['Again', 0], ['Again', 0]); });
part('while it works', async t => {
  await t.send('doze'); await t.is('works', `app.agents[0].state==='work'`); await t.paste('red'); await t.send('Then this'); await t.is('waits in the queue, not in the chat', `app.agents[0].queue.length===1 && /Then this/.test(${q('.queue')}.textContent) && !/Then this/.test(${q('.log')}.textContent)`); await t.is('its turn', `${q('.queue')}.hidden`, 16000); await t.shows('then once in the chat', ['doze', 0], ['Then this', 1]); await t.is('and not in the queue', `${q('.queue')}.hidden`); assert.equal(t.got(), 2);
});
});

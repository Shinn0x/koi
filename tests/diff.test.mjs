import { test } from 'node:test'; import assert from 'node:assert/strict'; import { diff } from '../web/src/diff.js';
const said = (a, b) => diff(a, b).map(l => l.k + l.t);
test('only what changed is marked', () => assert.deepEqual(said('a\nb\nc', 'a\nB\nc\nd'), [' a', '-b', '+B', ' c', '+d']));
test('a new and an emptied text', () => { assert.deepEqual(said('', 'x\ny'), ['+x', '+y']); assert.deepEqual(said('x', ''), ['-x']); assert.deepEqual(said('', ''), []); });
test('nothing is ever left out', () => { let n = 7; const r = () => (n = n * 48271 % 2147483647) % 5; for (let i = 0; i < 300; i++) { const a = Array.from({ length: r() + r() }, r).join('\n'), b = Array.from({ length: r() + r() }, r).join('\n'), d = diff(a, b); assert.equal(d.filter(l => l.k !== '+').map(l => l.t).join('\n'), a); assert.equal(d.filter(l => l.k !== '-').map(l => l.t).join('\n'), b); } });
test('a space at the end, and the last line end, count', () => { assert.deepEqual(said('a ', 'a'), ['-a ', '+a']); assert.deepEqual(said('a\n', 'a'), [' a', '-']); });
test('huge texts stay quick', () => { const a = Array.from({ length: 9000 }, (_, i) => 'a' + i).join('\n'), b = Array.from({ length: 9000 }, (_, i) => 'b' + i).join('\n'), t = Date.now(); assert.equal(diff(a, b).length, 18000); assert.ok(Date.now() - t < 1000); });

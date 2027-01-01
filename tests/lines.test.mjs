// What the review does with the rows of a file before anything is drawn: folding, pairing, and the changed part of a line.
import { test } from 'node:test'; import assert from 'node:assert/strict';
import { fold, pairs, part, language, HIDDEN } from '../web/src/lines.js';
const same = (n, at = 1) => Array.from({ length: n }, (_, i) => [' ', at + i, at + i, `line ${at + i}`]);

test('unchanged code folds, three lines around a change stay', () => {
  const rows = [...same(10), ['+', null, 11, 'new'], ...Array.from({ length: 10 }, (_, i) => [' ', 11 + i, 12 + i, 'x'])], got = fold(rows);
  assert.deepEqual(got.map(x => x.fold ? `${x.from}-${x.to}` : x.at), ['0-7', 7, 8, 9, 10, 11, 12, 13, '14-21']);
});
test('a fold never hides fewer than four lines, a comment, or something opened', () => {
  const rows = [...same(6), ['+', null, 7, 'new']]; assert.equal(fold(rows).some(x => x.fold), false);
  const long = [...same(40), ['+', null, 41, 'new']]; assert.ok(!fold(long, { keep: i => i === 20 }).some(x => x.fold && x.from <= 20 && x.to > 20)); assert.equal(fold(long, { open: new Set([0]) }).some(x => x.fold), false);
});
test('nothing changed: one fold for the whole file', () => assert.deepEqual(fold(same(30)), [{ fold: true, from: 0, to: 30 }]));
test('side by side puts removed and added lines next to each other', () => {
  const rows = [[' ', 1, 1, 'a'], ['-', 2, null, 'b'], ['-', 3, null, 'c'], ['+', null, 2, 'B'], [' ', 4, 3, 'd']], got = pairs(fold(rows).filter(x => !x.fold), rows);
  assert.deepEqual(got.map(x => [x.old, x.new]), [[0, 0], [1, 3], [2, null], [4, 4]]);
});
test('only the changed part of a line is marked, and nothing when most of it is new', () => {
  assert.deepEqual(part('const a = 1;', 'const a = 25;'), [10, 11, 12]); assert.equal(part('hello world', 'something else'), null); assert.equal(part('same', 'same'), null);
});
test('an emoji is never cut in half', () => { const [s, a, b] = part('say 😀 now please', 'say 😁 now please'); assert.equal('say 😀 now please'.slice(s, a), '😀'); assert.equal('say 😁 now please'.slice(s, b), '😁'); });
test('the language comes from the name, unknown names stay plain', () => {
  assert.deepEqual(['a/cart.js', 'x.tsx', 'index.html', 'main.py', 'Dockerfile', 'Makefile', 'notes', 'a.unknown'].map(language), ['javascript', 'typescript', 'xml', 'python', 'dockerfile', 'makefile', null, null]);
});
test('signs that nobody can see are found', () => { assert.equal('a\u202eb\u200b'.match(HIDDEN).length, 2); assert.equal('héllo 😀 ok'.match(HIDDEN), null); });

// The words for time, and which project an agent belongs to. No browser needed.
import { test } from 'node:test'; import assert from 'node:assert/strict';
import { long, lastStep, resets, count } from '../web/src/words.js'; import { places } from '../web/src/places.js';
const S = 1000, MIN = 60*S, H = 60*MIN, now = new Date(2027, 0, 1, 22, 50).getTime();
test('how long something takes', () => assert.deepEqual([0, 59*S, 61*S, 59*MIN, 61*MIN, 49*H].map(long), ['0 s', '59 s', '1 min', '59 min', '1 h', '2 d']));
test('the last step says when nothing happens', () => assert.deepEqual([2*S, 12*S, 9*MIN, 10*MIN, 2*H].map(n => lastStep({ step:now - n }, now)).concat(lastStep({ step:null }, now)), ['last step just now', 'last step 12 s ago', 'last step 9 min ago', 'no step for 10 min', 'no step for 2 h', '']));
test('a time has its day, and AM or PM', () => assert.deepEqual([40*MIN, 151*MIN, 11*H, 70*H].map(n => resets(now + n, now)), ['tonight at 11:30 PM', 'tonight at 1:21 AM', 'tomorrow at 9:50 AM', 'Mon, Jan 4 at 8:50 PM']));
test('this morning is today', () => assert.equal(resets(new Date(2027, 0, 1, 15, 0).getTime(), new Date(2027, 0, 1, 9, 0).getTime()), 'today at 3:00 PM'));
test('one thing and many things', () => assert.deepEqual([count(1, 'result'), count(10, 'result')], ['1 result', '10 results']));
test('agents are grouped by project', () => {
  const a = (sid, folder, more) => ({ sid, folder, managed:true, ...more }), l = places([{ id:'p-1', name:'Plant shop', folder:'/w/plants', tasks:[{ col:'done' }, { col:'todo' }] }, { id:'p-2', name:'Old', folder:'/w/old', archived:{}, tasks:[] }], [a('1', '/w/plants'), a('2', '/w/login-pages'), a('3', '/w/koi', { managed:false }), a('4', '/w/login-pages', { managed:false }), a('5', 'C:\\w\\trip'), a('6', '/state/desk', { draft:'d-1' })]);
  assert.deepEqual(l.map(p => [p.key, p.name, p.says, p.agents.map(x => x.sid).join()]), [['p-1', 'Plant shop', '1 of 2 tasks done', '1'], ['/w/login-pages', 'login-pages', 'No tasks', '2,4'], ['C:\\w\\trip', 'trip', 'No tasks', '5'], ['/w/koi', 'koi', 'Watch only', '3'], ['plans', 'New plan', 'Not a project yet', '6']]);
});

"""Going back in a long chat: the page gets older messages from the conversation's file, when it asks."""
import os, sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'helper'))
import earlier, koi
from fixtures import Home, bot, made, tool, you

class Back(unittest.TestCase):
    def setUp(self): self.h = Home(); self.addCleanup(self.h.close); self.k = koi.Koi(self.h.home, Path(self.h.tmp.name) / 'state')
    def turn(self, n, steps=30, **more): return [you(f'Question {n}'), *(tool('Read', file_path=f'/x/{n}-{i}.py', **more) for i in range(steps)), bot(f'Answer {n}')]
    def chat(self, turns, **more): self.h.session(); self.h.write(*(r for n in range(turns) for r in self.turn(n, **more)))
    def agent(self): return self.k.agents()[0]
    def asked(self, lines): return [l['t'] for l in lines if l['k'] == 'you']
    def back(self, at, **more): return self.k.earlier(self.agent()['id'], at, **more)

    def test_a_short_chat_has_nothing_earlier(self): self.chat(1); self.assertIsNone(self.agent()['before'])
    def test_to_the_very_start(self):
        self.chat(12); a = self.agent(); self.assertEqual(len(a['log']), 60); self.assertEqual(self.asked(a['log']), ['Question 11']); lines, at, times = a['log'], a['before'], 0
        while at is not None:
            got = self.back(at); have = {l['n'] for l in lines}; new = [l for l in got['lines'] if l['n'] not in have]; self.assertTrue(got['before'] is None or len(self.asked(new)) >= 4, 'at least four of your messages each time'); self.assertTrue(got['before'] is None or new[0]['k'] == 'you', 'it begins with a message of yours'); lines, at, times = new + lines, got['before'], times + 1; self.assertLess(times, 9)
        self.assertEqual(self.asked(lines), [f'Question {n}' for n in range(12)]); self.assertEqual(len(lines), 12 * 32, 'nothing is missing and nothing is there twice'); self.assertEqual(len({l['n'] for l in lines}), len(lines))
    def test_further_back_than_koi_reads_at_first(self):
        with mock.patch.object(koi, 'TAIL', 20000), mock.patch.object(earlier, 'BLOCK', 3000):
            self.chat(9, note='é' * 300); a = self.agent(); self.assertLess(len(a['log']), 60); got = self.back(a['before']); self.assertGreaterEqual(len(self.asked(got['lines'])), 4); self.assertEqual(self.asked(got['lines'])[0], f"Question {9 - len(set(self.asked(got['lines'])) | set(self.asked(a['log'])))}")
    def test_new_lines_move_the_place(self):
        self.chat(1); self.assertIsNone(self.agent()['before']); self.h.write(*self.turn(1), *self.turn(2)); a = self.agent(); self.assertIsNotNone(a['before']); self.assertEqual(self.asked(self.back(a['before'])['lines'])[0], 'Question 0')
    def test_a_huge_part_without_a_message_still_goes_on(self):
        with mock.patch.object(earlier, 'BLOCK', 2000), mock.patch.object(earlier, 'MOST', 8000):
            self.chat(1, steps=300); at, seen, asked = self.agent()['before'], 0, []
            while at is not None: got = self.back(at); self.assertTrue(got['before'] is None or got['before'] < at); at = got['before']; asked += self.asked(got['lines']); seen += 1; self.assertLess(seen, 60)
            self.assertEqual(asked, ['Question 0'])
    def test_a_wrong_place_is_no_trouble(self):
        self.chat(4); size = os.path.getsize(next(self.h.home.glob('projects/*/s1.jsonl')))
        for at in (-5, 'x', None, True, size + 1): self.assertRaises(koi.Refused, self.back, at)
        self.assertEqual(self.back(0)['before'], None); self.back(37)  # in the middle of a line
    def test_old_pictures_open(self):
        shot = {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': 'iVBORw0KGgo='}}; self.h.session(); self.h.write(you([shot, {'type': 'text', 'text': 'Look'}], uuid='0f61826c-0a93-4bdf'), *self.turn(1, 40), *self.turn(2, 40)); ref = next(l for l in self.back(self.agent()['before'])['lines'] if l.get('pics'))['pics'][0]; self.k.sessions[next(iter(self.k.sessions))].story.shots.clear(); self.back(self.agent()['before']); self.assertEqual(self.k.session(self.agent()['id']).shot(ref)[1], 'png')
    def test_files_it_made_are_there_too(self):
        f = self.h.work / 'menu.html'; f.write_text('x'); self.h.session(); self.h.write(*self.turn(0), made(f), *self.turn(1, 40), *self.turn(2, 40)); a = self.agent(); self.assertEqual([x['name'] for x in a['files']], ['menu.html']); self.assertFalse([l for l in a['log'] if l['k'] == 'file'])
        for _ in range(2): self.assertEqual([(l['t'], l['f']) for l in self.back(a['before'])['lines'] if l['k'] == 'file'], [('menu.html', a['files'][0]['id'])])
        self.assertEqual(len(self.agent()['files']), 1, 'reading again adds nothing')
    def test_a_sub_agent_too(self):
        self.h.session(); self.h.write(you('Go')); self.h.meta('k1'); self.h.write(*(r for n in range(4) for r in self.turn(n)), sub='k1'); a = self.agent(); s = a['subs'][0]; self.assertEqual(len(s['log']), 60); self.assertEqual(self.back(s['before'], sub='k1')['lines'][0]['t'], 'Question 0'); self.assertRaises(koi.Refused, self.back, s['before'], sub='nobody')

if __name__ == '__main__': unittest.main()

import json, random, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import comments, repo, review
from tests.fixtures import bot, result, tool, you
from tests.gitbox import Box


class Case(unittest.TestCase):
    def setUp(self):
        self.b = Box(self); self.at = self.b.make({'a.js': ''.join(f'line {i}\n' for i in range(1, 21)), 'b.js': 'b\n'}); self.mine = self.b.copy(self.at); self.p = self.b.project(self.at, a1=self.mine); self.a = self.p.agent('a1'); self.lines = [f'line {i}' for i in range(1, 21)]; self.lines[9] = 'TEN'; self.save()
    def save(self, *lines): self.b.put(self.mine, {'a.js': '\n'.join(lines or self.lines) + '\n'}); self.state = review.state(self.p, self.a); return self.state
    def ask(self, *all): words, kept = comments.prepare(self.p, self.a, self.state, [{'path': 'a.js', 'side': 'new', 'line': 10, 'said': 'Why?', **c} for c in all]); comments.sent(self.p, self.a, kept); return words, kept
    def refused(self, status, call, *a):
        with self.assertRaises(repo.Refused) as e: call(*a)
        self.assertEqual(e.exception.status, status); return str(e.exception)


class Asking(Case):
    def test_message(self):
        words, kept = comments.prepare(self.p, self.a, self.state, [{'path': 'a.js', 'side': 'new', 'line': 10, 'said': ' What if?\nAnd so? ', 'text': 'a lie'}, {'path': 'a.js', 'side': 'old', 'line': 10, 'said': 'Keep'}, {'path': 'a.js', 'line': None, 'said': 'Split it'}]); a, b, c = (k['tag'] for k in kept); self.assertEqual(self.b.saved, {})
        self.assertEqual(words, f'Please change these 3 things. Don’t commit.\nAnswer each one on a new line that starts with its tag.\n\n[{a}] a.js, line 10: TEN\nWhat if?\nAnd so?\n\n[{b}] a.js, the removed line 10: line 10\nKeep\n\n[{c}] a.js:\nSplit it'); self.assertRegex(a, r'^koi-[0-9a-f]{4}$'); self.assertEqual((kept[0]['before'], kept[0]['after']), (['line 7', 'line 8', 'line 9'], ['line 11', 'line 12', 'line 13']))
        comments.sent(self.p, self.a, kept); json.dumps(self.b.saved); self.assertEqual(review.reviewed(self.p, self.a)['is'], 'asked'); self.assertEqual([k['tag'] for k in comments.kept(self.p, self.a)], [a, b, c]); self.assertTrue(comments.message(kept[:1]).startswith('Please change this one thing. Don’t commit.\nAnswer it on'))
    def test_refusals(self):
        one = {'path': 'a.js', 'side': 'new', 'line': 10, 'said': 'x'}; ask = lambda *all, state=None: comments.prepare(self.p, self.a, state or self.state, list(all))
        for bad in ({**one, 'said': ' '}, {**one, 'said': 'x' * 4001}, {**one, 'line': 0}, {**one, 'line': 99}, {**one, 'line': True}, {**one, 'side': 'x'}, {**one, 'path': 5}, 'x'): self.refused(400, ask, bad)
        self.refused(400, ask); self.refused(400, ask, *[one] * 101); self.refused(404, ask, {**one, 'path': 'b.js'}); old = self.state; self.save('x'); self.refused(409, lambda: ask(one, state=old)); self.assertEqual(self.b.saved, {})
        self.b.put(self.mine, {'.env': 'KEY=hunter\n'}); self.state = review.state(self.p, self.a); self.refused(400, ask, {**one, 'path': '.env', 'line': 1}); words, kept = ask({**one, 'path': '.env', 'line': None}); self.assertNotIn('hunter', words + json.dumps(kept))


class Answers(Case):
    def setUp(self): super().setUp(); self.words, self.c = self.ask({}, {'line': 3, 'said': 'And this?'}); self.x, self.y = (c['tag'] for c in self.c)
    def got(self, *rows): return [c['answer'] for c in comments.answers(self.c, rows)]
    def test_answers_find_their_comment(self):
        x, y = self.x, self.y; ask = you(self.words)
        for said, want in ((f'[{y}] Two\n[{x}] One', ['One', 'Two']), (f'I did it.\n\n- **[{x}]** One\nstill one\n\n- `[{y}]`: Two\n\nAll done, tests pass.', ['One\nstill one', 'Two']), (f'[{x}] a.js, line 10: TEN\n\nOne\n\n[{y}] a.js, line 3\nTwo', ['One', 'Two']), (f'[{x}]\n\nOne:\n```js\na\n\nb\n```\n\nThe end\n\n{y}: Two', ['One:\n```js\na\n\nb\n```', 'Two']), (f'[{x}] No\n\n[{x}] One', ['One', None])):
            with self.subTest(said): self.assertEqual(self.got(ask, bot(said)), want)
        self.assertEqual(self.got(ask, bot(f'[{x}] Early', stop='tool_use'), tool('Bash'), result('ok'), you('Go on'), bot(f'[{y}] Later')), ['Early', 'Later'])
    def test_answer_only_with_tag_of_this_message(self):
        x, y = self.x, self.y; self.assertEqual(self.got(bot(f'[{x}] Before the message'), you(self.words), bot('[koi-0000] Another\n[koi-3fa9c1] agent\n' + f'Look at [{y}] Not at the start\n> [{y}] A quote\n[{y}a] Longer')), [None, None]); self.assertEqual(self.got(bot(f'[{x}] One')), [None, None]); self.assertEqual(self.got(you(f'About [{x}]'), bot(f'[{x}] One')), [None, None])
    def test_tag_in_file_or_tool_is_ignored(self):
        x = self.x; side = {**bot(f'[{x}] sub-agent'), 'isSidechain': True}; error = {**bot(f'[{x}] error'), 'isApiErrorMessage': True}; note = you(f'[{x}] note', origin={'kind': 'task-notification'}); file = {'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 't', 'content': f'[{x}] file'}]}}
        self.assertEqual(self.got(you(self.words), tool('Write', content=f'[{x}] tool'), file, result({'content': f'[{x}] file'}), side, error, note, bot(f'The file says:\n```\n[{x}] fence\n```\n~~~~\n~~~\n[{x}] fence\n~~~~'), None, {'type': 'assistant'}, {'type': 'attachment', 'attachment': None}), [None, None])
    def test_missing_answer(self):
        x = self.x; full = lambda *rows: [(c['arrived'], c['over'], c['answer']) for c in comments.answers(self.c, rows)]; self.assertEqual(full(), [(False, False, None)] * 2); self.assertEqual(full(you(self.words)), [(True, False, None)] * 2); self.assertEqual(full(you(self.words), bot('x', stop='tool_use')), [(True, False, None)] * 2); self.assertEqual(full(you(self.words), bot(f'[{x}] One')), [(True, True, 'One'), (True, True, None)]); self.assertEqual(self.got(you(self.words), bot(f'[{x}]\n\n[{self.y}]  ')), [None, None])
    def test_message_sent_while_it_was_busy(self): row = {'type': 'attachment', 'attachment': {'type': 'queued_command', 'prompt': self.words, 'origin': {'kind': 'human'}}}; self.assertEqual(self.got(row, bot(f'[{self.x}] One')), ['One', None])


class Moving(Case):
    def now(self): return [(c['now']['is'], c['now']['line']) for c in comments.follow(self.p, self.a, comments.kept(self.p, self.a), self.state)]
    def test_line_moves_changes_goes(self):
        self.ask({'line': 5}, {'line': 10}, {'line': 15}, {'line': 20}, {'line': None}, {'side': 'old', 'line': 10}); self.assertEqual(self.now(), [('same', 5), ('same', 10), ('same', 15), ('same', 20), ('same', None), ('same', 10)])
        l = self.lines; self.save('new', 'new', *l[:9], 'eleven?', *l[10:14], *l[15:]); self.assertEqual(self.now(), [('same', 7), ('changed', 12), ('gone', 16), ('same', 21), ('changed', None), ('same', 10)])
        self.b.git(self.mine, 'mv', 'a.js', 'z.js'); self.state = review.state(self.p, self.a); f = comments.follow(self.p, self.a, comments.kept(self.p, self.a), self.state); self.assertEqual(([c['now']['path'] for c in f], f[0]['now']['line']), (['z.js'] * 5 + ['a.js'], 7)); self.b.put(self.mine, {'z.js': None}); self.state = review.state(self.p, self.a); self.assertEqual(self.now()[:2], [('gone', None)] * 2)
    def test_first_and_last_lines(self): self.ask({'line': 1}, {'line': 20}); self.save(*self.lines[1:19]); self.assertEqual(self.now(), [('gone', 1), ('gone', 18)])
    def test_old_side_follows_main(self): self.ask({'side': 'old', 'line': 10}); self.b.save(self.mine, {}, 'x'); self.b.save(self.at, {'a.js': 'top\n' + (self.at / 'a.js').read_text()}); self.b.git(self.mine, 'merge', '-q', 'main'); self.state = review.state(self.p, self.a); self.assertEqual(self.now(), [('same', 11)])
    def test_a_version_that_is_gone(self): self.ask({}); self.b.saved['reviews']['sid-a1']['comments'][0]['state'] = '0' * 64; self.assertEqual(self.now(), [('unknown', 10)])
    def test_moving_agrees_with_the_files(self):
        """Many made-up edits: a line that is 'same' has the same words, and no line that is still there once is lost."""
        dice = random.Random(4)
        for _ in range(300):
            old = [str(i) for i in range(dice.randrange(1, 15))]; new = list(old)
            for _ in range(dice.randrange(5)):
                at = dice.randrange(len(new) + 1); dice.random() < .5 and new.insert(at, f'n{dice.random()}') or new and at < len(new) and new.pop(at)
            import difflib; hunks = [(a + (b > a), b - a, c + (d > c), d - c) for kind, a, b, c, d in difflib.SequenceMatcher(None, old, new, False).get_opcodes() if kind != 'equal']
            for i, words in enumerate(old, 1):
                how, n = comments.move(i, hunks); self.assertEqual(how == 'same', words in new, (old, new, i)); how == 'same' and self.assertEqual(new[n - 1], words); self.assertTrue(1 <= n <= max(1, len(new)), (old, new, i, n))
    def test_conversation(self):
        words, (c,) = self.ask({}); self.lines[9] = 'fixed'; self.save(); self.assertEqual([(x['answer'], x['now']) for x in comments.conversation(self.p, self.a, self.state, [you(words), bot(f'[{c["tag"]}] Done')])], [('Done', {'is': 'changed', 'path': 'a.js', 'line': 10})]); s = review.changes(self.p, self.a, since=c['state']); self.assertEqual([(f['path'], f['add'], f['cut']) for f in s['files']], [('a.js', 1, 1)])


if __name__ == '__main__': unittest.main()

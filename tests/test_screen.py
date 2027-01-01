"""Real screens of Claude Code 2.1.358, saved in tests/screens without names and accounts."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import screen
SAVED = {p.stem: p.read_text() for p in (Path(__file__).parent / 'screens').glob('*.txt')}
WORDS = ' '.join(['word'] * 90)

class Screen(unittest.TestCase):
    def test_every_screen_is_used(self): self.assertEqual(set(SAVED), set(self.EMPTY) | set(self.DRAFTS) | set(self.OTHER))
    EMPTY = ('empty', 'empty-80', 'rest', 'suggestion', 'accept', 'plan', 'auto', 'working', 'working-queued', 'working-80', 'working-50', 'waiting-subs', 'ask-subs')  # hints in the box are not a message
    DRAFTS = {'draft': 'a draft of mine', 'draft-lines': 'a draft of mine\nsecond line\n  third ❯ line', 'draft-long': WORDS, 'draft-80': ' '.join(['word'] * 60), 'pasted': '[Pasted text #1 +29 lines]', 'working-draft': 'typed while working', 'after-esc': 'Count slowly from 1 to 200 in words', 'slash-whole': '/context', 'picture': '[Image #1] What colour is this? One word. See https://example.com/a?b=1', 'history': '/configStart one background sub-agent (Agent tool, general-purpose) that runs the Bash command "sleep 25". Do nothing else.'}
    OTHER = ('ask-edit', 'ask-bash', 'ask-choices', 'ask-plan', 'picker', 'picker-down', 'picker-80', 'again', 'config', 'bang', 'subs-focus')
    def test_an_empty_box(self):
        for n in self.EMPTY:
            with self.subTest(n): self.assertEqual(screen.prompt(SAVED[n]), '')
    def test_a_draft(self):
        for n, text in self.DRAFTS.items():
            with self.subTest(n): self.assertEqual(screen.prompt(SAVED[n]), text)
    def test_something_else_is_open(self):
        for n in self.OTHER:
            with self.subTest(n): self.assertIsNone(screen.prompt(SAVED[n])); self.assertIsNone(screen.mode(SAVED[n])); self.assertFalse(screen.working(SAVED[n]))
    def test_unknown_screens(self):
        rule = '─' * 40
        for text in ('', '\n\n', 'Trust this folder?\n❯ No, exit', f'{rule}\n❯ hi', f'{rule}\n❯ hi\n{rule}', f'{rule}\nsomething\n{rule}\n  manual mode on', f'{rule}\n❯ old message\n{rule}\n Do it?\n ❯ 1. Yes', f'{rule}\n❯ hi\nnot in the box\n{rule}\n  manual mode on', '\x1b[', '\x1b]8;;x'): self.assertIsNone(screen.prompt(text), text); self.assertIsNone(screen.mode(text)); self.assertIsNone(screen.picker(text)); self.assertIsNone(screen.switch(text))
    def test_modes(self):
        for n, mode in {'empty': 'default', 'accept': 'acceptEdits', 'plan': 'plan', 'auto': 'auto', 'working': 'default', 'draft': 'default', 'pasted': None, 'waiting-subs': 'default'}.items(): self.assertEqual(screen.mode(SAVED[n]), mode, n)
        self.assertEqual(screen.mode(SAVED['auto'].replace('auto mode on', 'bypass permissions on')), 'bypassPermissions')
    def test_working(self):
        self.assertEqual([n for n in sorted(SAVED) if screen.working(SAVED[n])], ['working', 'working-50', 'working-80', 'working-queued'])
    def test_the_list_of_models(self):
        names = ['Default (recommended)', 'Opus 5.6', 'Sonnet 5.6', 'Fable 5.2', 'Haiku 5.5']
        for n in ('picker', 'picker-80'): got = screen.picker(SAVED[n]); self.assertEqual([m['name'] for m in got], names); self.assertEqual([(m['now'], m['here']) for m in got], [(False, False)] * 4 + [(True, True)]); self.assertEqual(got[4]['about'], 'Fastest for quick answers'); self.assertTrue(screen.session_only(SAVED[n]))
        self.assertFalse(any(m['here'] for m in screen.picker(SAVED['picker-down']))); self.assertFalse(screen.session_only(SAVED['picker-down']))
        for n in set(SAVED) - {'picker', 'picker-80', 'picker-down'}: self.assertIsNone(screen.picker(SAVED[n]), n)
    def test_the_question_before_a_model_changes(self):
        got = screen.switch(SAVED['again']); self.assertTrue(got['yes']); self.assertIn('Switching to Sonnet 5.6 means the full history gets re-read.', got['text']); self.assertEqual([n for n in SAVED if screen.switch(SAVED[n])], ['again']); self.assertIn('more tokens. This conversation', got['text'])

if __name__ == '__main__': unittest.main()

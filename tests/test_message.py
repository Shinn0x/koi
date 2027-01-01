"""Messages as Claude Code really saves them. The rows are copied from version 2.1.358, with small pictures."""
import base64, json, sys, unittest, unittest.mock
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, message
from tests.fixtures import Home, bot, note, tool, you
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 50; HUMAN = {'kind': 'human'}
block = lambda data=PNG, kind='image/png': {'type': 'image', 'source': {'type': 'base64', 'media_type': kind, 'data': base64.b64encode(data).decode()}}
def shot(text, *ids, **more): return you([{'type': 'text', 'text': text}, *[block() for _ in ids]], imagePasteIds=list(ids), promptId='p1', **more)
def behind(*names): return you([{'type': 'text', 'text': f'[Image: source: /home/me/.local/state/koi/talk/koi-370171/{n}]'} for n in names], isMeta=True, turnCompanion=True, promptId='p1', origin=None)
def queued(prompt, **more): return {'type': 'attachment', 'uuid': 'aaaaaaaa-bbbb-1', 'timestamp': '2026-12-31T05:41:54.945Z', 'attachment': {'type': 'queued_command', 'prompt': prompt, 'commandMode': 'prompt', 'origin': HUMAN, 'timestamp': '2026-12-31T05:41:48.150Z', **more}}
wrap = lambda t: f'<pasted_content id="4f7f">\n{t}\n</pasted_content id="4f7f">'
tags = lambda n, a='': f'<command-name>/{n}</command-name>\n            <command-message>{n}</command-message>\n            <command-args>{a}</command-args>'
said = lambda row: (m := message.read(row)) and (m['text'], m['pictures'])


class Rows(unittest.TestCase):
    def test_a_picture(self): self.assertEqual(said(shot('[Image #1] What colour?', 1)), ('What colour?', 1)); self.assertEqual(said(shot('[Image #2] [Image #3] Two pictures.', 2, 3)), ('Two pictures.', 2)); self.assertEqual(said(shot('[Image #7] ', 7)), ('', 1))
    def test_a_mark_you_typed_yourself_stays(self):
        self.assertEqual(said(you('I typed [Image #1] myself')), ('I typed [Image #1] myself', 0)); self.assertEqual(said(you('[Image #1] first')), ('[Image #1] first', 0))
        self.assertEqual(said(shot('[Image #4] [Image #1] is typed', 4)), ('[Image #1] is typed', 1)); self.assertEqual(said(shot('[Image #1] [Image #1] is typed', 1)), ('[Image #1] is typed', 1))
    def test_a_picture_in_the_middle_of_a_sentence_keeps_its_place(self): self.assertEqual(said(shot('Is [Image #1] like [Image #2]?', 1, 2)), ('Is [Image #1] like [Image #2]?', 2)); self.assertEqual(said(shot('Look [Image #1]', 1)), ('Look', 1))
    def test_rows_from_before_there_were_numbers(self): r = shot('[Image #1] [Image #2] is typed', 1); del r['imagePasteIds']; self.assertEqual(said(r), ('[Image #2] is typed', 1))
    def test_the_picture_itself_is_missing(self): self.assertEqual(said(you('[Image #5] Look', imagePasteIds=[5])), ('Look', 1))
    def test_several_lines(self):
        t = 'Line one\n\n  line two with spaces\nSay OK'; self.assertEqual(said(you(f'\n\n{wrap(t)}\n')), (t, 0)); self.assertEqual(said(shot(f'[Image #12] \n\n{wrap(" " + t)}\n', 12)), (t, 1)); self.assertEqual(said(queued(wrap(t))), (t, 0)); self.assertEqual(said(you(f'Look at this:\n\n{wrap(t)}\n')), (f'Look at this:\n{t}', 0))
    def test_a_wrapper_inside_your_text_stays(self): t = 'Fix this\n<pasted_content id="98a2">\nold\n</pasted_content id="98a2">\nplease'; self.assertEqual(said(you(f'\n\n{wrap(t)}\n')), (t, 0))
    def test_tags_you_typed(self): self.assertEqual(said(you('<b>bold</b> is a tag')), ('<b>bold</b> is a tag', 0)); self.assertIsNone(said(you('<b>x</b>', origin=None)))
    def test_commands(self):
        self.assertEqual(said(you(tags('mango', 'please'))), ('/mango please', 0)); self.assertEqual(said({'type': 'system', 'subtype': 'local_command', 'content': tags('context')}), ('/context', 0)); self.assertTrue(message.read(you(tags('mango')))['command'])
        self.assertIsNone(message.read({'type': 'system', 'subtype': 'local_command', 'content': '<local-command-stdout>x</local-command-stdout>'})); self.assertEqual(said({'type': 'system', 'subtype': 'informational', 'content': 'Unknown command: /nosuch'}), ('/nosuch', 0))
    def test_while_it_works(self): m = message.read(queued([{'type': 'text', 'text': '[Image #10] Now'}, block()], imagePasteIds=[10])); self.assertEqual((m['text'], m['pictures'], m['at']), ('Now', 1, 1798695708.15))
    def test_what_you_did_not_say(self):
        for r in (you('x', isMeta=True), you('This session is being continued from', isCompactSummary=True, origin=None), note('a', 'completed'), note('a', 'completed', busy=True), bot('hi'), you([block()], origin={'kind': 'coordinator'}), you([{'type': 'tool_result', 'content': 'x'}, block()], origin=None), you('<local-command-stdout>x</local-command-stdout>', origin=None), you([]), you(None), {'type': 'user', 'message': None}, {'type': 'attachment', 'attachment': None}, {}): self.assertIsNone(message.read(r), r)


class Chat(unittest.TestCase):
    def setUp(self): self.h = Home(); self.addCleanup(self.h.close); self.s = koi.Session(self.h.session(), self.h.home)
    def log(self, *rows): self.h.write(*rows); self.s.refresh(); return self.s.agent()['log']
    def refused(self, status, ref):
        with self.assertRaises(koi.Refused) as e: self.s.shot(ref)
        self.assertEqual(e.exception.status, status)
    def test_lines_have_their_pictures(self):
        r = {**shot('[Image #2] [Image #3] Two', 2, 3), 'uuid': 'b4f2e2d3-e20f-40a8-96a1-53f92242b3f5'}; line = self.log(you('é before it'), r, behind('2a4ece4d3084.png', 'ae8998cfef95.png'))[-1]; self.assertEqual((line['t'], line['pics']), ('Two', ['b4f2e2d3-e20f-0', 'b4f2e2d3-e20f-1'])); self.assertEqual(self.s.shot(line['pics'][1]), (PNG, 'png')); self.assertNotIn('data', json.dumps(self.s.agent()))
        self.refused(404, 'b4f2e2d3-e20f-2'); self.refused(404, '../../key'); self.assertEqual(self.s.story.heard[-1]['names'], ['2a4ece4d3084.png', 'ae8998cfef95.png'])
        late = koi.Session(self.s.info, self.h.home); late.refresh(); self.assertEqual(late.shot('b4f2e2d3-e20f-0'), (PNG, 'png'))
    def test_a_picture_that_is_gone(self):
        line = self.log({**shot('[Image #1] x', 1), 'uuid': 'b4f2e2d3-e20f-4'})[-1]; p = self.s.tail.path; p.write_text('{}\n' * 500); self.refused(410, line['pics'][0]); p.unlink(); self.refused(410, line['pics'][0])
    def test_only_real_pictures(self):
        for n, b in enumerate((block(b'<svg onload=x>', 'image/svg+xml'), block(b'<html>'), {'type': 'image', 'source': {'type': 'url', 'url': 'http://x'}}, {'type': 'image', 'source': {'type': 'base64', 'data': '!!!'}}, {'type': 'image'})): line = self.log({**you([{'type': 'text', 'text': '[Image #1] x'}, b], imagePasteIds=[1]), 'uuid': f'0000000{n}-e20f-4'})[-1]; self.refused(410, line['pics'][0])
        with unittest.mock.patch.object(koi.talk, 'PICTURE', 20): line = self.log({**shot('[Image #1] x', 1), 'uuid': '00000009-e20f-4'})[-1]; self.refused(410, line['pics'][0])
    def test_commands_in_the_chat(self):
        log = self.log(you(tags('mango', 'please')), you(tags('clear'), origin=None), {'type': 'system', 'subtype': 'local_command', 'content': tags('model')}, {'type': 'system', 'uuid': 'u77', 'subtype': 'informational', 'content': 'Unknown command: /nosuch'}); self.assertEqual([(l['k'], l['t']) for l in log], [('you', '/mango please'), ('you', '/nosuch'), ('step', 'Unknown command: /nosuch')])
    def test_a_long_task_for_a_sub_agent_is_still_a_step(self): t = koi.ask_for_sub('a\nb\nc\nd\ne', None); self.assertEqual([(l['k'], l['t']) for l in self.log(you(f'\n\n{wrap(t)}\n'))], [('step', 'Asked for a sub-agent: a\nb\nc\nd\ne')])
    def test_only_a_picture(self): self.log(shot('[Image #1] ', 1)); self.assertEqual(self.s.story.latest(), 'Looking at your picture')
    def test_a_turn_begins_with_several_lines_too(self): self.log(you('a'), bot('See http://one.test'), you('\n\n' + wrap('1\n2\n3\n4') + "\n"), bot('See http://two.test')); r = self.s.facts.result(); self.assertEqual((r['links'], r['since']['links']), (['http://two.test'], ['http://two.test']))

if __name__ == '__main__': unittest.main()

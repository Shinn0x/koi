import os, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import complete
from tests import test_control

class Names(unittest.TestCase):
    until, get, in_state, start, refused = (getattr(test_control.Control, n) for n in ('until', 'get', 'in_state', 'start', 'refused'))
    def setUp(self): test_control.Control.setUp(self); self.i = self.start()
    def put(self, name, text='', base=None): p = (base or self.h.work) / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text); return p
    def names(self, kind, text=''): return [f['name'] for f in self.k.complete(self.i, kind, text)['found']]

    def test_commands(self):
        self.put('.claude/commands/ship.md', '---\ndescription: "Send it out"\n---\nDo it'); self.put('.claude/commands/web/check.md', '# Look at the page\nmore'); self.put('.claude/skills/paint/SKILL.md', '---\nname: x\ndescription: >\n  Paints things\n  well\n---\n'); self.put('.claude/skills/secretly/SKILL.md', '---\nuser-invocable: false\n---\nno')
        self.put('commands/mine.md', '', self.h.home); self.put('commands/ship.md', 'the other one', self.h.home); got = {c['name']: c for c in self.k.complete(self.i, 'command', '')['found']}
        self.assertEqual([got[n]['about'] for n in ('/ship', '/web:check', '/paint', '/mine')], ['Send it out', 'Look at the page', 'Paints things', '']); self.assertNotIn('/secretly', got); self.assertEqual(got['/ship'], {'name': '/ship', 'about': 'Send it out', 'insert': '/ship ', 'screen': False})
        self.assertEqual(self.names('command', '/conf'), ['/config']); self.assertTrue(self.k.complete(self.i, 'command', 'config')['found'][0]['screen']); self.assertEqual(self.names('command', 'nothing like it'), [])
    def test_a_command_never_shows_another_file(self):
        self.put('id_rsa', 'KEY'); self.put('.env', 'TOKEN=1'); at = self.h.work / '.claude/commands'; at.mkdir(parents=True); [os.symlink(self.h.work / t, at / f'{n}.md') for n, t in (('a', 'id_rsa'), ('b', '.env'), ('c', 'nowhere'))]
        self.assertEqual([c for c in complete.commands(self.h.work, self.h.home) if c[0] in 'abc'], [])
    def test_files(self):
        for n in ('src/menu.js', 'src/my page.js', 'menu.md', 'docs/a/menus.txt', '.env', '.git/config', 'node_modules/x/menu.js', 'keys/server.pem', 'credentials.json', 'src/.hidden/menu.js'): self.put(n)
        self.assertEqual(self.names('file', 'menu'), ['menu.md', 'src/menu.js', 'docs/a/menus.txt']); self.assertEqual(self.names('file', '@src/'), ['src/', 'src/menu.js', 'src/my page.js']); self.assertEqual([f['insert'] for f in self.k.complete(self.i, 'file', 'src/m')['found']], ['@src/menu.js ', '@"src/my page.js" '])
        every = self.names('file'); self.assertEqual([n for n in every if 'env' in n or 'git' in n or 'node' in n or 'pem' in n or 'cred' in n or 'hidden' in n], [])
    def test_links_are_not_followed(self): out = self.h.work.parent / 'out'; self.put('x.txt', base=out); os.symlink(out, self.h.work / 'link'); os.symlink(self.h.work, self.h.work / 'round'); self.assertEqual(self.names('file'), [])
    def test_not_too_many(self):
        for n in range(80): self.put(f'f{n}.txt')
        self.assertEqual(len(self.names('file')), 50); old, complete.LOOKED = complete.LOOKED, 30; self.addCleanup(setattr, complete, 'LOOKED', old); self.assertLessEqual(len(complete.files(self.h.work)), 30)
    def test_odd_requests(self): self.refused(400, self.k.complete, self.i, 'x', ''); self.refused(404, self.k.complete, 'koi-nope', 'file', ''); self.assertIsInstance(self.names('file', None), list); self.assertEqual(self.names('file', '../'), [])


if __name__ == '__main__': unittest.main()

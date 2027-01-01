import json, os, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi
from tests import test_control

class Folders(unittest.TestCase):  # borrows helpers, not tests, from Control
    until, get, in_state, refused = (getattr(test_control.Control, n) for n in ('until', 'get', 'in_state', 'refused'))
    def setUp(self):
        test_control.Control.setUp(self); self.me = (Path(self.h.tmp.name) / 'me').resolve(); self.k.user = self.me
        for p in ('code/shop/.git', 'code/blog/src', 'code/.secret', '.ssh', 'Documents'): (self.me / p).mkdir(parents=True)
        (self.me / 'code/README.md').write_text('my projects'); (self.me / 'code/blog/package.json').write_text('{}')
    def look(self, at, name=None, **more): return self.k.look(at, name or '', name is not None, **more)
    def names(self, at): return [f['name'] for f in self.look(at)['folders']]

    def test_any_folder_can_be_used_as_it_is(self):
        for at in ('~/code', '~/code/', str(self.me / 'code'), 'code'): r = self.look(at); self.assertEqual((r['state'], r['target']), ('folder', {'label': '~/code', 'exists': True}), at)
        self.assertEqual(self.names('~/code'), ['blog', 'shop'])
    def test_home_itself_can_only_hold_new_folders(self): r = self.look('~'); self.assertEqual((r['state'], r['target']), ('folder', None)); self.assertIn('inside your home', r['why']); self.assertEqual(self.look('~', 'toys')['target'], {'label': '~/toys', 'exists': False})
    def test_name_makes_a_folder_inside(self):
        self.assertEqual(self.look('~/code', 'new shop')['target'], {'label': '~/code/new shop', 'exists': False}); self.assertEqual(self.look('~/code', 'shop')['target'], {'label': '~/code/shop', 'exists': True}); r = self.look('~/code', ''); self.assertIsNone(r['target']); self.assertIn('name', r['why'])
    def test_same_name_is_not_nested(self): self.assertEqual(self.look('~/code', 'Code')['target'], {'label': '~/code', 'exists': True})
    def test_bad_names_are_explained(self):
        for n in ('../x', 'a/b', '.hidden', '..', 'a\nb', 'x' * 300, 'README.md'): r = self.look('~/code', n); self.assertIsNone(r['target'], n); self.assertTrue(r['why'], n)
    def test_the_folder_window_gets_sizes_dates_and_places(self):
        os.utime(self.me / 'code/shop', (1000, 1000)); (self.me / 'code/.env').write_text('x'); (self.me / 'Music').mkdir(); (self.me / 'Desktop').mkdir(); r = self.look('~/code', files=True)
        self.assertEqual(r['folders'][1], {'name': 'shop', 'label': '~/code/shop', 'at': 1000000, 'items': 0}); self.assertEqual(r['folders'][0]['items'], 2); self.assertEqual([(f['name'], f['size']) for f in r['files']], [('README.md', 11)])
        self.assertEqual(r['places'], [{'name': 'Home', 'label': '~'}, {'name': 'Documents', 'label': '~/Documents'}, {'name': 'Music', 'label': '~/Music'}, {'name': 'Desktop', 'label': '~/Desktop'}, {'name': 'work', 'label': str(self.h.work.resolve())}]); self.assertNotIn('files', self.look('~/code'))
        for at in ('~/.ssh', '/etc'): self.assertNotIn('files', self.look(at, files=True))
    def test_recent_folders(self):
        self.k.allow(self.me / 'code/blog'); self.k.allow(self.me / 'code/shop'); (self.me / 'code/shop/.git').rmdir(); (self.me / 'code/shop').rmdir(); r = self.k.recent(); self.assertEqual((r['state'], r['target'], r['files']), ('recent', None, [])); self.assertEqual([(f['name'], f['label'], f['items']) for f in r['folders']], [('blog', '~/code/blog', 2), ('work', str(self.h.work.resolve()), 0)]); self.assertEqual(r['places'][0]['name'], 'Home')
    def test_new_folder_and_suggestions_while_typing(self):
        r = self.look('~/code/sh'); self.assertEqual((r['state'], r['target'], [f['name'] for f in r['folders']]), ('new', {'label': '~/code/sh', 'exists': False}, ['shop'])); r = self.look('~/nope/deep'); self.assertEqual((r['state'], r['target']), ('missing', None)); self.assertIn('~/nope', r['why'])
        self.assertEqual(self.look(str(self.me)[:-1])['folders'][0]['label'], '~')
    def test_hidden_and_outside_folders_stay_closed(self):
        (self.me / 'code/link').symlink_to('/etc'); (self.me / 'code/keys').symlink_to(self.me / '.ssh')
        for at in ('~/.ssh', '~/code/.secret', '/etc', '~/code/link', '~/code/keys', '~/.new'):
            r = self.look(at); self.assertEqual((r['state'], r['folders'], r['target']), ('blocked', [], None), at); self.refused(403, self.k.start, at, '', None, True)
        self.assertEqual(self.names('~/code'), ['blog', 'shop']); self.assertFalse((self.me / '.new').exists()); self.refused(403, self.k.start, '~', ''); self.refused(403, self.k.start, '~/..', '')
    def test_start_in_a_new_folder_only_when_asked(self):
        self.refused(404, self.k.start, '~/code/toys', ''); self.assertFalse((self.me / 'code/toys').exists()); self.refused(404, self.k.start, '~/nope/toys', '', None, True)
        i = self.k.start('~/code/toys', '', None, True); a = self.in_state(i, 'rest'); self.assertEqual(a['folder'], str(self.me / 'code/toys')); self.assertEqual(self.k.folders()[0]['label'], '~/code/toys')
    def test_a_failed_start_leaves_no_folder(self): self.k.claude = ['no-such-claude']; self.refused(500, self.k.start, '~/code/toys', '', None, True); self.assertFalse((self.me / 'code/toys').exists())
    @unittest.skipIf(os.geteuid() == 0, 'root may open everything')
    def test_folders_without_access_say_so(self):
        shut, read = self.me / 'code/shut', self.me / 'code/read'; shut.mkdir(); read.mkdir(); shut.chmod(0); read.chmod(0o500); self.addCleanup(lambda: (shut.chmod(0o700), read.chmod(0o700)))
        for name in (None, 'x'): r = self.look('~/code/shut', name); self.assertEqual((r['state'], r['target']), ('blocked', None)); self.assertIn('access', r['why'])
        self.assertTrue(self.look('~/code/read')['target']); r = self.look('~/code/read', 'x'); self.assertIsNone(r['target']); self.assertIn('create', r['why']); r = self.look('~/code/read/new'); self.assertEqual((r['state'], r['target']), ('new', None)); self.assertIn('create', r['why'])
    def test_strange_input(self):
        for at in ('', None, 5): self.assertEqual(self.look(at)['label'], '~')
        for at in ('a\0b', 'a\nb'): self.refused(400, self.look, at); self.refused(400, self.k.start, at)
        (self.me / 'code/a.txt').write_text(''); self.assertIn('file', self.look('~/code/a.txt')['why'])

if __name__ == '__main__': unittest.main()

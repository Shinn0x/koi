import os, sys, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi
from tests.fixtures import Home, bot, made, result, you

class Files(unittest.TestCase):
    def setUp(self): self.h = Home(); self.addCleanup(self.h.close); self.w = self.h.work
    def put(self, name, text='x', ago=0):
        p = self.w / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
        if ago: os.utime(p, (time.time() - ago,) * 2)
        return p
    def session(self, *rows): self.h.write(*rows); s = koi.Session(self.h.session(), self.h.home); s.refresh(); return s
    def names(self, s): return [f['name'] for f in s.agent()['files']]
    def refused(self, s, fid):
        with self.assertRaises(koi.Refused) as e: koi.open_file(s, fid)
        return e.exception.status

    def test_documents_are_listed_and_code_is_not(self):
        s = self.session(*[made(self.put(n)) for n in ('report.md', 'app.py', 'data.csv', 'page.html', 'logo.svg', 'all.zip')])
        self.assertEqual([(f['name'], f['kind']) for f in s.agent()['files']], [('report.md', 'doc'), ('data.csv', 'sheet'), ('page.html', 'page'), ('logo.svg', 'image'), ('all.zip', 'file')]); f = s.agent()['files'][0]; self.assertEqual((f['size'], f['url']), (1, None)); self.assertGreater(f['at'], 1e12)

    def test_editing_an_old_document_does_not_list_it(self): self.assertEqual(self.names(self.session(result({'type': 'update', 'filePath': str(self.put('README.md'))}))), [])

    def test_sub_agent_files_belong_to_the_main_agent(self):
        self.h.meta('aa'); self.h.write(made(self.put('found.csv')), sub='aa'); self.assertEqual(self.names(self.session(you('Go'))), ['found.csv'])

    def test_file_named_in_a_reply(self):
        self.put('out/chart.png'); self.put('old.pdf', ago=9000); s = self.session(bot('I made `out/chart.png`, see also old.pdf, missing.pdf and ../secret.pdf.')); self.assertEqual(self.names(s), ['chart.png'])

    def test_full_path_in_a_reply(self): p = self.put('my.pdf'); self.assertEqual(self.names(self.session(bot(f'Saved to {p}.'))), ['my.pdf'])

    def test_file_named_before_it_exists_shows_up_later(self):
        s = self.session(bot('Creating plan.pdf in the background.')); self.assertEqual(self.names(s), []); self.put('plan.pdf'); self.assertEqual(self.names(s), ['plan.pdf'])

    def test_links(self):
        s = self.session(bot('See https://example.com/a and (https://example.com/a). Also http://localhost:3000/x, javascript:alert(1) and ftp://x.y.'), you('look at https://not-the-agent.com')); links = s.agent()['files']
        self.assertEqual([(f['kind'], f['url'], f['name'], f['size']) for f in links], [('link', 'https://example.com/a', 'example.com/a', None), ('link', 'http://localhost:3000/x', 'localhost:3000/x', None)])

    def test_chat_has_a_line_for_each_new_file(self):
        s = self.session(made(self.put('a.md')), bot('Done')); line = s.agent()['log'][0]; self.assertEqual((line['k'], line['t'], line['f']), ('file', 'a.md', s.agent()['files'][0]['id']))

    def test_secrets_are_never_listed(self):
        rows = [made(self.put(n)) for n in ('.env', 'server.key', '.env.md', 'id_rsa.txt', 'credentials.csv')]; self.assertEqual(self.names(self.session(*rows)), [])

    def test_open(self):
        s = self.session(made(self.put('a.md', '# Hi'))); path, kind = koi.open_file(s, s.agent()['files'][0]['id']); self.assertEqual((path.read_text(), kind), ('# Hi', 'doc'))

    def test_swapped_for_a_shortcut_is_refused(self):
        p = self.put('a.md'); s = self.session(made(p)); fid = s.agent()['files'][0]['id']; p.unlink(); p.symlink_to('/etc/hostname'); self.assertEqual(self.refused(s, fid), 403); self.assertEqual(self.names(s), ['a.md'])

    def test_shortcut_to_a_secret_in_the_same_folder_is_refused(self):
        self.put('.env', 'TOKEN=1'); p = self.put('a.md'); s = self.session(made(p)); fid = s.agent()['files'][0]['id']; p.unlink(); p.symlink_to(self.w / '.env'); self.assertEqual(self.refused(s, fid), 403)

    def test_deleted_file_says_so(self):
        p = self.put('a.md'); s = self.session(made(p)); fid = s.agent()['files'][0]['id']; p.unlink(); self.assertEqual(self.refused(s, fid), 410)

    def test_unknown_file(self): self.assertEqual(self.refused(self.session(you('x')), '../../etc/passwd'), 404)
    def temp(self):
        """Claude's own temporary folder, where an agent draws things that don't belong in the project."""
        t = Path(self.h.tmp.name) / 'tmp'; d = t / f'claude-{os.getuid()}' / 'work' / 'scratchpad'; d.mkdir(parents=True); old = os.environ.get('CLAUDE_CODE_TMPDIR'); os.environ['CLAUDE_CODE_TMPDIR'] = str(t)
        self.addCleanup(lambda: os.environ.pop('CLAUDE_CODE_TMPDIR') if old is None else os.environ.update(CLAUDE_CODE_TMPDIR=old)); return d
    def test_a_drawing_in_claudes_temporary_folder(self):
        d = self.temp(); (d / 'idea.png').write_bytes(b'png'); s = self.session(bot(f'Picture: `{d}/idea.png`')); f = s.agent()['files'][0]; self.assertEqual((f['name'], f['kind'], f['path']), ('idea.png', 'image', str((d / 'idea.png').resolve()))); self.assertEqual(koi.open_file(s, f['id'])[0].read_bytes(), b'png')
    def test_only_what_the_agent_shows_you_from_there(self):
        d = self.temp(); (d / 'notes.md').write_text('x'); self.assertEqual(self.names(self.session(made(d / 'notes.md'))), [])
    def test_nothing_else_from_the_temporary_folder(self):
        d = self.temp(); out = d.parents[2] / 'other.png'; out.write_text('x'); (d / '.env.md').write_text('x'); (d / 'run.sh').write_text('x'); (d / 'way.png').symlink_to('/etc/hostname'); self.assertEqual(self.names(self.session(bot(f'{out} {d}/.env.md {d}/run.sh {d}/way.png'))), [])
    def test_a_drawing_swapped_for_a_shortcut_is_refused(self):
        d = self.temp(); p = d / 'idea.png'; p.write_text('x'); s = self.session(bot(f'{p}')); fid = s.agent()['files'][0]['id']; p.unlink(); p.symlink_to('/etc/hostname'); self.assertEqual(self.refused(s, fid), 403)
    def test_outside_the_folder_is_not_listed(self):
        o = Path(self.h.tmp.name) / 'elsewhere.md'; o.write_text('x'); self.assertEqual(self.names(self.session(made(o))), [])
    def test_same_file_twice_is_one(self): p = self.put('a.md'); self.assertEqual(self.names(self.session(made(p), made(p), bot('see a.md'))), ['a.md'])
    def test_at_most_50(self): n = self.names(self.session(*[made(self.put(f'n{i}.md')) for i in range(60)])); self.assertEqual((len(n), n[-1]), (50, 'n59.md'))

if __name__ == '__main__': unittest.main()

import json, os, subprocess, sys, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import leaks, repo
from tests.gitbox import Box
from tests.pace import SLOW

# Made-up keys, put together from parts, so that this file itself holds nothing that looks like one.
AWS, GH, ANT = 'AK' + 'IA' + 'Q3EGR7ZK2MWX5TBN', 'gh' + 'p_' + 'a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8', 'sk-' + 'ant-api03-' + 'Zz9_yY8-' * 11
PEM = '-----BEGIN ' + 'RSA PRIVATE KEY-----\n' + ('MIIEowIBAAKCAQEAx7Yk' * 3 + '\n') * 4 + '-----END ' + 'RSA PRIVATE KEY-----\n'


class Case(unittest.TestCase):
    def setUp(self): self.b = Box(self); self.at = self.b.make({'a.js': 'one\n', 'README.md': '# Shop\n'}); leaks._done.clear()
    def find(self, **k): out = leaks.search(self.at, **k); self.said = json.dumps(out); [self.assertNotIn(s, self.said) for s in (AWS, GH, ANT, 'MIIEow', 'hunter')]; return out
    def places(self, **k): return [(p['kind'], p['file'], p['line'], p['now']) for p in self.find(**k)['places']]
    def git(self, *a): return self.b.git(self.at, *a)


class Search(Case):
    def test_nothing(self): self.assertEqual(self.find(), {'places': [], 'more': 0, 'whole': True, 'why': []})
    def test_every_kind(self):
        some = {'aws': AWS, 'github': GH, 'anthropic': ANT, 'openai': 'sk-' + 'proj-' + 'Ab3_' * 14, 'slack': 'xo' + 'xb-123456789012-' + 'aB3' * 8, 'stripe': 'sk_' + 'live_' + 'aB3d' * 6, 'google': 'AI' + 'za' + 'Sy_9-' * 7, 'sendgrid': 'S' + 'G.' + 'aB3_' * 5 + 'aB.' + 'aB3-' * 10 + 'aB3', 'npm': 'np' + 'm_' + 'aB3d' * 9, 'gitlab': 'gl' + 'pat-' + 'aB3_' * 5}
        for kind, key in some.items():
            with self.subTest(kind): self.assertEqual([p['kind'] for p in leaks.look(f'x = "{key}"\n'.encode())], [kind]); self.assertTrue(leaks.NAMES[kind])
        self.assertEqual([(p['kind'], p['line']) for p in leaks.look(('a\n' + PEM).encode())], [('private', 2)]); self.assertEqual([p['kind'] for p in leaks.look(json.dumps({'key': PEM}).encode())], ['private'])
    def test_what_only_looks_alike(self):
        for words in ('AK' + 'IAIOSFODNN7EXAMPLE', 'task-antenna', '-----BEGIN ' + 'PRIVATE KEY-----', '-----BEGIN PUBLIC KEY-----\n' + 'MIIB' * 20, '-----BEGIN CERTIFICATE-----\n' + 'MIIB' * 20, 'gh' + 'p_short', 'xAK' + 'IAQ3EGR7ZK2MWX5TBN', 'sk_' + 'test_' + 'aB3d' * 6): self.assertEqual(leaks.look(words.encode()), [], words)
    def test_old_commit_branch_stash_message_and_tag(self):
        self.b.save(self.at, {'old.js': f'\n\nk = "{AWS}"\n'}); self.b.save(self.at, {'old.js': 'clean\n'}); self.assertEqual(self.places(), [('aws', 'old.js', 3, False)]); p = self.find()['places'][0]; first = self.git('rev-parse', '--short=8', 'HEAD~1'); self.assertEqual((p['commit'], p['sure'], p['date'][:2]), (first, True, '20'))
        self.git('checkout', '-qb', 'side'); self.b.save(self.at, {'side.js': GH}); self.git('checkout', '-q', '-'); self.assertIn(('github', 'side.js', 1, False), self.places())
        self.b.put(self.at, {'a.js': ANT}); self.git('stash', '-q'); self.assertIn(('anthropic', 'a.js', 1, False), self.places())
        self.b.save(self.at, {'b.js': 'b\n'}, f'Use {AWS}'); self.git('tag', '-a', 'v1', '-m', f'one\n\n{GH}'); got = self.find()['places']; self.assertEqual({(p['kind'], p['where'], p['file']) for p in got if p['where'] != 'file'}, {('aws', 'message', None), ('github', 'tag', None)}); self.assertEqual(len(got), 5)
    def test_files_of_today(self):
        self.b.save(self.at, {'k.js': AWS + '\n', '.gitignore': '.env\nsecret.txt\n'}); self.b.put(self.at, {'new.js': '\n' + GH, '.env': f'K={ANT}\n', 'secret.txt': ANT}); got = self.find()['places']; self.assertEqual([(p['file'], p['line'], p['now'], bool(p['commit'])) for p in got], [('k.js', 1, True, True), ('new.js', 2, True, False)])  # ignored files don't go anywhere
        self.b.put(self.at, {'k.js': 'gone\n'}); self.assertEqual([(p['file'], p['now']) for p in self.find()['places']], [('new.js', True), ('k.js', False)])
    def test_key_files_by_name(self):
        self.b.save(self.at, {'.env': 'PASSWORD=hunter\n', '.env.example': 'PASSWORD=\n', '.env.sample': 'x\n', 'config/.env.production': 'A=hunter2\n', 'id_card.js': 'x\n', 'secrets.py': 'x\n', 'id_rsa': 'x\n', 'id_rsa.pub': 'ssh-rsa AAAA\n', 'credentials.md': 'x\n'}); self.assertEqual({p[:2] for p in self.places()}, {('file', '.env'), ('file', 'config/.env.production'), ('file', 'id_rsa')})
    def test_an_env_file_inside_says_its_name_once(self): self.b.save(self.at, {'.env': f'A={AWS}\nB={GH}\n'}); self.assertEqual({p[:3] for p in self.places()}, {('file', '.env', None)})
    def test_maybe_kinds_never_are_sure(self):
        self.b.save(self.at, {'c.py': 'password = "hunter-9fK2xQ7vLm3Zp8"\nurl = "postgres://bob:hunter22x@db.test/x"\npassword = "your-password-goes-here"\nurl2 = "https://user:password@example.com"\ntoken = "${TOKEN_FROM_ENV_1234567}"\n', 'max.min.js': 'x' * 3000 + 'token="hunter9fK2xQ7vLm3Zp8"'}); got = self.find()['places']; self.assertEqual([(p['kind'], p['line'], p['sure']) for p in got], [('password', 1, False), ('address', 2, False)])
        self.b.save(self.at, {'c.py': 'x\n'}); self.assertEqual(self.places(), [])  # these are looked for in the files of today only
        self.b.put(self.at, {f'p{n:02}.py': 'secret = "hunter-9fK2xQ7vLm3Zp8"\n' for n in range(32)}); got = self.find(); self.assertEqual((len(got['places']), got['more']), (20, 12))
    def test_odd_files(self):
        self.b.save(self.at, {'é 🐟 "x".js': AWS, 'line\nbreak': GH, '-f': ANT}); (self.at / 'pic.bin').write_bytes(b'\0\1' + AWS.encode()); (self.at / 'link').symlink_to('/etc/passwd'); (self.at / 'away').symlink_to(self.b.home); os.mkfifo(self.at / 'pipe')
        self.assertEqual({p[1] for p in self.places()}, {'é 🐟 "x".js', 'line\nbreak', '-f', 'pic.bin'})
    def test_second_search_reads_only_new_objects(self):
        self.b.save(self.at, {'k.js': AWS}); self.b.save(self.at, {'k.js': 'x\n'}); first = self.places(); read = []; real = leaks.look; p = mock.patch.object(leaks, 'look', lambda data, *a, **k: (read.append(bytes(data)), real(data, *a, **k))[1]); p.start(); self.addCleanup(p.stop)
        self.assertEqual(self.places(), first); self.assertEqual([r for r in read if AWS.encode() in r], []); read.clear(); self.b.save(self.at, {'n.js': GH}); self.assertEqual(len(self.places()), 2); self.assertEqual(sum(GH.encode() in r for r in read), 1 if len(read) < 4 else 2)
    def test_only_some_commits(self):
        self.b.save(self.at, {'k.js': AWS}); old = self.git('rev-parse', 'HEAD'); self.b.save(self.at, {'n.js': GH}); new = self.git('rev-parse', 'HEAD'); self.b.put(self.at, {'today.js': ANT}); self.assertEqual(self.places(commits=[new, '^' + old]), [('github', 'n.js', 1, False)]); self.assertEqual(len(self.find(commits=[new])['places']), 2)
    def test_before_the_first_commit(self): new = self.b.root / 'new'; new.mkdir(); self.git('init', '-q', str(new)); self.at = new; self.b.put(new, {'k.js': AWS}); self.assertEqual(self.places(), [('aws', 'k.js', 1, True)])
    def test_no_git(self):
        at = self.b.root / 'plain'; at.mkdir(); self.at = at
        with self.assertRaises(repo.NoGit): self.find()


class NotWhole(Case):
    def test_shallow_copy(self):
        self.b.save(self.at, {'b': 'b\n'}); two = self.b.root / 'two'; subprocess.run(['git', 'clone', '-q', '--depth=1', f'file://{self.at}', str(two)], check=True, capture_output=True); self.at = two; out = self.find(); self.assertFalse(out['whole']); self.assertIn('history', out['why'][0])
    def test_missing_object(self):
        self.b.save(self.at, {'k.js': 'gone soon\n'}); id = self.git('rev-parse', 'HEAD:k.js'); self.b.save(self.at, {'k.js': 'x\n', 'z.js': GH}); (self.at / '.git/objects' / id[:2] / id[2:]).unlink(); out = self.find(); self.assertFalse(out['whole']); self.assertEqual([p['kind'] for p in out['places']], ['github'])
    def test_big_file(self):
        with mock.patch.object(leaks, 'BIG', 1000): self.b.save(self.at, {'big.txt': 'x' * 2000 + AWS}); out = self.find()
        self.assertFalse(out['whole']); self.assertEqual(out['places'], []); self.assertIn('big.txt', out['why'][0])
    def test_stopped(self): self.b.save(self.at, {f'{n}.js': f'{n}' for n in range(50)}); out = self.find(stop=lambda: True); self.assertFalse(out['whole']); self.assertIn('stopped', out['why'][0])
    def test_hostile_settings_run_nothing(self):
        self.b.save(self.at, {'k.js': AWS, '.gitattributes': '* diff=bad filter=bad merge=bad\n'}); self.b.hostile(self.at); os.utime(self.at / 'k.js'); self.b.ran(); self.assertEqual(self.places(), [('aws', 'k.js', 1, True)]); self.assertTrue(self.find()['places'][0]['commit']); self.assertEqual(self.b.ran(), [])


class Hiding(unittest.TestCase):
    def test_a_key_in_output(self):
        h = leaks.Hider(); self.assertEqual(h(f'using {AWS} and {GH}.'), 'using (key hidden) and (key hidden).'); self.assertEqual(h('all fine'), 'all fine'); self.assertNotIn('hunter', h('pushing to https://bob:hunter22@host.test/x'))
    def test_a_key_over_many_lines(self): h = leaks.Hider(); out = [h(l) for l in ('a\n' + PEM + 'b').split('\n')]; self.assertNotIn('MIIE', '\n'.join(out)); self.assertEqual((out[0], out[-1]), ('a', 'b'))
    def test_a_start_without_an_end(self): h = leaks.Hider(); h(PEM.split('\n')[0]); [h('MIIE' * 10) for _ in range(300)]; self.assertEqual(h('still here'), 'still here')
    def test_a_command_with_a_key(self): self.assertTrue(leaks.has(f'curl -H "x: {GH}" https://x.test')); self.assertTrue(leaks.has('curl https://bob:hunter22@x.test')); self.assertFalse(leaks.has('rsync -a dist/ me@host.test:www'))


class Speed(Case):
    def test_many_files(self):
        self.b.put(self.at, {f'd{n % 40}/{n}.js': f'const n{n} = {n};\n' * 200 for n in range(1500)}); self.git('add', '-A'); self.git('commit', '-qm', 'many'); began = time.monotonic(); self.assertTrue(self.find()['whole']); self.assertLess(time.monotonic() - began, 6 * SLOW)


if __name__ == '__main__': unittest.main()

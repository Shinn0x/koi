import json, os, sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import check, leaks, repo, review, run
from tests.gitbox import Box, until
from tests.test_leaks import AWS, GH

STEPS = '# Shop\nA small shop.\n\n## How to run it\n\n```\npython3 shop.py\n```\n\n## Notes\nx\n'


class Case(unittest.TestCase):
    def setUp(self): self.b = Box(self); self.at = self.b.make({'a.js': 'one\n', 'README.md': STEPS}); self.p = self.b.project(self.at); leaks._done.clear()
    def git(self, *a): return self.b.git(self.at, *a)
    def tried(self, cmd): run.save(self.p, 'test', cmd); r = run.test(self.p, review.folder(self.p)); self.assertTrue(r.ended.wait(20)); until(lambda: self.p.read()['test']['last'])
    def is_(self, c, what, *words): self.assertEqual(c['is'], what, c); [self.assertIn(w, c['text']) for w in words]; return c


class Tasks(Case):
    def test_only_your_columns_count(self):
        t = lambda col, title='Cart', note='': {'id': 't', 'title': title, 'col': col, 'note': note}
        self.is_(check.tasks([t('done'), t('done')]), 'ok', '2 of 2'); self.is_(check.tasks([t('done'), t('review', 'Phone check', 'All done!')]), 'fix', '1 task is in Review: Phone check'); self.is_(check.tasks([t('todo'), t('doing')]), 'fix', '2 tasks aren’t done yet'); self.is_(check.tasks([]), 'huh', 'no tasks'); self.is_(check.tasks(None), 'huh')


class Tests(Case):
    def test_no_command(self): self.is_(check.tests(self.p), 'huh', 'no test command')
    def test_never_run(self): run.save(self.p, 'test', 'true'); self.is_(check.tests(self.p), 'huh', 'haven’t run')
    def test_passed_and_then_changed(self):
        self.tried('echo "# pass 14"; echo "# fail 0"'); self.is_(check.tests(self.p), 'ok', '14 tests'); self.b.put(self.at, {'b.js': 'x\n'}); self.is_(check.tests(self.p), 'old', 'before'); self.tried('echo "# pass 14"'); self.is_(check.tests(self.p), 'ok', '1 file that isn’t committed')
    def test_failed(self): self.tried('exit 3'); self.is_(check.tests(self.p), 'fix', 'code 3')
    def test_no_tests_found(self): self.tried('echo "# pass 0"; echo "# fail 0"'); self.is_(check.tests(self.p), 'huh', 'no tests')
    def test_files_changed_during_the_test(self): self.tried('echo x >>a.js; echo "# pass 3"'); self.assertEqual(check.tests(self.p)['is'], 'huh')
    def test_no_git(self): p = self.b.root / 'plain'; p.mkdir(); self.p.folder = str(p); run.save(self.p, 'test', 'true'); self.is_(check.tests(self.p), 'huh')


class Secrets(Case):
    def test_from_never_to_fine_to_old(self):
        self.is_(check.secrets(self.p), 'huh', 'hasn’t looked'); check.search(self.p); self.is_(check.secrets(self.p), 'ok', 'all files and 1 commit'); self.git('branch', 'other'); self.is_(check.secrets(self.p), 'ok'); self.b.save(self.at, {'b.js': 'b\n'}); self.is_(check.secrets(self.p), 'old'); check.search(self.p); self.is_(check.secrets(self.p), 'ok', '2 commits'); self.b.put(self.at, {'c.js': 'c\n'}); self.is_(check.secrets(self.p), 'old')
    def test_found_marked_and_changed(self):
        self.b.save(self.at, {'k.js': f'\n{AWS}\n'}); check.search(self.p); c = self.is_(check.secrets(self.p), 'fix', '1 key found'); p = c['places'][0]; self.assertEqual((p['name'], p['file'], p['line'], p['now'], p['as']), ('AWS key', 'k.js', 2, True, None))
        self.assertNotIn(AWS, json.dumps([c, self.b.saved])); self.assertRaises(repo.Refused, check.mark, self.p, 'secrets', p['key'], 'nonsense'); self.assertRaises(repo.Refused, check.mark, self.p, 'secrets', 'nope', 'off'); check.mark(self.p, 'secrets', p['key'], 'off'); c = self.is_(check.secrets(self.p), 'you', 'turned off'); self.assertEqual(c['places'][0]['as'], 'off')
        check.mark(self.p, 'secrets', p['key'], None); self.is_(check.secrets(self.p), 'fix'); check.mark(self.p, 'secrets', p['key'], 'not-secret'); self.b.save(self.at, {'k.js': f'\n{AWS}\nmore\n'}); check.search(self.p); self.is_(check.secrets(self.p), 'fix')  # the file changed, so Koi asks again
    def test_old_commit_says_so(self): self.b.save(self.at, {'k.js': AWS}); self.b.save(self.at, {'k.js': 'x\n'}); check.search(self.p); self.is_(check.secrets(self.p), 'fix', 'in an old commit')
    def test_maybe(self):
        self.b.save(self.at, {'c.py': 'password = "hunter-9fK2xQ7vLm3Zp8"\n'}); check.search(self.p); c = self.is_(check.secrets(self.p), 'huh', '1 place to look at'); check.mark(self.p, 'secrets', c['places'][0]['key'], 'not-secret'); self.is_(check.secrets(self.p), 'you')
    def test_not_committed_has_no_id(self): self.b.put(self.at, {'k.js': AWS}); check.search(self.p); p = check.secrets(self.p)['places'][0]; self.assertIsNone(p['key']); self.assertNotIn(repo.run(['hash-object', 'k.js'], self.at).stdout.strip(), json.dumps(self.b.saved))
    def test_not_whole(self):
        with mock.patch.object(leaks, 'BIG', 100): self.b.save(self.at, {'big': 'x' * 200}); check.search(self.p); self.is_(check.secrets(self.p), 'huh', 'big')
    def test_no_git(self): p = self.b.root / 'plain'; p.mkdir(); self.p.folder = str(p); check.search(self.p); self.is_(check.secrets(self.p), 'huh', 'Git')


class Readme(Case):
    def see(self, words, name='README.md'): (self.at / 'README.md').unlink(missing_ok=True); words is not None and self.b.put(self.at, {name: words}); return check.readme(self.p)
    def test_steps(self):
        c = self.is_(check.readme(self.p), 'ok', '“How to run it”'); self.assertEqual(c['steps'], '```\npython3 shop.py\n```'); self.is_(self.see('Shop\n====\n\nGetting started\n---------------\n1. Do this\n2. And that\n'), 'ok', 'Getting started'); (self.at / 'README.md').unlink(); self.is_(self.see('# S\n### Installation\n    npm install\n', 'readme.markdown'), 'ok', 'Installation')
        self.is_(self.see('# Install\ntext only\n## With npm\n- npm i\n'), 'ok')
    def test_the_first_words_keep_their_list(self):
        (self.at / 'docs').mkdir(exist_ok=True); (self.at / 'docs/PLAN.md').write_text('# Shop\n\nA shop for\nplants.\n## Features\n- Search by\n  name\n- A cart\n\nMore.\n'); self.assertEqual(check.intro(self.p), 'A shop for plants.\n- Search by name\n- A cart')
    def test_without_steps(self):
        for words in ('# Shop\nHello\n', '# How to run it\nAsk me.\n', '# Shop\n```\n# install\n```\n', '# Install\nLater.\n# Other\n- a list\n', '# Brunch\n- eggs\n'):
            with self.subTest(words): self.is_(self.see(words), 'huh', 'no steps')
    def test_none(self): self.is_(self.see(None), 'fix', 'no README'); self.is_(self.see('  \n'), 'fix', 'empty')
    def test_a_link_is_not_read(self): (self.at / 'README.md').unlink(); (self.at / 'README.md').symlink_to(self.b.home / 'x'); self.is_(check.readme(self.p), 'fix')
    def test_you_decide_until_it_changes(self): self.see('# Shop\nHello\n'); check.mark(self.p, 'readme', None, 'fine'); self.is_(check.readme(self.p), 'you'); self.is_(self.see('# Shop\nHello you\n'), 'huh')


class Committed(Case):
    def test_all_and_open(self):
        self.is_(check.committed(self.p), 'ok', 'Nothing is left over'); self.b.put(self.at, {'b.js': 'b\n', 'a.js': 'x\n'}); c = self.is_(check.committed(self.p), 'fix', '2 files changed since the last commit'); self.assertEqual(c['do'], 'commit'); self.git('stash', '-u', '-q'); self.is_(check.committed(self.p), 'ok', '1 stash')
    def test_a_copy(self):
        mine = self.b.copy(self.at); names = {'worktree-koi-aaaaaa': 'Agent 1'}; self.is_(check.committed(self.p, names), 'ok'); self.b.put(mine, {'n.js': 'n\n'}); c = self.is_(check.committed(self.p, names), 'fix', 'Agent 1 has 1 changed file'); self.assertEqual(c['branch'], 'worktree-koi-aaaaaa'); self.b.save(mine, {}); self.is_(check.committed(self.p, names), 'fix', 'Agent 1', 'isn’t merged')
        self.git('merge', '-q', '--no-edit', 'worktree-koi-aaaaaa'); self.is_(check.committed(self.p, names), 'ok')
    def test_a_branch_without_its_copy(self): mine = self.b.copy(self.at); self.b.save(mine, {'n': 'n\n'}); self.git('worktree', 'remove', str(mine)); self.is_(check.committed(self.p), 'fix', 'koi-aaaaaa', 'isn’t merged')
    def test_half_a_merge(self): self.git('checkout', '-qb', 'x'); self.b.save(self.at, {'a.js': 'x\n'}); self.git('checkout', '-q', 'main'); self.b.save(self.at, {'a.js': 'y\n'}); self.b.git(self.at, 'merge', 'x', ok=False); self.is_(check.committed(self.p), 'fix', 'merge', 'isn’t finished')
    def test_a_lost_copy(self): mine = self.b.copy(self.at); mine.rename(self.b.root / 'away'); self.is_(check.committed(self.p), 'huh', 'can’t be found')
    def test_secret_file_that_git_would_take(self): self.b.put(self.at, {'.env': 'A=hunter\n'}); self.is_(check.committed(self.p), 'fix', '.env', '.gitignore')
    def test_no_git_and_no_commit(self):
        p = self.b.root / 'plain'; p.mkdir(); self.p.folder = str(p); c = self.is_(check.committed(self.p), 'fix', 'Git'); self.assertEqual(c['do'], 'git'); self.b.git(p, 'init', '-q'); self.is_(check.committed(self.p), 'fix', 'no commit')


class Messages(Case):
    def test_for_an_agent(self):
        self.b.save(self.at, {'k.js': f'{AWS}\n{GH}\n'}); check.search(self.p); title, text = check.message(self.p, 'secrets'); self.assertIn('k.js, line 1', text); self.assertNotIn(AWS, text); self.assertIn('Don’t repeat', text); self.tried('echo "FAIL: x"; exit 1'); title, text = check.message(self.p, 'tests'); self.assertIn('exit 1', text); self.assertIn('Don’t remove or weaken a test', text)
        title, text = check.message(self.p, 'readme'); self.assertIn('README', title + text); self.assertRaises(repo.Refused, check.message, self.p, 'tasks')


if __name__ == '__main__': unittest.main()

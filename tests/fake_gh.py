#!/usr/bin/env python3
"""Stands in for GitHub's gh in tests. Its GitHub is a folder ($GH_FAKE): signed-in, and repos/<owner>/<name> as bare projects. What it is asked is written to calls.
Files that change what it does: offline, slow-create (makes it, then never answers), no-create."""
import json, os, subprocess, sys, time
from pathlib import Path
root = Path(os.environ['GH_FAKE']); a = sys.argv[1:]; there = lambda n: (root / n).exists()
with open(root / 'calls', 'a') as f: f.write(json.dumps(a) + '\n')
def fail(text, code=1): print(text, file=sys.stderr); sys.exit(code)
if a[:2] == ['auth', 'status']:
    print('github.com\n  Logged in to github.com account harbor-kim\n  Token: gho_SECRETSECRETSECRET', file=sys.stderr); sys.exit(0 if there('signed-in') else 1)
if a[:2] == ['auth', 'git-credential']: print('username=x\npassword=gho_SECRETSECRETSECRET'); sys.exit()
if a[:2] == ['auth', 'login']: print('! First copy your one-time code: ABCD-1234'); sys.exit()
if there('offline') or not there('signed-in'): fail('error connecting to api.github.com gho_SECRETSECRETSECRET')
if a[:2] == ['api', 'user']: print('harbor-kim'); sys.exit()
if a[:2] == ['api', 'user/orgs']: print('pier-studio'); sys.exit()
if a[0] == 'pr':
    get = lambda k: a[a.index(k) + 1]; saved = root / 'pulls.json'; pulls = json.loads(saved.read_text()) if saved.exists() else []
    if a[1] == 'list': print(json.dumps([{'url': p['url'], 'headRefOid': p['head'], 'title': p['title']} for p in pulls if p['repo'] == get('--repo') and p['branch'] == get('--head')])); sys.exit()
    if a[1] == 'create':
        if there('no-pull'): fail('pull request create failed: GraphQL: You may not open pull requests here (createPullRequest)')
        head = subprocess.run(['git', 'rev-parse', get('--head')], cwd=root / 'repos' / f"{get('--repo')}.git", capture_output=True, text=True).stdout.strip()
        pulls.append({'repo': get('--repo'), 'base': get('--base'), 'branch': get('--head'), 'title': get('--title'), 'body': Path(get('--body-file')).read_text(), 'head': head, 'url': f"https://github.com/{get('--repo')}/pull/{len(pulls) + 1}"}); saved.write_text(json.dumps(pulls)); print(pulls[-1]['url']); sys.exit()
at = root / 'repos' / f'{a[2]}.git'
if a[:2] == ['repo', 'view'] and 'visibility' in a[a.index('--json') + 1]:
    if not at.exists(): fail(f"GraphQL: Could not resolve to a Repository with the name '{a[2]}'. (repository)")
    print(json.dumps({'visibility': 'PUBLIC' if there('public') else 'PRIVATE', 'isArchived': there('archived'), 'nameWithOwner': a[2], 'url': f'https://github.com/{a[2]}', 'defaultBranchRef': {'name': 'main'}})); sys.exit()
if a[:2] == ['repo', 'view']:
    if not at.exists(): fail(f"GraphQL: Could not resolve to a Repository with the name '{a[2]}'. (repository)")
    print('false' if subprocess.run(['git', 'rev-parse', '-q', '--verify', 'refs/heads/main'], cwd=at, capture_output=True).returncode == 0 else 'true'); sys.exit()
if a[:2] == ['repo', 'create']:
    if there('no-create'): fail('GraphQL: pier-studio does not let you do that (createRepository)')
    if at.exists(): fail('GraphQL: Name already exists on this account (createRepository)')
    subprocess.run(['git', 'init', '-q', '--bare', str(at)], check=True, stdout=subprocess.DEVNULL); (at / 'made-as').write_text(a[3])
    if there('slow-create'): time.sleep(60)
    print(f'https://github.com/{a[2]}'); sys.exit()
fail('unknown command')

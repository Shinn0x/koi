"""What a project is, for the starter of its rules: from the names in its top folder and a few small files such as package.json.
It says only what is there. It runs nothing, follows no links and never opens a file that can hold secrets."""
import itertools, json, os, re, stat
import repo

MOST, SIZE = 2000, 200_000
FOLDERS = {'app': 'the app', 'src': 'the code', 'lib': 'shared code', 'api': 'the API', 'backend': 'the back end', 'server': 'the server', 'frontend': 'the front end', 'client': 'the client', 'web': 'the web page', 'migrations': 'database changes', 'terraform': 'Terraform files', 'playbooks': 'Ansible playbooks', 'roles': 'Ansible roles', 'scripts': 'scripts', 'tests': 'the tests', 'test': 'the tests', 'spec': 'the tests', '__tests__': 'the tests', 'docs': 'the documents'}
WEB = (('next', 'a web app (Next.js)'), ('nuxt', 'a web app (Nuxt)'), ('@angular/core', 'a web app (Angular)'), ('svelte', 'a web app (Svelte)'), ('vue', 'a web app (Vue)'), ('electron', 'a desktop app (Electron)'), ('react', 'a web app (React)'), ('@nestjs/core', 'an API (NestJS)'), ('fastify', 'an API (Fastify)'), ('express', 'an API (Express)'))
PYTHON = (('fastapi', 'a Python API (FastAPI)'), ('django', 'a Python web app (Django)'), ('flask', 'a Python web app (Flask)'))
DOES = {'test': 'Run the tests', 'lint': 'Check the style', 'typecheck': 'Check the types', 'build': 'Build it', 'dev': 'Start it to try it', 'start': 'Start it'}
PACKAGE = re.compile(r'''(?m)^\s*([A-Za-z][\w.-]*)\s*(?=\[|[<>=~!;@]|$)|["']([A-Za-z][\w.-]*)\s*(?:\[[^\]"']*\])?\s*(?:[<>=~!;@][^"'\n]*)?["']''')
TARGET = re.compile(r'(?m)^(test|lint|typecheck|build|dev|start)\s*:(?!=)')


class Top:
    """The project's top folder, held open."""
    def __init__(self, folder):
        self.d = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW); self.files, self.folders = set(), set()
        with os.scandir(self.d) as found:
            for e in itertools.islice(found, MOST):
                if e.is_symlink() or repo.secret(e.name): continue
                (self.folders if e.is_dir(follow_symlinks=False) else self.files).add(e.name)

    def read(self, name):
        """A small normal file, or nothing."""
        if name not in self.files: return ''
        try: fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.d)
        except OSError: return ''
        with open(fd, 'rb') as f:
            st = os.fstat(fd); return f.read(SIZE).decode('utf-8', 'replace') if stat.S_ISREG(st.st_mode) and st.st_size <= SIZE else ''

    def has(self, folder, name):
        """Whether a file is in a folder of the project."""
        if folder not in self.folders: return False
        try: return stat.S_ISREG(os.stat(f'{folder}/{name}', dir_fd=self.d, follow_symlinks=False).st_mode)
        except OSError: return False


def javascript(top, run):
    if 'package.json' not in top.files: return None
    try: d = json.loads(top.read('package.json'))
    except (ValueError, RecursionError): d = None
    part = lambda k: v if isinstance(v := (d or {}).get(k) if isinstance(d, dict) else None, dict) else {}
    uses = {**part('dependencies'), **part('devDependencies')}; tool = next((t for f, t in (('pnpm-lock.yaml', 'pnpm'), ('yarn.lock', 'yarn'), ('bun.lock', 'bun'), ('bun.lockb', 'bun')) if f in top.files), 'npm')
    for name, line in part('scripts').items():
        if name in DOES and isinstance(line, str) and line.strip() and 'no test specified' not in line: run.setdefault(name, f'{tool} {name}' if name in ('test', 'start') and tool != 'bun' else f'{tool} run {name}')
    return next((what for k, what in WEB if k in uses), 'a TypeScript project' if 'tsconfig.json' in top.files else 'a JavaScript project')


def python(top, run):
    told = [f for f in ('pyproject.toml', 'requirements.txt', 'requirements-dev.txt', 'setup.py', 'setup.cfg', 'Pipfile') if f in top.files]
    if not told and 'manage.py' not in top.files: return None
    text = re.sub(r'(?m)(^|\s)#.*$', '', '\n'.join(map(top.read, told))); uses = {(a or b).lower() for a, b in PACKAGE.findall(text)}; first = next((t for f, t in (('uv.lock', 'uv run '), ('poetry.lock', 'poetry run '), ('Pipfile.lock', 'pipenv run ')) if f in top.files), '')
    if 'pytest' in uses or '[tool.pytest' in text or top.files & {'pytest.ini', 'conftest.py'} or top.has('tests', 'conftest.py'): run.setdefault('test', first + 'pytest')
    elif 'manage.py' in top.files: run.setdefault('test', first + 'python manage.py test')
    if 'manage.py' in top.files: run.setdefault('dev', first + 'python manage.py runserver')
    if 'ruff' in uses or '[tool.ruff' in text or 'ruff.toml' in top.files: run.setdefault('lint', first + 'ruff check')
    return next((what for k, what in PYTHON if k in uses), 'a Python project')


def others(top, run):
    """Tools that always come with the same commands."""
    out = []; there = lambda *names: top.files & set(names)
    def tool(what, **does): out.append(what); [run.setdefault(k, v) for k, v in does.items()]
    if there('go.mod'): tool('a Go project', test='go test ./...', build='go build ./...')
    if there('Cargo.toml'): tool('a Rust project', test='cargo test', build='cargo build')
    if there('pom.xml'): m = './mvnw' if there('mvnw') else 'mvn'; tool('a Java project (Maven)', test=f'{m} test')
    elif there('build.gradle', 'build.gradle.kts') and there('gradlew'): tool('a Java project (Gradle)', test='./gradlew test', build='./gradlew build')
    if any(f.endswith('.tf') for f in top.files) or 'terraform' in top.folders: out.append('infrastructure with Terraform')
    if there('ansible.cfg') or 'playbooks' in top.folders: out.append('servers set up with Ansible')
    return out


def facts(folder):
    """{'what': 'a Python API (FastAPI)' or '', 'commands': [{'does', 'run'}], 'folders': [{'name', 'is'}]}"""
    try: top = Top(folder)
    except OSError: return {'what': '', 'commands': [], 'folders': []}
    try:
        run = {}; what = [w for w in (python(top, run), javascript(top, run), *others(top, run)) if w] or (['a website'] if 'index.html' in top.files else [])
        for target in TARGET.findall(top.read('Makefile')): run.setdefault(target, f'make {target}')
        code = {n: 'Python code' for n in sorted(top.folders) if re.fullmatch(r'[A-Za-z]\w*', n) and n not in FOLDERS and top.has(n, '__init__.py')}
        return {'what': ' and '.join(what[:2]), 'commands': [{'does': DOES[k], 'run': run[k]} for k in DOES if k in run], 'folders': [{'name': n, 'is': i} for n, i in (*list(code.items())[:4], *((n, i) for n, i in FOLDERS.items() if n in top.folders))][:8]}
    finally: os.close(top.d)

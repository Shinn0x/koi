import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import starter


class Starter(unittest.TestCase):
    """What Koi says about a project when it has no rules yet."""
    def setUp(self): t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.at = Path(t.name) / 'shop'; self.at.mkdir()
    def put(self, **files):
        for name, text in files.items(): p = self.at / name.replace('__', '/').replace('_dot_', '.'); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
    def look(self): f = starter.facts(self.at); return f['what'], {c['does']: c['run'] for c in f['commands']}, [x['name'] for x in f['folders']]
    def test_an_empty_folder(self): self.assertEqual(self.look(), ('', {}, [])); self.assertEqual(starter.facts(self.at / 'none')['what'], '')
    def test_a_python_api(self):
        self.put(requirements_dot_txt='# flask was here\nfastapi[standard]>=0.110\nuvicorn\npytest==8\n', app__main_dot_py='x', tests__test_a_dot_py='x', migrations__a='x')
        self.assertEqual(self.look(), ('a Python API (FastAPI)', {'Run the tests': 'pytest'}, ['app', 'migrations', 'tests']))
    def test_pyproject(self):
        self.put(pyproject_dot_toml='[project]\nname = "pytest-shop"\ndependencies = [\n  "flask>=3",\n]\n[tool.ruff]\nline-length = 200\n', uv_dot_lock=''); (self.at / 'shop').mkdir(); (self.at / 'shop/__init__.py').touch(); self.assertEqual(self.look(), ('a Python web app (Flask)', {'Check the style': 'uv run ruff check'}, ['shop']))
        self.put(tests__conftest_dot_py=''); self.assertEqual(self.look()[1]['Run the tests'], 'uv run pytest')
    def test_tests_without_a_known_command(self): self.put(setup_dot_py='', tests__test_a_dot_py=''); self.assertEqual(self.look(), ('a Python project', {}, ['tests']))
    def test_django(self): self.put(manage_dot_py='', requirements_dot_txt='Django\n'); self.assertEqual(self.look()[:2], ('a Python web app (Django)', {'Run the tests': 'python manage.py test', 'Start it to try it': 'python manage.py runserver'}))
    def test_javascript(self):
        self.put(package_dot_json=json.dumps({'scripts': {'test': 'vitest', 'dev': 'vite', 'evil`rm': 'x', 'lint': ''}, 'dependencies': {'react': '1'}})); self.assertEqual(self.look()[:2], ('a web app (React)', {'Run the tests': 'npm test', 'Start it to try it': 'npm run dev'}))
        self.put(pnpm_dash='', package_dot_json=json.dumps({'scripts': {'test': 'echo "Error: no test specified" && exit 1', 'build': 'x'}})); (self.at / 'pnpm-lock.yaml').touch(); self.assertEqual(self.look()[:2], ('a JavaScript project', {'Build it': 'pnpm run build'}))
    def test_broken_files(self):
        for text in ('{', '[]', '{"scripts": 5, "dependencies": ["react"]}', '{"scripts": {"test": 5}}', '[' * 100000): self.put(package_dot_json=text); self.assertEqual(self.look()[:2], ('a JavaScript project', {}))
        self.put(package_dot_json=' ' * 200_001); self.assertEqual(self.look()[1], {}); (self.at / 'package.json').unlink(); os.mkfifo(self.at / 'package.json'); self.assertEqual(self.look()[1], {})
    def test_go_rust_make_and_two_at_once(self):
        self.put(go_dot_mod='', Makefile='test: x\n\tgo test\nlint:\n\tx\nbuild := 5\n'); self.assertEqual(self.look()[:2], ('a Go project', {'Run the tests': 'go test ./...', 'Check the style': 'make lint', 'Build it': 'go build ./...'})); self.put(package_dot_json='{"dependencies": {"vue": "3"}}'); self.assertEqual(self.look()[0], 'a web app (Vue) and a Go project')
    def test_links_and_secrets_are_left_alone(self):
        out = self.at.parent / 'other'; out.mkdir(); (out / 'package.json').write_text('{"scripts": {"test": "x"}}'); (self.at / 'package.json').symlink_to(out / 'package.json'); (self.at / 'src').symlink_to(out); self.put(_dot_env='A=1', secrets__a=''); self.assertEqual(self.look(), ('', {}, []))
        opened = []; real = os.open
        with mock.patch.object(starter.os, 'open', lambda p, *a, **k: opened.append(str(p)) or real(p, *a, **k)): self.put(package_dot_txt=''); starter.facts(self.at)
        self.assertEqual(opened, [str(self.at)])

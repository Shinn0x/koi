"""Suggestions for the message box: commands after / and files after @. Only names and first lines, never what is in a file."""
import os, re, time
from pathlib import Path
from asks import SECRET
from refused import Refused

MOST, LOOKED, KEPT = 50, 20000, 10
# Claude Code's own commands that make sense from the page. The last part is True when it opens a screen of its own in the terminal.
OWN = (
    ('clear', 'Start again with an empty conversation', False), ('compact', 'Make the conversation shorter to free up space', False), ('context', 'Show what fills the conversation', False),
    ('init', 'Write a CLAUDE.md for this project', False), ('code-review', 'Look for bugs in the changes', False), ('security-review', 'Look for security problems in the changes', False), ('simplify', 'Make the changed code simpler', False),
    ('verify', 'Run the project and check that a change works', False), ('run', 'Start the project and try it', False), ('debug', 'Find out what goes wrong in this session', False), ('batch', 'Make a large change in many parts at once', False),
    ('loop', 'Repeat a message again and again', False), ('goal', 'Keep working until a goal is reached', False), ('deep-research', 'Search the web and write a report with sources', False), ('recap', 'Say in one line what happened so far', False),
    ('rename', 'Give this conversation a name', False), ('btw', 'Ask something on the side', True), ('add-dir', 'Let it use one more folder', False), ('reload-skills', 'Read the skills again after a change', False),
    ('config', 'Open the settings', True), ('model', 'Choose another model', True), ('effort', 'Choose how much it thinks', True), ('permissions', 'See and change what it may do', True), ('memory', 'See and change what it remembers', True),
    ('mcp', 'See the connected tools', True), ('plugin', 'See and add plugins', True), ('hooks', 'See the hooks', True), ('skills', 'See the skills', True), ('tasks', 'See what runs in the background', True), ('diff', 'See the changed files', True),
    ('rewind', 'Go back to an earlier point', True), ('usage', 'See how much you have used', True), ('status', 'See the version, model and account', True), ('doctor', 'Check that Claude Code is set up well', False), ('help', 'See all commands', True))
SKIP = {'node_modules', '__pycache__', 'venv', 'site-packages', 'bower_components'}


def about(path):
    """The description of a command or a skill, or its first line. None when it isn't for you to use."""
    real = os.path.realpath(path)
    if SECRET.search(real) or not real.endswith('.md') or not os.path.isfile(real): return None
    try:
        with open(real, encoding='utf-8', errors='replace') as f: text = f.read(16384)
    except OSError: return None
    top = re.match(r'---\s*\n(.*?)\n---\s*(?:\n|$)', text, re.S); facts = top[1] if top else ''
    if re.search(r'^user-invocable:\s*[\'"]?(false|no|off)\b', facts, re.M | re.I): return None
    said = re.search(r'^description:[ \t]*(?:[>|][+-]?[ \t]*\n[ \t]+)?(.+)$', facts, re.M); line = said[1] if said else next((l for l in text[top.end() if top else 0:].splitlines() if l.strip()), '')
    return ' '.join(line.strip().strip('#\'"').split())[:200]


def commands(folder, home):
    """[(name, about, screen)]: the project's, yours, and Claude Code's own. The first one with a name wins."""
    out = {}
    for base in (Path(folder) / '.claude', Path(home)):
        found = [(p.parent.name, p) for p in sorted((base / 'skills').glob('*/SKILL.md'))[:500]] + [(':'.join(p.relative_to(base / 'commands').with_suffix('').parts), p) for p in sorted((base / 'commands').rglob('*.md'))[:500]]
        for name, p in found:
            if re.fullmatch(r'[\w][\w:. -]{0,80}', name) and ' ' not in name and name not in out and (line := about(p)) is not None: out[name] = (name, line, False)
    for one in OWN: out.setdefault(one[0], one)
    return list(out.values())


def files(folder):
    """Names inside a project, near ones first, without hidden files, keys and what other programs fill."""
    out, level, seen = [], [''], 0
    while level and seen < LOOKED:
        deeper = []
        for at in level:
            try: here = sorted(os.scandir(os.path.join(folder, at)), key=lambda e: e.name.casefold())
            except OSError: continue
            for e in here:
                seen += 1
                if seen > LOOKED: return out
                name = at + e.name
                if e.name.startswith('.') or e.name in SKIP or SECRET.search('/' + name) or not name.isprintable() or '"' in name: continue
                if e.is_dir(follow_symlinks=False): deeper.append(name + '/'); out.append(name + '/')
                elif e.is_file(follow_symlinks=False): out.append(name)
        level = deeper
    return out


def rank(name, text):
    """Smaller is better. None when it doesn't fit."""
    name, text = name.casefold(), text.casefold(); last = name.rstrip('/').rpartition('/')[2]
    if name.startswith(text): return 0
    if last.startswith(text): return 1
    if text in last: return 2
    return 3 if text in name else None


def best(all, text, name=lambda x: x): return sorted((x for x in all if rank(name(x), text) is not None), key=lambda x: rank(name(x), text))[:MOST]


class Complete:
    def set_names(self): self.names_kept = {}

    def known_names(self, kind, folder):
        """The page asks after every letter, so a list is good for a few seconds."""
        now = time.monotonic(); at, have = self.names_kept.get((kind, folder), (0, None))
        if have is None or now - at > KEPT: have = commands(folder, self.home) if kind == 'command' else files(folder); self.names_kept = {**{k: v for k, v in self.names_kept.items() if now - v[0] < KEPT}, (kind, folder): (now, have)}
        return have

    def complete(self, agent_id, kind, text):
        if kind not in ('command', 'file'): raise Refused(400, 'Koi can complete commands and files.')
        a, _ = self.find(agent_id); text = text[:300] if isinstance(text, str) else ''; folder = (a['copy'] or {}).get('path') or a['folder']
        if kind == 'command': return {'found': [{'name': '/' + n, 'about': line, 'insert': f'/{n} ', 'screen': own} for n, line, own in best(self.known_names('command', folder), text.lstrip('/'), lambda c: c[0])]}
        return {'found': [{'name': n, 'about': '', 'insert': (f'@"{n}"' if re.search(r'\s', n) else f'@{n}') + ' ', 'screen': False} for n in best(self.known_names('file', folder), text.lstrip('@').strip('"'))]}

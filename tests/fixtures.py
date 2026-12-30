"""Small stand-ins for the files Claude Code writes."""
import itertools, json, os, tempfile, time
from pathlib import Path

ids = itertools.count(1)
stamp = lambda ago=0: time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(time.time() - ago))

def you(text, **more): return {'type': 'user', 'uuid': f'u{next(ids)}', 'timestamp': stamp(), 'origin': {'kind': 'human'}, 'message': {'role': 'user', 'content': text}, **more}
def bot(text, stop='end_turn', **more): return {'type': 'assistant', 'uuid': f'u{next(ids)}', 'timestamp': stamp(), 'message': {'role': 'assistant', 'stop_reason': stop, 'content': [{'type': 'text', 'text': text}]}, **more}
def tool(name, tool_id=None, **args): return {'type': 'assistant', 'uuid': f'u{next(ids)}', 'timestamp': stamp(), 'message': {'role': 'assistant', 'stop_reason': 'tool_use', 'content': [{'type': 'tool_use', 'id': tool_id or f't{next(ids)}', 'name': name, 'input': args}]}}
def result(data, tool_id='t0'): return {'type': 'user', 'uuid': f'u{next(ids)}', 'timestamp': stamp(), 'toolUseResult': data, 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': tool_id, 'content': 'ok'}]}}
def made(path): return result({'type': 'create', 'filePath': str(path), 'content': 'x', 'originalFile': None})

class Home:
    """A temporary ~/.claude with one project folder beside it."""
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory(); root = Path(self.tmp.name); self.home = root / 'claude'; self.work = root / 'work'; self.work.mkdir(); (self.home / 'sessions').mkdir(parents=True)
    def close(self): self.tmp.cleanup()
    def session(self, pid=None, status='busy', sid='s1', **more):
        pid = pid or os.getpid(); info = {'pid': pid, 'sessionId': sid, 'cwd': str(self.work), 'startedAt': int(time.time() * 1000) - 60000, 'name': 'demo', 'status': status, 'statusUpdatedAt': int(time.time() * 1000), 'kind': 'interactive', **more}
        (self.home / 'sessions' / f'{pid}.json').write_text(json.dumps(info)); return info
    def folder(self): p = self.home / 'projects' / 'any-slug'; p.mkdir(parents=True, exist_ok=True); return p
    def write(self, *rows, sid='s1', sub=None, raw=''):
        p = self.folder() / f'{sid}.jsonl' if not sub else self.folder() / sid / 'subagents' / f'agent-{sub}.jsonl'
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, 'a') as f: f.write(''.join(json.dumps(r) + '\n' for r in rows) + raw)
        return p
    def meta(self, sub, sid='s1', **more):
        p = self.folder() / sid / 'subagents' / f'agent-{sub}.meta.json'; p.parent.mkdir(parents=True, exist_ok=True); (self.folder() / f'{sid}.jsonl').touch(); p.write_text(json.dumps({'agentType': 'general-purpose', 'description': 'Helper', 'toolUseId': f'tool-{sub}', **more}))

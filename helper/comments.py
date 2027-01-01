"""Your comments on lines of code: the message that carries them, the agent's answers, and where a line is now after the file changed."""
import json, re, secrets, time
import repo, review
from repo import Refused

MOST, LONG, AROUND = 100, 4000, 3  # comments in one message, letters in one, lines kept around each
TAG = r'koi-[0-9a-f]{4,8}'
LINE = re.compile(rf'\s{{0,3}}(?:[-*+]\s+|\d+[.)]\s+|#{{1,6}}\s+)?[*_`]{{0,3}}\[?({TAG})(?![\w-])\]?[*_`]{{0,3}}[:.,]?[*_`]{{0,3}}\s*(.*)')  # a list sign or bold letters may stand before the tag, a quote sign may not
FENCE = re.compile(r'\s{0,3}(```+|~~~+)')
flat = lambda words: re.sub(r'\s+', ' ', re.sub(r'[\x00-\x1f\x7f]', ' ', words)).strip()


# ---------------------------------------------------------------- asking
def head(c):
    """Where a comment belongs, in words."""
    if c.get('line') is None: return f'{flat(c["path"])}:'
    code = flat(c['text']); return f'{flat(c["path"])}, {"the removed line" if c["side"] == "old" else "line"} {c["line"]}: {code[:200]}{"…" if len(code) > 200 else ""}'


def message(comments):
    n = len(comments); top = f'Please change {"this one thing" if n == 1 else f"these {n} things"}. Don’t commit.\nAnswer {"it" if n == 1 else "each one"} on a new line that starts with its tag.'
    return '\n\n'.join([top, *(f'[{c["tag"]}] {head(c)}\n{c["said"]}' for c in comments)])


def prepare(project, agent, state, comments):
    """Checks your comments against the files you saw. Gives (the message for the agent, the comments to hand to sent()). It changes nothing yet.
    A comment is {path, side: 'new' or 'old', line: a number or None for the whole file, said}. The words of the line come from the file itself."""
    if not isinstance(comments, list) or not comments: raise Refused(400, 'Write a comment first.')
    if len(comments) > MOST: raise Refused(400, f'That is too much for one message. Send at most {MOST} comments at a time.')
    if review.state(project, agent) != state: raise Refused(409, 'The files changed while you were writing. Your comments are still here. Look at the new version first.', why='changed')
    files, used, out = {}, {c['tag'] for c in kept(project, agent)}, []
    for c in comments:
        said = c.get('said') if isinstance(c, dict) else None; path, side, line = (c.get(k) for k in ('path', 'side', 'line')) if isinstance(c, dict) else (None, None, None); side = side or 'new'
        if not isinstance(said, str) or not said.strip(): raise Refused(400, 'One of your comments is empty.')
        if len(said) > LONG: raise Refused(400, f'One of your comments is too long. {LONG} letters is the most.')
        if not isinstance(path, str) or side not in ('new', 'old') or not (line is None or type(line) is int): raise Refused(400, 'Koi doesn’t know which line this comment belongs to.')
        if path not in files: files[path] = review.file(project, agent, state, path, long=True)
        f = files[path]; lines = [r[3] for r in f['rows'] or () if r[2 if side == 'new' else 1] is not None]
        if f['kind'] == 'secret' and line is not None or line is not None and not 1 <= line <= len(lines): raise Refused(400, 'Koi doesn’t know which line this comment belongs to.')
        tag = next(t for t in iter(lambda: f'koi-{secrets.token_hex(2 if len(used) < 1000 else 4)}', None) if t not in used); used.add(tag); at = (line or 0) - 1
        out.append({'id': secrets.token_hex(6), 'tag': tag, 'path': path, 'side': side, 'line': line, 'text': lines[at][:2000] if line else '', 'before': [l[:500] for l in lines[max(0, at - AROUND):at]] if line else [], 'after': [l[:500] for l in lines[at + 1:at + 1 + AROUND]] if line else [], 'said': said.strip(), 'state': state})
    return message(out), out


def kept(project, agent): return review.earlier(project, agent).get('comments', [])
def sent(project, agent, comments):
    """After the message went out: keeps the comments, and remembers this state for Since my review."""
    now = int(time.time() * 1000); state = comments[0]['state']
    review.note(project, agent, lambda mine: mine.update({'is': 'asked', 'state': state, 'at': now, 'comments': [*mine.get('comments', []), *({**c, 'at': now} for c in comments)][-5 * MOST:]}))


# ---------------------------------------------------------------- answers
def spoken(row):
    """(who, words) of one row of a transcript: 'you' for a person's message, 'agent' for the agent's own text. Everything else, such as tools, files, sub-agents and errors, is None."""
    if not isinstance(row, dict) or row.get('isSidechain') or row.get('isMeta') or row.get('isApiErrorMessage'): return None, ''
    m = row.get('message') if isinstance(row.get('message'), dict) else {}; content = m.get('content'); origin = (row.get('origin') or {}).get('kind')
    if row.get('type') == 'assistant' and isinstance(content, list): return 'agent', '\n'.join(str(b.get('text', '')) for b in content if isinstance(b, dict) and b.get('type') == 'text')
    if row.get('type') == 'user' and origin in (None, 'human'):
        if isinstance(content, list): content = '' if any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in content) else '\n'.join(str(b.get('text', '')) for b in content if isinstance(b, dict) and b.get('type') == 'text')
        return 'you', content if isinstance(content, str) else ''
    a = row.get('attachment') if row.get('type') == 'attachment' and isinstance(row.get('attachment'), dict) else {}
    if a.get('type') == 'queued_command' and (a.get('origin') or {}).get('kind') == 'human' and isinstance(a.get('prompt'), str): return 'you', a['prompt']  # sent while it was busy
    return None, ''


def replies(words, heads):
    """{tag: answer} in one text of the agent. heads: {tag: what the message said behind it}. A tag inside a code block doesn't count."""
    found, tag, lines, fence, first = {}, None, [], None, False
    def close():
        answer = '\n'.join(lines).strip()
        if tag and answer: found[tag] = answer
    for line in words.split('\n'):
        mark = FENCE.match(line); m = LINE.fullmatch(line) if not fence else None
        if m:
            close(); tag = m[1] if m[1] in heads else None; rest = m[2]; lines = [] if not rest or flat(rest) in (heads.get(m[1]), heads.get(m[1], '').partition(': ')[0]) else [rest]; first = not lines; continue  # some agents repeat the question first
        if mark and not fence: fence = mark[1]
        elif mark and mark[1].startswith(fence) and not line.strip().strip(fence[0]): fence = None
        if tag and not fence and not line.strip():
            if not ''.join(lines).strip() and first: continue
            close(); tag, lines = None, []; continue  # the answer ends with its paragraph, and what comes then is for all
        if tag: lines.append(line); first = False
    close(); return found


def answers(comments, rows):
    """Adds to each comment: arrived, whether its message is in the transcript, over, whether the agent finished a turn after it, and answer, its own words or None.
    An answer counts only when it is the agent's own text, comes after this message, and starts a line with a tag from this message. rows: the transcript, oldest first."""
    heads = {c['tag']: flat(head(c)) for c in comments}; arrived, over, found = set(), set(), {}
    for row in rows:
        who, words = spoken(row)
        if who == 'you': arrived |= {t for t in heads if re.search(rf'^\[{t}\] ', words, re.M)}
        elif who == 'agent':
            found.update(replies(words, {t: heads[t] for t in arrived}))
            if (row.get('message') or {}).get('stop_reason') == 'end_turn': over |= arrived
    return [{**c, 'arrived': c['tag'] in arrived, 'over': c['tag'] in over, 'answer': found.get(c['tag'])} for c in comments]


# ---------------------------------------------------------------- where a line is now
def move(line, hunks):
    """A line of the old version in the new one: ('same', its number), ('changed', the line in its place) or ('gone', the nearest place). hunks: [(old line, how many, new line, how many)] in order."""
    shift = 0
    for old, n, new, m in hunks:
        if n and line < old or not n and line <= old: break
        if n and line < old + n: return ('changed', new + min(line - old, m - 1)) if m else ('gone', max(1, new))
        shift = new + (m or 1) - old - (n or 1)  # without lines, git names the one before
    return 'same', line + shift


def follow(project, agent, comments, state):
    """Adds now to each comment: {is: same | changed | gone | unknown, path, line}. unknown: Koi doesn't have the version you commented on any more."""
    l = review.recall(project, agent, state); out, known, places = [], {}, {}; env = l.box.env(l.r.objects)
    for c in comments:
        if c['state'] not in known: known[c['state']] = l.snap if c['state'] == state else review.load(l.r, l.box, c['state'])
        then = known[c['state']]
        if not then: out.append({**c, 'now': {'is': 'unknown', 'path': c['path'], 'line': c['line']}}); continue
        key = c['state'], c['path'], c['side']
        if key not in places:
            a, b = (then.tree, l.snap.tree) if c['side'] == 'new' else (then.base, l.snap.base); path = c['path']
            if c['side'] == 'old': path = next((x['was'] or path for x in review.compare(l.r, l.box, then.base, then.tree) if x['path'] == path), path)
            x = next((x for x in review.raw(l.r, env, a, b) if (x['was'] or x['path']) == path), None) if a != b else None
            places[key] = (path if not x or c['side'] == 'old' else x['path'], None if x and x['is'] == 'gone' else [] if not x or x['old'] == x['new'] else review.hunks(l, a, b, [x['was'], x['path']]))
        path, hunks = places[key]; how, line = ('gone', None) if hunks is None else ('same' if not hunks else 'changed', None) if c['line'] is None else move(c['line'], hunks)
        out.append({**c, 'now': {'is': how, 'path': c['path'] if c['side'] == 'old' else path, 'line': line}})
    return out


def conversation(project, agent, state, rows):
    """Everything the page shows under the lines: your sent comments, each with its answer and its place in this state."""
    return follow(project, agent, answers(kept(project, agent), rows), state)

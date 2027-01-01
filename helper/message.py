"""What you wrote, read from a row of Claude Code's transcript. It doesn't save a message the way you wrote it: a picture leaves a mark like [Image #1], a long text gets a wrapper, and a command becomes tags.
Looked up in real rows of version 2.1.358. tests/test_message.py has copies of them."""
import base64, binascii, datetime, os, re

KINDS = ((b'\x89PNG\r\n\x1a\n', 'png'), (b'\xff\xd8\xff', 'jpg'), (b'GIF87a', 'gif'), (b'GIF89a', 'gif'))
PASTED = re.compile(r'\n{0,2}<pasted_content id="([^"<>\n]{1,40})">\n(.*?)\n</pasted_content id="\1">\n?', re.S)
MARK, SOURCE = re.compile(r'\s*\[Image #(\d+)\]'), re.compile(r'^\[Image: source: (.+)\]$')
MACHINE = re.compile(r'\s*<(command-|local-command|bash-|task-notification|system-reminder)')
NAME, ARGS, UNKNOWN = re.compile(r'<command-name>\s*(\S+?)\s*</command-name>'), re.compile(r'<command-args>(.*?)</command-args>', re.S), re.compile(r'^Unknown command: (/\S+)')

tight = lambda text: re.sub(r'\s+', '', text)


SIGNS = re.compile('[\x00-\x08\x0b-\x1f\x7f-\x9f]')


def no_signs(text):
    """Without the characters that a terminal takes as orders. Pasted text could hold one that ends the paste, and the rest would count as keys."""
    return SIGNS.sub('', text.replace('\r\n', '\n').replace('\r', '\n'))


def kind_of_picture(data):
    """From the first bytes, because a name can say anything."""
    return 'webp' if data[:4] == b'RIFF' and data[8:12] == b'WEBP' else next((kind for start, kind in KINDS if data.startswith(start)), None)


def when(row):
    try: return datetime.datetime.fromisoformat(str(row.get('timestamp')).replace('Z', '+00:00')).timestamp()
    except ValueError: return None


def plain(text, ids=(), many=0):
    """Your text without what Claude Code added. ids are the numbers of the real pictures, so a mark that you typed yourself stays. A row from before there were ids says only how many."""
    left = set(ids); text = PASTED.sub(lambda m: ('\n' if m.start() else '') + m[2], text); more = many - len(left)
    while (m := MARK.match(text)) and (int(m[1]) in left or more > 0):
        if int(m[1]) in left: left.discard(int(m[1]))
        else: more -= 1
        text = text[m.end():]
    while left and (m := re.search(r'\s*\[Image #(\d+)\]\s*$', text)) and int(m[1]) in left: left.discard(int(m[1])); text = text[:m.start()]
    return text.strip()


def pictures_in(content): return [b for b in content if isinstance(b, dict) and b.get('type') == 'image'] if isinstance(content, list) else []


def content_of(row):
    a = row.get('attachment'); return a.get('prompt') if isinstance(a, dict) else (row.get('message') or {}).get('content')


def read(row):
    """{'text', 'raw', 'pictures': how many, 'command', 'at'}, or None when the row isn't something you said."""
    kind, origin, at, ids = row.get('type'), (row.get('origin') or {}).get('kind'), when(row), row.get('imagePasteIds'); content = content_of(row)
    if row.get('isMeta') or row.get('isCompactSummary'): return None
    if kind == 'system':
        said = row.get('content'); lost = UNKNOWN.match(said) if isinstance(said, str) else None
        if lost: return {'text': lost[1], 'raw': lost[1], 'pictures': 0, 'command': True, 'at': at, 'unknown': True}
        return command(said, at) if row.get('subtype') == 'local_command' and isinstance(said, str) else None
    if kind == 'attachment':  # sent while it worked
        a = row.get('attachment') or {}; origin = (a.get('origin') or {}).get('kind'); at, ids = when(a) or at, a.get('imagePasteIds')
        if a.get('type') != 'queued_command' or origin != 'human': return None
    elif kind != 'user' or origin not in (None, 'human'): return None
    if isinstance(content, list) and any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in content): return None  # what a tool gave back, not you
    many = len(pictures_in(content)); raw = '\n'.join(str(b.get('text', '')) for b in content if isinstance(b, dict) and b.get('type') == 'text') if isinstance(content, list) else content
    if not isinstance(raw, str) or not raw.strip() and not many: return None
    if MACHINE.match(raw): return command(raw, at)
    ids = [i for i in ids if isinstance(i, int)] if isinstance(ids, list) else []; text = plain(raw, ids, many)
    if origin is None and raw.lstrip().startswith('<') and not PASTED.match(raw): return None  # older rows don't say who wrote them
    return {'text': text, 'raw': raw, 'pictures': max(many, len(ids)), 'command': False, 'at': at}


def command(text, at):
    name, args = NAME.search(text), ARGS.search(text)
    if not name: return None
    text = f"/{name[1].lstrip('/')} {args[1] if args else ''}".strip(); return {'text': text, 'raw': text, 'pictures': 0, 'command': True, 'at': at}


def sources(row):
    """The row behind a message with pictures names their files. Those from Koi have a name that is there only once."""
    content = (row.get('message') or {}).get('content') if row.get('isMeta') and row.get('turnCompanion') else None
    return [os.path.basename(m[1]) for b in content if isinstance(b, dict) and (m := SOURCE.match(str(b.get('text', ''))))] if isinstance(content, list) else []


def picture(row, n, most):
    """(the bytes, the kind) of the picture with that number in a row, or None."""
    all = pictures_in(content_of(row)); source = all[n].get('source') if n < len(all) else None; data = source.get('data') if isinstance(source, dict) else None
    if not isinstance(data, str) or len(data) > most * 4 // 3 + 4: return None
    try: data = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError): return None
    kind = kind_of_picture(data); return (data, kind) if kind and len(data) <= most else None

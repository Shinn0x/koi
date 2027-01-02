"""The steps of a lesson. An agent that teaches keeps them in LEARNING.md in the project folder, as a list with boxes. Koi only reads that file."""
import os, re, stat

NAME, BIG, MOST = 'LEARNING.md', 256 * 1024, 40
STEP, seen = re.compile(r'[-*+] \[([ xX])\]\s+(\S.*)'), {}


def steps(text):
    """[{title, done}]: only boxes at the start of a line. Smaller ones inside a step, and examples in code, are not steps."""
    out, code = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(('```', '~~~')): code = not code; continue
        if code or not (m := STEP.fullmatch(line.rstrip())): continue
        title = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', m[2]); title = re.sub(r'[*`]+|(?<!\w)_+|_+(?!\w)', '', title); title = re.sub(r'^(?:step\s*)?\d+\s*[.):–—-]\s*', '', title, flags=re.I); title = ''.join(c for c in title if c.isprintable()).strip()
        if title: out.append({'title': title[:120], 'done': m[1] != ' '})
    return out[:MOST]


def read(folder):
    """The steps, or None when there is no lesson plan yet. A file that didn't change is not read again."""
    path = os.path.join(folder, NAME)
    try: fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError: seen.pop(path, None); return None
    s = os.fstat(fd); key = (s.st_ino, s.st_mtime_ns, s.st_size)
    if not stat.S_ISREG(s.st_mode) or s.st_size > BIG: os.close(fd); return None
    with open(fd, 'rb') as f:
        if seen.get(path, (None,))[0] != key:
            if len(seen) > 200: seen.clear()
            seen[path] = (key, steps(f.read(BIG).decode('utf-8', 'replace')) or None)
    return seen[path][1]

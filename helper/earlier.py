"""Going back in a long chat. Koi keeps only the newest lines of every conversation. Older ones are read from its file when the page asks, a few of your messages at a time."""
import json, os

# BLOCK: how much is read first, then twice as much each time. MOST: where one request ends, also without enough messages of yours
# ASKED: at least so many of your messages each time. LINES: more of them, as long as it stays below this
BLOCK, MOST, ASKED, LINES = 2 * 1024 * 1024, 64 * 1024 * 1024, 4, 200


def rows(f, start, end, whole):
    """The complete lines between two places: [(where it begins, the row)]. whole: start is the beginning of a line."""
    f.seek(start); data = f.read(end - start); out = []; at = start
    for n, line in enumerate(data.split(b'\n')):
        here, at = at, at + len(line) + 1
        if n == 0 and not whole: continue
        try: row = json.loads(line)
        except ValueError: continue
        if isinstance(row, dict): out.append((here, {**row, '#': here, **({'@': (here, len(line))} if b'"image"' in line else {})}))
    return out


def read(path, at, story):
    """The lines before a place in the file: (lines, the next place to ask for or None, its pictures). story() makes an empty one that keeps everything."""
    with open(path, 'rb') as f:
        if at > os.fstat(f.fileno()).st_size: return None
        f.seek(at); f.readline(); end = top = f.tell(); found, step = [], BLOCK  # the lines of the row at this place may have been cut, so it comes again
        while True:
            start = max(0, top - step); part = rows(f, start, top, not start); step *= 2
            if start and not part:
                if step <= 2 * MOST: continue  # one very long line
                return [], None, {}
            found, top = part + found, part[0][0] if start else 0; one = story()
            for _, row in found: one.feed(row)
            asked = [i for i, l in enumerate(one.log) if l['k'] in ('you', 'lead') and one.places[i] < at]
            if len(asked) >= ASKED: first = min((i for i in asked[:-ASKED] if len(one.log) - i <= LINES), default=asked[-ASKED]); return one.log[first:], one.places[first] if first or top else None, one.shots
            if not top: return one.log, None, one.shots
            if end - top >= MOST: return one.log, top, one.shots

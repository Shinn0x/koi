"""Reads one captured screen of Claude Code (tmux capture-pane -e). Pure functions, tested with real screens in tests/screens.
None always means "this isn't what I expected", and then Koi doesn't type. Text that is only a hint is drawn dim, so colours matter here."""
import re

CODE = re.compile(r'\x1b\[([0-9;:]*)([A-Za-z])|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b.')
MODES = {'manual mode on': 'default', 'accept edits on': 'acceptEdits', 'plan mode on': 'plan', 'auto mode on': 'auto', 'bypass permissions on': 'bypassPermissions', "don't ask on": 'dontAsk'}
CHOICE = re.compile(r'^\s*(❯)?\s*(\d+)\.\s+(.*\S)\s*$')


def rows(text):
    """The lines as [(plain text, the same without dim hints)]."""
    out, dim = [], False
    for line in text.split('\n'):
        at, plain, solid = 0, '', ''
        for m in [*CODE.finditer(line), None]:
            piece = line[at:m.start() if m else None]; plain += piece; solid += ' ' * len(piece) if dim else piece
            if not m: break
            at = m.end()
            if m[2] == 'm':
                codes = re.split('[;:]', m[1] or '0'); i = 0
                while i < len(codes):
                    if codes[i] in ('38', '48', '58'): i += 3 if codes[i + 1:i + 2] == ['5'] else 5  # a colour's own numbers aren't styles
                    elif codes[i] in ('', '0', '22'): dim = False; i += 1
                    else: dim = dim or codes[i] == '2'; i += 1
        out.append((plain.rstrip(), solid.rstrip()))
    return out


def box(text):
    """The message box: (its lines, what is under it, its width). None when something else is open, or the keys go elsewhere."""
    all = rows(text); ends = [i for i, (p, _) in enumerate(all) if len(p) > 9 and not p.strip('─')]
    if not ends: return None
    end = ends[-1]; top = next((i for i in range(end - 1, -1, -1) if all[i][0].startswith('───')), None); under = [p for p, _ in all[end + 1:] if p.strip()]
    if top is None or end - top < 2 or not re.match('❯(\\s|$)', all[top + 1][0]): return None
    if not under or any('❯' in p for p in under) or any(p.strip() and not p.startswith('  ') for p, _ in all[top + 2:end]): return None
    return all[top + 1:end], under, len(all[end][0])


def prompt(text):
    """What is typed in the message box, '' when it is empty, None when something else is on the screen."""
    found = box(text)
    if not found: return None
    lines, _, width = found; out = ''; last = None
    for _, solid in lines:
        line = solid[2:]; words = line.split()
        # A line that had no room for the next word was only wrapped, so there is no new line in the message itself.
        if last is not None: out += ' ' if last.strip() and words and not line.startswith(' ') and len(last) + 1 + len(words[0]) > width - 3 else '\n'
        out += line; last = line
    return out.strip()


def mode(text):
    """Which permission mode is on, from the line under the message box."""
    found = box(text)
    return next((name for words, name in MODES.items() if any(words in line for line in found[1])), None) if found else None


def working(text):
    """Whether the agent itself is in the middle of an answer. Sub-agents in the background don't count."""
    found = box(text); return bool(found) and any('esc to interrupt' in line for line in found[1])


def picker(text):
    """The /model list: [{'name', 'about', 'now': the model in use, 'here': where the arrow is}]."""
    lines = [p for p, _ in rows(text)]; top = next((i for i in range(len(lines) - 1, -1, -1) if lines[i].strip() == 'Select model'), None)
    if top is None or not any('esc to cancel' in l for l in lines[top:]): return None
    out = []
    for line in lines[top + 1:]:
        if m := CHOICE.match(line): name, _, about = re.sub(r'\s{2,}', '\0', m[3], count=1).partition('\0'); out.append({'name': name.removesuffix('✔').strip(), 'about': about.strip(), 'now': name.endswith('✔'), 'here': bool(m[1])})
    return out or None


def older(text):
    """The line "More models" in the /model list: {'here': the arrow is on it, 'open': the older ones are shown, 'after': how many models stand before it}, or None."""
    if picker(text) is None: return None
    lines = [p for p, _ in rows(text)]; at, m = next(((i, m) for i in range(len(lines) - 1, -1, -1) if (m := re.match(r'^\s*(❯)?\s*([▸▾])\s+More models\s*$', lines[i]))), (0, None))
    return m and {'here': bool(m[1]), 'open': m[2] == '▾', 'after': len(picker(text)) - sum(1 for l in lines[at:] if CHOICE.match(l))}


def effort(text):
    """The effort that the /model list shows for the model under the arrow, or None if that model has none."""
    if picker(text) is None: return None
    return next((m[1].lower() for p, _ in reversed(rows(text)) if (m := re.match(r'^\s*\S\s+(\w+) effort\b.*to adjust', p))), None)


def session_only(text):
    """Whether s means "for this conversation only" now. Enter would change the default for every new one."""
    return picker(text) is not None and 's to use this session only' in ' '.join(p for p, _ in rows(text))


def switch(text):
    """Claude Code asks once more before it changes the model of a long conversation: {'text', 'yes': whether the arrow is on Yes}."""
    lines = [p.strip() for p, _ in rows(text)]; top = next((i for i in range(len(lines) - 1, -1, -1) if lines[i] == 'Switch model?'), None)
    if top is None: return None
    choices = [m for l in lines[top:] if (m := CHOICE.match(l))]
    if [m[3].split(',')[0] for m in choices] != ['Yes', 'No']: return None
    said = '\n'.join(l for l in lines[top + 1:] if not CHOICE.match(l) and 'esc to cancel' not in l).strip(); parts = [' '.join(p.split()) for p in re.split(r'\n{2,}', re.sub(r'(?<=[a-z])\n(?=[A-Z])', '\n\n', said))]
    return {'text': ' '.join(p if p[-1:] in '.?!:' else p + '.' for p in parts if p), 'yes': bool(choices[0][1])}

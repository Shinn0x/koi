"""Documents that you give to a task. Koi keeps a copy of its own, so the task still has it when you move the file. Agents may read there without asking you, and never write.
Each copy has a folder of its own with a name that nobody can guess: documents/d-…/Menu.pdf"""
import os, re, secrets, shutil, time, unicodedata
from pathlib import Path
import repo
from refused import Refused

MOST, LARGEST, KEPT = 10, 10 * 1024 * 1024, 7 * 86400  # for one task, in bytes, and how long a copy stays that no task has
ID = re.compile(r'd-[0-9a-f]{12}')


def clean(name):
    """The file's own name, without anything that could lead somewhere else or hide something."""
    name = re.split(r'[/\\]', unicodedata.normalize('NFC', name if isinstance(name, str) else ''))[-1]; name = ' '.join(''.join(c if c.isprintable() and c != '`' else ' ' for c in name).split())
    stem, dot, end = name.rpartition('.'); stem, end = (stem, dot + end) if stem and len(end) <= 10 else (name, '')
    while len((stem + end).encode('utf-8', 'replace')) > 180: stem = stem[:-1]
    return (stem.rstrip() + end).encode('utf-8', 'replace').decode()


class Documents:
    def __init__(self, folder, boards): self.folder, self.boards = Path(folder), boards  # boards: the folder with all saved boards, also those put aside

    def rule(self):
        """What Koi's agents may do here without asking: only read."""
        return f'Read(/{os.path.realpath(self.folder)}/**)'

    def add(self, name, data):
        name = clean(name)
        if not name or name in ('.', '..'): raise Refused(400, 'Koi can’t use a file without a name.')
        if repo.secret(name): raise Refused(415, f'{name} can hold passwords or keys, so Koi doesn’t give it to an agent.')
        if not data: raise Refused(400, f'{name} is empty.')
        if len(data) > LARGEST: raise Refused(413, f'{name} is larger than 10 MB.')
        self.sweep(); id = f'd-{secrets.token_hex(6)}'; at = self.folder / id
        try:
            self.folder.mkdir(parents=True, exist_ok=True, mode=0o700); at.mkdir(mode=0o700)
            with open(os.open(at / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f: f.write(data)
        except OSError: shutil.rmtree(at, ignore_errors=True); raise Refused(507, 'Koi couldn’t save that file. Is the disk full?') from None
        return self.about(id)

    def path(self, id):
        """The one file in the folder of a copy, or None when it is gone."""
        if not isinstance(id, str) or not ID.fullmatch(id): return None
        try: found = [e for e in os.scandir(self.folder / id) if e.is_file(follow_symlinks=False)]
        except OSError: return None
        return Path(found[0].path) if len(found) == 1 else None

    def about(self, id): p = self.path(id); return p and {'id': id, 'name': p.name, 'size': p.stat().st_size}

    def chosen(self, ids):
        """The documents that the page names for a task, as they are on the disk."""
        ids = list(dict.fromkeys(i for i in ids if isinstance(i, str))) if isinstance(ids, list) else []
        if len(ids) > MOST: raise Refused(400, f'A task can have up to {MOST} documents.', field='docs')
        found = [self.about(i) for i in ids]
        if None in found: raise Refused(410, 'One of the documents isn’t there any more. Take it out and add it again.', field='docs', gone=[i for i, d in zip(ids, found) if not d])
        return found

    def told(self, docs):
        """The lines about them in the words that an agent gets."""
        there = [p for d in docs if (p := self.path(d['id']))]
        return '' if not there else f"\n{'Read this document' if len(there) == 1 else 'Read these documents'} first. {'It is a copy' if len(there) == 1 else 'They are copies'}, only for reading:\n" + ''.join(f'- {os.path.realpath(p)}\n' for p in there)

    def sweep(self):
        """Copies that no saved board names any more go after a week. A board that Koi can't read counts too: it is searched as plain text."""
        try: old = {e.name for e in os.scandir(self.folder) if ID.fullmatch(e.name) and e.is_dir(follow_symlinks=False) and time.time() - e.stat().st_mtime > KEPT}
        except OSError: return
        if not old: return
        try:
            for p in Path(self.boards).rglob('*'):
                if p.is_file(): text = p.read_bytes(); old = {i for i in old if i.encode() not in text}
        except OSError: return  # when in doubt, everything stays
        for i in old: shutil.rmtree(self.folder / i, ignore_errors=True)

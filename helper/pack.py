#!/usr/bin/env python3
"""Prints Koi's installer, one file with all of Koi inside: python3 helper/pack.py [--image NAME] > install.sh
In Docker the same file comes from: docker run --rm shin31/koi install | sh"""
import base64, gzip, io, os, re, sys, tarfile
from pathlib import Path
import setup

RELEASE = 'https://github.com/Shinn0x/koi/releases/latest/download'


def main(args):
    here = Path(__file__).resolve().parent; web = here.parent / 'web/dist'
    match args:
        case []:
            image = os.environ.get('KOI_IMAGE') or ''
            if image: print(f'KOI_IMAGE is set, so its updates will come from the Docker image {image}', file=sys.stderr)
        case ['--image', image] if image: pass
        case _: sys.exit('Use: python3 helper/pack.py [--image NAME] > install.sh')
    if image and not re.fullmatch(r'[\w.][\w./:@-]*', image, re.A): sys.exit(f'{image} is not an image name')
    if not (web / 'index.html').is_file(): sys.exit('Koi’s page isn’t built yet. Run: node web/build.mjs')
    files = {f.name: f.read_bytes() for f in here.glob('*.py') if f.name != 'pack.py'} | {f'web/{name}': data for name, data in setup.files(web).items()}
    version = re.search(r"^VERSION = '([0-9]+(?:\.[0-9]+)*)'$", files['koi.py'].decode(), re.M)[1]
    fill = {'@@VERSION@@': f'{version}-{setup.stamp(files)}', '@@FROM@@': f'image {image}' if image else f'release {RELEASE}', '@@KOI@@': base64.encodebytes(bundle(files)).decode().rstrip()}
    text = (here / 'install.sh').read_text()
    for mark, value in fill.items(): text = text.replace(mark, value)
    sys.stdout.write(text); return 0


def bundle(files):
    """A .tar.gz without dates or names of people, so the same Koi always gives the same installer."""
    out = io.BytesIO()
    with gzip.GzipFile(filename='', fileobj=out, mode='wb', mtime=0) as zipped, tarfile.open(fileobj=zipped, mode='w', format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(files): i = tarfile.TarInfo(name); i.size, i.mode = len(files[name]), 0o644; tar.addfile(i, io.BytesIO(files[name]))
    return out.getvalue()


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))

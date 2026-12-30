// Prints the installer with the koi program inside, for: docker run --rm shin31/koi install | sh
import { readFileSync } from 'node:fs';
const read = name => readFileSync(new URL(`../helper/${name}`, import.meta.url), 'utf8'), image = process.env.KOI_IMAGE || 'shin31/koi';
if (!/^[\w./:-]+$/.test(image)) throw new Error('KOI_IMAGE is not an image name');
process.stdout.write(read('install.sh').replace('@@KOI@@', () => read('koi.py').trimEnd().replace("'KOI_IMAGE', 'shin31/koi'", () => `'KOI_IMAGE', '${image}'`)));

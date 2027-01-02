import { build } from 'esbuild'; import fs from 'node:fs'; import { fileURLToPath } from 'node:url';
const at = p => fileURLToPath(new URL(p, import.meta.url)), extra = fs.existsSync(at('extra/index.js')); // an extra island is optional
fs.rmSync(at('dist'), { recursive: true, force: true }); fs.mkdirSync(at('dist'));
const made = [];
made.push(await build({ metafile: true, entryPoints: [at('src/main.js')], outfile: at('dist/main.js'), bundle: true, minify: true, format: 'esm', target: 'es2022', legalComments: 'eof', alias: { 'extra-island': at(extra ? 'extra/index.js' : 'src/none.js') }, nodePaths: [at('node_modules')], external: ['./terminal.js', './lines.js'] }));
made.push(await build({ metafile: true, entryPoints: [at('src/terminal.js')], outfile: at('dist/terminal.js'), bundle: true, minify: true, format: 'esm', target: 'es2022', legalComments: 'eof', loader: { '.css': 'text' }, nodePaths: [at('node_modules')] })); // loaded only when a terminal opens
made.push(await build({ metafile: true, entryPoints: [at('src/lines.js')], outfile: at('dist/lines.js'), bundle: true, minify: true, format: 'esm', target: 'es2022', banner: { js: `/* highlight.js\n${fs.readFileSync(at('node_modules/highlight.js/LICENSE'), 'utf8').trim()} */` }, nodePaths: [at('node_modules')] })); // loaded only when code is reviewed
for (const f of ['index.html', 'style.css', 'icon.svg', 'early.js']) fs.copyFileSync(at(f), at(`dist/${f}`));
fs.appendFileSync(at('dist/style.css'), fs.readFileSync(at('review.css')));
// Every library that is in the page comes with its whole licence. A new one is added by itself, and the build stops if it has none.
const used = [...new Set(made.flatMap(m => Object.keys(m.metafile.inputs)).map(f => /.*node_modules\/((?:@[^/]+\/)?[^/]+)\//.exec(f)?.[1]).filter(Boolean))].sort();
const licence = name => { const folder = at(`node_modules/${name}/`), file = fs.readdirSync(folder).find(f => /^licen[cs]e/i.test(f)); if (!file) throw new Error(`${name} has no licence file`); return fs.readFileSync(folder + file, 'utf8').trim(); };
fs.writeFileSync(at('dist/licences.txt'), [`Koi\n\n${fs.readFileSync(at('../LICENSE'), 'utf8').trim()}`, 'Koi is a personal project by Naing Shin Thant Zaw (Shin), made with Claude to solve their own daily problems. It is free, and nothing is for sale. It comes as it is, without any warranty.\n\nKoi isn’t made or approved by Anthropic. The names Claude and Claude Code belong to Anthropic.', 'Koi is made with the free software below. Thank you to everyone who wrote it.', ...used.map(n => `${n}\n\n${licence(n)}`)].join(`\n\n${'-'.repeat(72)}\n\n`) + '\n');
if (extra) fs.appendFileSync(at('dist/style.css'), fs.readFileSync(at('extra/style.css')));
console.log('built', (fs.statSync(at('dist/main.js')).size / 1024 | 0) + ' KB');

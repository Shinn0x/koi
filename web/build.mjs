import { build } from 'esbuild'; import fs from 'node:fs';
const at = p => new URL(p, import.meta.url).pathname, extra = fs.existsSync(at('extra/index.js')); // an extra island is optional
fs.rmSync(at('dist'), { recursive: true, force: true }); fs.mkdirSync(at('dist'));
await build({ entryPoints: [at('src/main.js')], outfile: at('dist/main.js'), bundle: true, minify: true, format: 'esm', target: 'es2022', legalComments: 'eof', alias: { 'extra-island': at(extra ? 'extra/index.js' : 'src/none.js') }, nodePaths: [at('node_modules')], external: ['./terminal.js', './lines.js'] });
await build({ entryPoints: [at('src/terminal.js')], outfile: at('dist/terminal.js'), bundle: true, minify: true, format: 'esm', target: 'es2022', legalComments: 'eof', loader: { '.css': 'text' }, nodePaths: [at('node_modules')] }); // loaded only when a terminal opens
await build({ entryPoints: [at('src/lines.js')], outfile: at('dist/lines.js'), bundle: true, minify: true, format: 'esm', target: 'es2022', banner: { js: `/* highlight.js\n${fs.readFileSync(at('node_modules/highlight.js/LICENSE'), 'utf8').trim()} */` }, nodePaths: [at('node_modules')] }); // loaded only when code is reviewed
for (const f of ['index.html', 'style.css', 'icon.svg']) fs.copyFileSync(at(f), at(`dist/${f}`));
fs.appendFileSync(at('dist/style.css'), fs.readFileSync(at('review.css')));
if (extra) fs.appendFileSync(at('dist/style.css'), fs.readFileSync(at('extra/style.css')));
console.log('built', (fs.statSync(at('dist/main.js')).size / 1024 | 0) + ' KB');

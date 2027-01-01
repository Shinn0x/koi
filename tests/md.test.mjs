// Reading Markdown: what an agent writes becomes a small tree. The page draws that tree as text, never as HTML.
import { test } from 'node:test'; import assert from 'node:assert/strict'; import { blocks, inline, plain, untag } from '../web/src/md.js';
const P = (...i) => ({ t:'p', in:i }), eq = (s, ...want) => assert.deepEqual(blocks(s), want, s);

test('paragraphs, headings and lines', () => {
  eq('One\ntwo\n\nThree', P('One\ntwo'), P('Three')); eq('## Done ##\nText', { t:'h', n:2, in:['Done'] }, P('Text')); eq('a\n\n---\n\nb', P('a'), { t:'hr' }, P('b')); eq('#hashtag', P('#hashtag')); eq('', ...[]); eq('a\r\nb', P('a\nb'));
});
test('the number of a review comment is not shown', () => {
  for (const [a, b] of [['[koi-6a1e] Done.', 'Done.'], ['koi-bca7: I did it', 'I did it'], ['Two things:\n1. **koi-00ff**: one\n- `koi-12ab` two', 'Two things:\n1. one\n- two'], ['koi-d0b84a is an agent', 'koi-d0b84a is an agent'], ['see koi-6a1e', 'see koi-6a1e'], ['koi-face-lift it', 'koi-face-lift it']]) assert.equal(untag(a), b);
});
test('code blocks', () => {
  eq('```js\nlet a = 1;\n\n  b\n```\nafter', { t:'code', lang:'js', text:'let a = 1;\n\n  b' }, P('after')); eq('~~~\n```\n~~~', { t:'code', lang:'', text:'```' }); eq('````md\n```js\nx\n```\n````', { t:'code', lang:'md', text:'```js\nx\n```' });
  eq('Text\n```\nnever closed', P('Text'), { t:'code', lang:'', text:'never closed' }); eq('```\n```\nx', P('x')); eq('```\n\n  \n```'); eq('1. Run it:\n   ```sh\n   npm test\n   ```\n2. Look', { t:'list', from:1, items:[{ kids:[P('Run it:'), { t:'code', lang:'sh', text:'npm test' }] }, { kids:[P('Look')] }] });
});
test('lists', () => {
  eq('- a\n- b\n  - c\n    more\n- d', { t:'list', items:[{ kids:[P('a')] }, { kids:[P('b'), { t:'list', items:[{ kids:[P('c\nmore')] }] }] }, { kids:[P('d')] }] });
  eq('3. x\n4) y', { t:'list', from:3, items:[{ kids:[P('x')] }] }, { t:'list', from:4, items:[{ kids:[P('y')] }] }); eq('1. a\n  - b', { t:'list', from:1, items:[{ kids:[P('a'), { t:'list', items:[{ kids:[P('b')] }] }] }] });
  eq('- [x] done\n- [ ] open', { t:'list', items:[{ done:true, kids:[P('done')] }, { done:false, kids:[P('open')] }] }); eq('Then:\n- a\n\nEnd', P('Then:'), { t:'list', items:[{ kids:[P('a')] }] }, P('End')); eq('In\n2019. It was', P('In\n2019. It was')); eq('- a\n\n- b', { t:'list', items:[{ kids:[P('a')] }, { kids:[P('b')] }] });
});
test('tables', () => {
  eq('| Name | Size |\n|:--|--:|\n| a \\| b | **1** |\n| c |\nafter', { t:'table', side:['left','right'], head:[['Name'],['Size']], rows:[[['a | b'],[{ t:'b', in:['1'] }]],[['c'],[]]] }, P('after')); eq('a | b\n--- | ---\n1 | 2', { t:'table', side:['',''], head:[['a'],['b']], rows:[[['1'],['2']]] });
  eq('a | b\nno table', P('a | b\nno table')); eq('Title\n---', P('Title'), { t:'hr' }); eq('| `a|b` | c |\n|--|--|', { t:'table', side:['',''], head:[[{ t:'c', x:'a|b' }],['c']], rows:[] });
});
test('quotes', () => eq('> a\n> - b\n\nc', { t:'quote', kids:[P('a'), { t:'list', items:[{ kids:[P('b')] }] }] }, P('c')));
test('inside a line', () => {
  const I = (s, ...w) => assert.deepEqual(inline(s), w, s); I('a **b *c*** d', 'a ', { t:'b', in:['b ', { t:'i', in:['c'] }] }, ' d'); I('`x*y*` and ``a`b``', { t:'c', x:'x*y*' }, ' and ', { t:'c', x:'a`b' }); I('snake_case_name and 2*3*4', 'snake_case_name and 2*3*4'); I('_so_ ~~old~~ \\*no\\*', { t:'i', in:['so'] }, ' ', { t:'s', in:['old'] }, ' *no*'); I('2 ** 3 ** 4', '2 ** 3 ** 4');
  I('[Docs](https://a.io/x_(y)) https://b.io/q?a=1.', { t:'a', href:'https://a.io/x_(y)', in:['Docs'] }, ' ', { t:'a', href:'https://b.io/q?a=1', in:['https://b.io/q?a=1'] }, '.'); I('<https://c.io>', { t:'a', href:'https://c.io', in:['https://c.io'] }); I('**https://d.io/a_b_c**', { t:'b', in:[{ t:'a', href:'https://d.io/a_b_c', in:['https://d.io/a_b_c'] }] }); I('![Shot](https://e.io/p.png)', { t:'a', href:'https://e.io/p.png', in:['Shot'] });
});
test('nothing in it can become code of the page', () => {
  for (const bad of ['javascript:alert(1)', 'JaVaScRiPt:alert(1)', 'data:text/html,x', 'vbscript:x', '//evil.io', ' javascript:x', 'java\tscript:x', 'file:///etc/passwd']) assert.ok(!JSON.stringify(inline(`[x](${bad})`)).includes('"href"'), bad);
  assert.deepEqual(inline('[main.js](src/main.js:12)'), [{ t:'at', x:'src/main.js:12', in:['main.js'] }]); assert.deepEqual(blocks('<img src=x onerror=alert(1)>\n<script>x</script>'), [P('<img src=x onerror=alert(1)>\n<script>x</script>')]);
});
test('odd and huge text is quick', () => { for (const s of ['['.repeat(20000), '**a '.repeat(8000), '`'.repeat(20001) + 'x', '> '.repeat(3000), '- '.repeat(3000), '| '.repeat(9000) + '\n' + '|-'.repeat(9000), '_a'.repeat(10000), '![['.repeat(7000), ' '.repeat(20000) + 'x']) { const at = performance.now(); blocks(s); assert.ok(performance.now() - at < (process.env.CI ? 1600 : 400), `${s.slice(0, 9)} took ${Math.round(performance.now() - at)} ms`); } });
test('one line without marks', () => assert.equal(plain('## **Done**: `npm test` [see](https://a.io)\nmore'), 'Done: npm test see'));

// The rules that guess a type and a name from an idea. No browser, no network.
import { test } from 'node:test'; import assert from 'node:assert/strict'; import fs from 'node:fs';
import { PROJECTS, EXAMPLES, suggestKind, suggestName, freeName, brief } from '../web/src/ideas.js';

test('guesses the type', () => {
  for (const [idea, kind] of [
    ['A home page for my photo prints, with a contact form', 'website'], ['a blog about bread', 'website'], ['Online shop for handmade candles', 'website'],
    ['A small app to track my daily habits', 'app'], ['A command line tool that renames files', 'app'], ['todo list', 'app'],
    ['An app where people sign in and share recipes', 'fullapp'], ['A website with login and user accounts', 'fullapp'], ['Blog with an admin panel for members', 'fullapp'],
    ['An API that returns the weather', 'api'], ['Backend with REST endpoints for my shop', 'api'],
    ['A puzzle game with sliding tiles', 'game'], ['Turn my bank exports into a monthly summary', 'data'], ['Clean up this spreadsheet and make charts', 'data'],
    ['Put my app in a container and deploy it', 'cloud'], ['Nightly backups of my server', 'cloud'], ['A beginner guide to my project', 'writing'], ['cover letter for a bakery', 'writing'],
    ['Fix the login page', 'improve'], ['please improve my website', 'improve'], ['The menu is broken on phones, find the bug', 'improve'], ['Add tests to my API', 'improve'], ['Can you refactor the game code?', 'improve'],
    ['', ''], ['   ', ''], ['hello there', ''], ['apple gamey sited', ''], ['ဓာတ်ပုံ စာမျက်နှာ', '']]) assert.equal(suggestKind(idea), kind, idea);
});
test('guesses a short name', () => {
  for (const [idea, name] of [
    ['A home page for my photo prints, with a contact form', 'photo-prints'], ['A small app to track my daily habits', 'track-daily-habits'], ['A puzzle game with sliding tiles', 'puzzle-game'],
    ['Make me a website called Harbor Prints. It sells photos', 'harbor-prints'], ['An API named "Weather Now!" for cities', 'weather-now'], ['Fix the login page: the button does nothing', 'fix-login'],
    ['A one-page website with a tea timer', 'tea-timer'], ['A single-page site: photo wall', 'photo-wall'], ['Café for Zoë', 'cafe-zoe'], ['website', 'website'], ['An API that lists my recipes', 'recipes-api'], ['An app where people sign in and track their daily habits', 'track-daily-habits'], ['A', ''], ['', ''], ['!!! ???', ''], ['../../etc/passwd', 'etc-passwd'], ['.hidden', 'hidden'], ['--model opus', 'model-opus'], ['first line\nsecond line', 'first-line']]) assert.equal(suggestName(idea), name, idea);
  const long = suggestName('Supercalifragilisticexpialidocious antidisestablishmentarianism pneumonoultramicroscopic'); assert.ok(long.length <= 32 && !long.endsWith('-'), long);
  const mm = suggestName('ဓာတ်ပုံစာမျက်နှာ'); assert.ok(mm && [...mm].length <= 32, 'other alphabets work too');
});
test('steps aside for names that are there', () => { assert.equal(freeName('shop', []), 'shop'); assert.equal(freeName('shop', ['Shop', 'shop-2']), 'shop-3'); assert.equal(freeName('', ['x']), ''); });
test('examples fit their type', () => { for (const x of EXAMPLES) { assert.equal(suggestKind(x.idea), x.kind, x.idea); assert.ok(suggestName(x.idea)); } });
test('the task that is sent', () => {
  assert.equal(brief('Fix the menu', '', null, true), 'Fix the menu'); assert.equal(brief('', '', null, false), '');
  assert.equal(brief('', 'game', null, false), 'Help me start a new game.\n\nKind of project: Game.');
  assert.match(brief('Sell prints', 'website', 'Shop', true), /^Sell prints\n\nKind of project: Website \(Shop\)\.\n\nBefore you build anything, ask me up to three short questions/);
  const old = brief('', 'improve', 'Fix a bug', true); assert.match(old, /^Look at this project/); assert.match(old, /already exists/); assert.match(old, /Before you change anything/); assert.doesNotMatch(old, /new/);
});
test('the page and the helper know the same types', () => {
  const py = fs.readFileSync(new URL('../helper/koi.py', import.meta.url), 'utf8'), names = /^KIND_NAMES = \(([^)]*)\)/m.exec(py)[1].match(/\w+/g), models = fs.readFileSync(new URL('../web/src/models.js', import.meta.url), 'utf8');
  assert.deepEqual(Object.keys(PROJECTS).sort(), names.sort()); for (const k of names) assert.match(models, new RegExp(`^  ${k}: *\\[`, 'm'), `${k} has a building`);
});

test('a teacher', () => {
  for (const idea of ['Learn Docker', 'I want to learn how websites work', 'Teach me Python, please', 'help me understand subnets', 'I’d like to practise SQL']) assert.equal(suggestKind(idea), 'learn', idea);
  for (const idea of ['A learning app for kids', 'A website for my school', 'Fix the lesson page']) assert.notEqual(suggestKind(idea), 'learn', idea);
  assert.equal(suggestName('Teach me Docker'), 'docker');
  const t = brief('Teach me Docker', 'learn', null, true); assert.match(t, /^I want to learn: Docker\n\nI’m new to this\.\n\nBe my teacher/); assert.match(t, /LEARNING\.md/); assert.match(t, /I do the exercise, not you/); assert.match(t, /stop and wait for me/); assert.match(t, /Before you write the steps, ask me/);
  assert.match(brief('SQL', 'learn', 'I know the basics', false), /I know the basics\./); assert.doesNotMatch(brief('SQL', 'learn', null, false), /AskUserQuestion/); assert.match(brief('learn', 'learn', null, false), /^I want to learn: learn/);
});

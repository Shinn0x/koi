/* What the New agent form knows about projects: the types, and simple rules that guess a type and a name from an idea.
   Nothing here touches the page or the network, so node can test it. */
export const PROJECTS = {
  website:{ name:'Website', ask:'What is it for?', picks:['Portfolio','Shop','Landing page','Blog'], thing:'website', eg:'A home page for my photo prints, with a contact form' },
  app:{ name:'App', ask:'Where will it run?', picks:['Phone','Browser','Computer','Terminal'], thing:'app', eg:'A small app to track my daily habits' },
  fullapp:{ name:'App with login', ask:'How do people sign in?', picks:['Email and password','Email link','Google or GitHub'], thing:'app with a login, a database and a place for each person’s data', eg:'An app where people sign in and share recipes' },
  api:{ name:'API', ask:'Who will use it?', picks:['My own app','Other people','Another service'], thing:'API', eg:'An API that returns the weather for a city' },
  game:{ name:'Game', ask:'What style of game?', picks:['Puzzle','Platformer','Arcade','Story'], thing:'game', eg:'A puzzle game with sliding tiles' },
  data:{ name:'Data', ask:'What do you need?', picks:['Clean it up','Charts','Spreadsheet','Report'], thing:'data project', eg:'Turn my bank exports into a monthly summary' },
  cloud:{ name:'Cloud', ask:'What is it about?', picks:['Docker','Servers','Deploying','Backups'], thing:'cloud setup', eg:'Put my app in a container and deploy it' },
  writing:{ name:'Writing', ask:'What are you writing?', picks:['Guide','Report','CV or letter','Notes'], thing:'piece of writing', eg:'A beginner guide to my project' },
  improve:{ name:'Fix or improve', ask:'What does it need?', picks:['Fix a bug','Add a feature','Clean up the code','Make it faster'], old:true, eg:'Fix the login page: the button does nothing on phones' }
};
export const EXAMPLES = [
  { name:'Photo site', kind:'website', idea:'A website for my photo prints, with a gallery and a contact form.' },
  { name:'Habit app', kind:'fullapp', idea:'An app where people sign in and track their daily habits, with a chart for each week.' },
  { name:'Weather API', kind:'api', idea:'An API that returns the weather for a city, with tests and a short guide.' },
  { name:'Fix a bug', kind:'improve', idea:'Fix the login page: the button does nothing on phones.' }
];

export function brief(task, kind, pick, askFirst) {
  const p = PROJECTS[kind]; if (!p) return task; const what = pick ? ` (${pick})` : '';
  return [task || (p.old ? 'Look at this project and tell me what to fix or improve first.' : `Help me start a new ${p.thing}.`), p.old ? `This project already exists${pick ? `, and this is about: ${pick}` : ''}. Read it first, and keep its style.` : `Kind of project: ${p.name}${what}.`,
    askFirst && `Before you ${p.old ? 'change' : 'build'} anything, ask me up to three short questions with your question tool, AskUserQuestion. Give each one two to four choices, with your suggestion first.`].filter(Boolean).join('\n\n');
}

/* an idea that starts with one of these words is about something you already have */
const OLD = /^(?:(?:please|can you|could you|help me|i want to|i need to|let[’']?s)\s+)*(?:fix|repair|improve|refactor|debug|update|upgrade|migrate|rename|speed up|add|change|finish|continue|review|test)\b/i;
const CLUES = [ // every different word that fits counts, and the first of two equal types wins
  ['improve', 3, /\b(?:bugs?|broken|refactor|doesn[’']?t work|not working|(?:existing|current|old) (?:project|app|site|website|code|game|api))\b/gi],
  ['fullapp', 3, /\b(?:log ?ins?|log in|sign(?:s|ed|ing)?[ -]?(?:in|up)|accounts?|members?|saas|subscriptions?|admin)\b/gi],
  ['api', 3, /\b(?:apis?|rest|graphql|endpoints?|webhooks?|backend|microservices?)\b/gi],
  ['cloud', 3, /\b(?:docker|kubernetes|k8s|deploy(?:s|ing|ment)?|servers?|aws|azure|terraform|ansible|backups?|nginx|containers?|ci\/cd)\b/gi],
  ['game', 3, /\b(?:games?|puzzles?|platformer|arcade|chess|tetris)\b/gi],
  ['website', 2, /\b(?:websites?|sites?|landing page|home ?page|web ?pages?|portfolio|blog|shop|store|gallery)\b/gi],
  ['data', 2, /\b(?:csv|excel|spreadsheets?|data|datasets?|charts?|statistics|analy[sz]e|exports?|summary|numbers)\b/gi],
  ['writing', 2, /\b(?:guide|essay|article|letter|cv|résumé|resume|documentation|readme|book|story|newsletter|report)\b/gi],
  ['app', 2, /\b(?:apps?|trackers?|tool|calculator|timer|reminders?|extension|bot|cli|command line|to-?do|planner)\b/gi]
];
export function suggestKind(idea) {
  const text = idea.trim(); if (OLD.test(text)) return 'improve'; let best = '', most = 0;
  for (const [kind, worth, words] of CLUES) { const n = worth * new Set((text.match(words) ?? []).map(w => w.toLowerCase())).size; if (n > most) { most = n; best = kind; } }
  return best;
}

const words = t => new Set(t.split(' ')), FILLER = words('a an the my our your his her their me i we you it its this that these those and or of to in on at for from by with into is are be can could would should want need like please help let lets us make makes build create write design develop set put turn some small little simple new nice good great online own people users user sign log returns return shows show gives lists sells'), PLAIN = words('website site web page pages home homepage landing app apps application game api tool project program');
/* two or three words that say what it is: "A home page for my photo prints" becomes photo-prints */
export function suggestName(idea) {
  const line = idea.trim().split('\n')[0], called = /\b(?:called|named)\s+(?:["“']([^"”']+)["”']|((?:[\p{Lu}\p{N}][\p{L}\p{M}\p{N}]*\s?){1,4}|\S+))/u.exec(line);
  const split = t => t.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').normalize('NFC').toLowerCase().split(/[^\p{L}\p{M}\p{N}]+/u).filter(Boolean); let all = [];
  if (called) all = split(called[1] ?? called[2]);
  else { const parts = line.split(/[,;:!?](?:\s|$)|\.\s|\s(?:with|where|which|who|that|so|because|using)\s/i).map(p => split(p.replace(/\b(?:one|single)[- ]page\b/gi, 'page')).filter(w => !FILLER.has(w))), own = parts.map(p => p.filter(w => !PLAIN.has(w))).find(p => p.length) ?? [], plain = parts.flat().filter(w => PLAIN.has(w)); all = own.length > 1 ? own : [...own, ...plain.slice(0, 1)]; }
  let name = ''; for (const w of all.slice(0, 3)) { const next = name ? `${name}-${w}` : [...w].slice(0, 32).join(''); if (next.length > 32) break; name = next; }
  return name;
}
export function freeName(name, taken) { const has = new Set(taken.map(t => t.toLowerCase())); if (!name || !has.has(name.toLowerCase())) return name; let n = 2; while (has.has(`${name}-${n}`.toLowerCase())) n++; return `${name}-${n}`; }

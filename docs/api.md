# The addresses of Koi's helper

What the page can ask, and what comes back. The page calls everything under `/api/`, and `helper/page.py` passes it to the helper after it checked the key, the host and the origin.

Everything here is in the code with tests. Starting projects, task boards and GitHub have their own page: `docs/projects-api.md`.

## Rules for all of them

- `POST` takes and gives JSON. A good answer without data is `{}`.
- When something doesn't work, the answer is `{"error": "<a sentence for the user>"}`, sometimes with more fields. **Show the sentence as it is.** `why` and the other fields are for the code.
- All text from agents, files and folders is plain text. Use `textContent`.

Errors that every address below an agent can give:

| Status | Sentence | More |
|---|---|---|
| 400 | Koi couldn’t read that request. | |
| 404 | That agent has closed. | |
| 404 | Koi doesn’t know that address. | |
| 409 | This agent was started with plain claude, so it is view only. Start agents with koi to control them. | only for things that control it |
| 410 | That agent has closed. | it closed while Koi was typing |
| 413 | That message is too long. | |
| 500 | Something went wrong in Koi’s helper. | |
| 503 | Koi’s helper isn’t running. Start it with: koi up | from the page server |

## An agent

`GET /api/events` sends `all` (a list of agents), `agent` (one that changed) and `gone` (its id), as before. The old fields stay. These are new:

```json
{
  "id": "koi-1a2b3c",
  "managed": true,
  "state": "need",
  "conversation": "1d12fb9e-95ed-4e97-a5d0-c253838d81e0",
  "mode": "default",
  "model": "Haiku 5.5",
  "context": {"used": 65100, "size": 400000, "percent": 16, "sure": false},
  "asks": [],
  "ask": null,
  "queue": [{"n": 4, "id": "5d4108f9-ffa0-4a54", "text": "Then add a menu", "pictures": 0}],
  "sending": [],
  "held": {"why": "question", "text": "These messages wait until you answer its question."},
  "result": null,
  "asleep": null
}
```

| Field | What it is |
|---|---|
| `conversation` | Claude Code's own id of this conversation. `null` while the agent starts |
| `asked` | The first thing you asked in this conversation, up to 600 characters, or `null` |
| `branch` | The Git branch it works on, or `null` |
| `mode` | `default` (ask first), `acceptEdits`, `plan`, `auto`, or `null` when Koi can't tell. An agent that was started that way by hand can also say `bypassPermissions` or `dontAsk`: show it, never offer it |
| `model` | A name to show, or `null` before the first answer |
| `step` | When the agent, or one of its sub-agents, last did something, in milliseconds, or `null`. The page makes “Last step 12 s ago” from it |
| `lesson` | Only for `kind: "learn"`: the steps in the `LEARNING.md` of its folder, `[{title, done}]`, or `null` while there are none. Such an agent never gets its own copy |
| `files` | Files and links it made or named: `id`, `name`, `kind`, `size`, `url` for a link, `path` for a file, and `at`. A file is in the agent's folder, or in Claude's own temporary folder if the agent named it in a reply |
| `testing` | Since when a test command runs, in milliseconds, or `null`. In front while the agent works, or in the background while it rests (`background` is `true` then). Koi knows it by the command, or by what Claude wrote about it, such as “Run all tests”. Waiting for tests on GitHub counts too, and so do the tests of a sub-agent its main agent waits for |
| `testingOn` | Where they run: `here`, `github`, `both`, or `null` |
| `counts` | Whether this agent says how much of your Claude plan is used. `false` for one that started before Koi could show it, until you restart it, and for one started outside Koi |
| `context` | How full the conversation is, or `null` before the first answer. `size` and `percent` are `null` until Claude Code has said how much fits. `sure: false` means that `size` is Claude Code's usual limit for this model, `true` means Claude Code said it itself (`/context`) |
| `asks` | Every open question, oldest first. See below |
| `ask` | The first of `asks`, or `null`. Only for pages from before `asks` |
| `answered` | What became of the last answers: `{"<ask id>": "sent"}`. `sent`: Claude Code has it. `on`: the agent goes on. `stuck`: 10 seconds later it still waits, so answer it in its terminal. `there`: somebody answered it in its terminal. `cut`: it was interrupted |
| `queue` | Messages that wait, in the order they will be sent. `n` stays the same as long as the message waits. `pictures` is how many go with it, `id` is the message's own id (see `send`) |
| `before` | Where older lines of the chat begin, for `GET /api/agents/<id>/earlier`, or `null` when `log` has all of them. A sub-agent has it too |
| `sending` | Messages that Koi typed, or tried to, and that aren't in `log` yet. See `send`. A sub-agent has it too |
| `held` | Why the queue doesn't move although the agent isn't working, or `null`. See `queue` |
| `result` | What came out of the last turn, only while the agent rests. See below |
| `asleep` | `null`, or why a usage limit stopped it. See below |
| `project` | The project whose rules this agent follows, such as `~/work/shop`. An agent in a subfolder or in its own copy belongs to the main folder. `null` when it doesn't work in a project folder |
| `copy` | `{"name", "branch", "path"}` when the agent works in its own copy of the project, or `null`. `folder` stays the project's folder. More in `docs/review-api.md` |
| `changed` | How much it changed, or `null`. Also there |
| `failed` | Only there when Claude Code couldn't start in a copy: a sentence with what it said. `restart` tries again |
| `rules` | The project this agent drafts rules for, or `null`. Koi started it, and Koi closes it. The page opens the rules window for it, not a chat |

### An agent that sleeps

`"asleep": {"name": "session", "until": 1767282300000, "wakes": true, "why": null}`, and `state` is `rest`. This comes from what the agent itself reports, never from the percent in `GET /api/usage`.

| Field | What it is |
|---|---|
| `name` | Which limit: `session`, `weekly`, or the name of a model such as `Opus` |
| `until` | When it resets, in milliseconds, or `null` when Claude Code didn't say |
| `wakes` | `true` while Claude Code itself waits and will go on alone |
| `why` | Why it won't go on alone: `far` (more than 24 hours away), `you` (somebody chose "Don't continue"), `again` (it hit the limit again and again), or `null` when Koi doesn't know |

If the computer slept through the reset, Claude Code waits for a key. Then `state` is `need`, `ask.kind` is `limit` with `id: null`, and `asleep` is `null`.

### An agent that Koi only watches

`"managed": false, "attach": null`. It has `conversation`, `mode`, `model`, `context` and `result` like the others. `queue` is always `[]` and `held` is `null`. Its program is always still open in another window, or it wouldn't be in the list. "Continue in Koi" is `POST /api/agents/<id>/continue`.

### A question: one of `asks`

```json
{
  "id": "c5da97a52022",
  "kind": "permission",
  "tool": "Bash",
  "text": "Can I run this command?",
  "detail": "mkdir out && touch out/x.txt",
  "about": "Create out directory and empty x.txt file",
  "from": null,
  "sub": null,
  "folder": "/home/me/project",
  "change": null,
  "always": true,
  "rules": ["Bash(mkdir out *)", "Bash(touch out/x.txt)"],
  "odd": [],
  "rtl": false
}
```

| Field | What it is |
|---|---|
| `kind` | `permission`, `plan`, `question` (Claude asks with choices), `trust` (the folder), `terminal` (only the terminal can answer, and `id` is `null`) |
| `from` | The id of the sub-agent that asks, as in `subs[].id`, or `null` for the agent itself. `sub` is the old name of the same |
| `detail` | The whole command, address or file name. Show all of it |
| `about` | What Claude says the command does. Its own words, so don't show it instead of the command |
| `folder` | Where it runs |
| `change` | For `Edit`, `MultiEdit`, `Write` and `NotebookEdit`, otherwise `null` |
| `always` | Whether "Yes, and don't ask again in this conversation" can be offered. `rules` says what it would allow |
| `odd` | Characters that can't be seen or that turn text around, for example `["U+202E RIGHT-TO-LEFT OVERRIDE"]`. In every text of the question they are already replaced by a mark like `⟦U+202E⟧`. When this isn't empty, say so |
| `rtl` | It holds Arabic or Hebrew letters, which can change the order you see. Show the text with `direction: ltr; unicode-bidi: bidi-override` |

`trust` and `terminal` questions have only `id`, `tool`, `text`, `detail` and `kind`, `terminal` also `from` and `sub`.

`change` for `Edit` and `MultiEdit` (one part for each edit; `all` means everywhere in the file):

```json
{"file": "/home/me/project/colours.txt", "text": null, "parts": [{"before": "blue", "after": "yellow", "all": false}]}
```

For `Write`, `text` is the whole new file. For `NotebookEdit` there is also the `cell` and `how` (`replace`, `insert`, `delete`; with `delete`, `text` is `null`):

```json
{"file": "/home/me/project/a.ipynb", "text": "1+1", "parts": [], "cell": "c2", "how": "insert"}
```

A plan. `plan` is Markdown:

```json
{"id": "9f3c2a1b0d4e", "kind": "plan", "tool": "ExitPlanMode", "text": "Claude has a plan. Shall it start building?", "detail": "", "plan": "# Menu\n1. Add it", "about": "", "from": null, "sub": null, "folder": "/home/me/project", "change": null, "always": false, "rules": [], "odd": [], "rtl": false}
```

What the page couldn't show whole becomes `kind: "terminal"`, and `text` says why: `This question is too long to show here. Answer it in its terminal.`, `This change is in a file that can hold passwords or keys, so it isn’t shown here. Answer it in its terminal.`, `This plan needs its terminal.`, `This question needs its terminal.` or, before the agent has started, `It asks something before it starts. Answer it in its terminal.`

### A result

```json
{
  "n": "811c2a74-4bf5.1",
  "text": "The menu works. Shall I add a footer too?",
  "files": [{"name": "src/menu.js", "added": 42, "removed": 3}],
  "tests": {"passed": 12, "failed": 0, "ok": true, "command": "npm test"},
  "links": ["http://localhost:3000"],
  "needs": "Shall I add a footer too?",
  "asks": true,
  "since": {"n": "5a1f0c22-91de.1", "files": [], "again": ["src/menu.js"], "links": [], "tests": {"passed": 11, "failed": 1, "ok": false, "command": "npm test"}},
  "whole": true
}
```

- `null` while the agent works, after you stopped it, and after an error.
- `n` is the same as `n` of the last line in `log`, so the card can sit there.
- `files`: only changes made with Claude's own tools, also by its sub-agents. Files that a command made are not known. `added` and `removed` are `null` for notebooks. Names are inside the project folder, or whole paths.
- `tests`: the last command in this turn that clearly was a test run, or `null`. `passed` and `failed` are `null` when only the exit code says how it went. `ok` is always there.
- `needs`: the question at the end of its answer, or `null`.
- `asks`: whether its answer waits for yours. Also true when a short sentence follows the question (“Let me know.”), and false for a polite “Anything else?”.
- `since`: `null` for the first result. `files` changed now and not in the result before, `again` in both, `links` are new ones, `tests` is what the result before said.
- `whole: false` means the turn began before the part of the conversation that Koi reads, so files can be missing.
- Short answers have a result too. Show the card only when there is something in `files`, `tests`, `links` or `needs`.

## `POST /api/agents/<id>/answer`

| Body | For |
|---|---|
| `{"ask": "c5da97a52022", "yes": true}` | Yes |
| `{"ask": "…", "yes": true, "always": true}` | Yes, and don't ask again in this conversation |
| `{"ask": "…", "yes": true, "mode": "default"}` | A plan: start building and ask first. `"acceptEdits"`: accept changes. Without `mode` it is `default` |
| `{"ask": "…", "yes": false}` | No. For a plan: keep planning |
| `{"ask": "…", "yes": false, "why": "Use yarn"}` | No, and tell it why. The reason goes to the agent as a message right afterwards. Until then it is the first in `queue` |
| `{"ask": "…", "yes": true, "answers": {"Which colour?": "Red", "Which parts?": ["Menu", "Cart"]}}` | Claude's own questions |

Answer: 200 `{}`

| Status | Sentence |
|---|---|
| 400 | Answer every question first. |
| 400 | Koi can start building in two ways: ask first, or accept changes. |
| 400 | Only a plan can choose how to go on. |
| 400 | Claude Code doesn’t offer “don’t ask again” for this one. |
| 400 | That message is too long. |
| 409 | That question was already answered. |
| 409 | Koi couldn’t read that screen. Answer it with: koi attach koi-1a2b3c |

## `POST /api/agents/<id>/send`

Body: `{"id": "5d4108f9-ffa0-4a54", "text": "Add a menu", "pictures": ["0a1b2c3d4e5f.png"], "now": false}`. Only `text` is needed, and with pictures it can be `""`.

`id` is made by the page: 8 to 64 letters, numbers, `-` or `_`, a new one for each message (`crypto.randomUUID()`). **Send the same id again when you retry.** Koi never types a message a second time while it is on its way or once it arrived. It answers again how it stands.

Answer: 202, and one of these:

```json
{"queued": false, "n": null, "state": "sent"}
{"queued": true, "n": 4}
```

`queued: false`: the agent rested and has the message. `queued: true`: it works, so the message waits in `queue` under `n`. With `now: true` it is typed at once, and Claude Code reads it between two steps. Then it can't be taken back.

| Status | Sentence | `why` |
|---|---|---|
| 400 | Write a message first. | |
| 400 | That message is too long. | |
| 404 | That picture isn’t there any more. Add it again. | |
| 409 | Answer its question first. | `question` |
| 409 | It just asked a question, so your message wasn’t sent. Answer the question first. | `question` |
| 409 | This agent isn’t ready for messages yet. | |
| 409 | There is unfinished text in its terminal. Take it back or send it there first. | `draft`. `interrupt` takes it back into the page |
| 409 | Its terminal shows something else right now, so nothing was sent. Open its terminal under “…”. | `terminal` |
| 409 | Claude Code didn’t take the message. It is still in its message box. | `terminal` |
| 409 | Claude Code didn’t take that picture, so nothing was sent. | |
| 409 | There are already 50 messages waiting. | |

After any of these the message wasn't sent, so keep the text and offer Retry. Koi knows a message again that it typed but didn't send, so Retry never sends it twice.

### One message, one bubble

Claude Code changes a message when it saves it (`[Image #1]` in front, a wrapper around long text), so never compare texts. Koi finds the saved message by the time, the words, the number of pictures and the names of its own picture files. Then its line in `log` has the `id` of the message. `at` is when Claude Code saved a line, in milliseconds. Every line has it, unless Claude Code wrote no time:

```json
{"k": "you", "at": 1798846548832, "t": "What is this?", "id": "5d4108f9-ffa0-4a54", "pics": ["b4f2e2d3-e20f-0"]}
```

`pics` are the pictures of the message, for `GET /api/agents/<id>/pictures/<pic>`. Messages from a terminal have `pics` too, but no `id`. Until the line is there, the message is in `sending`:

```json
{"id": "5d4108f9-ffa0-4a54", "text": "What is this?", "pictures": ["0a1b2c3d4e5f.png"], "state": "sent", "why": "", "stuck": null}
```

| `state` | What it means | Show |
|---|---|---|
| `sending` | Koi types it now | Sending |
| `sent` | Koi pressed Enter. `why` can say what it waits for | Sent |
| `failed` | It isn't there: it was never sent, or the agent rested for 20 seconds and it never came | Failed, `why`, Retry |
| `unsure` | Koi can't know, for example a command that leaves nothing in the conversation | Not sure, `why`, Send again |

`stuck` is the `why` code of the table above.

## `POST /api/agents/<id>/sent`

For a page that got no answer to `send`. Body `{"ids": ["5d4108f9-ffa0-4a54"]}`, at most 100. Answer: 200 `{"states": {"5d4108f9-ffa0-4a54": "arrived"}}`: `queued`, one of the states above, `arrived`, or `null` when Koi never got it.

## `POST /api/agents/<id>/sent/<message id>/remove`

Body `{}`. Forgets a message that is `failed` or `unsure`. Answer: 200 `{}`, or 409 `The agent already has that message.`

## `POST /api/agents/<id>/queue/<n>/remove`

Body `{}`. Answer: 200 `{}`, or 409 `The agent already has that message.`

## `POST /api/agents/<id>/queue/<n>/edit`

Body `{"text": "Add a menu, on the left"}`. Answer: 200 `{}`, 400 as for `send`, or 409 `The agent already has that message.`

## `POST /api/agents/<id>/queue/go`

Body `{}`. Answer: 200 `{}`. Lets the queue move again after an interrupt. A new message does the same.

`held.why` and `held.text`:

| `why` | `text` |
|---|---|
| `paused` | You interrupted it, so these messages wait until you say so. |
| `question` | These messages wait until you answer its question. |
| `draft` | There is unfinished text in its terminal. Take it back or send it there first. |
| `terminal` | Its terminal shows something else right now. Open its terminal under “…”. |
| `asleep` | These wait until it wakes up. |
| `limit` | These wait until you send them. `queue/go` sends them |
| `stale` | These wait until it goes on. |
| `before` | These were still waiting when this conversation closed. They wait until you send them. `queue/go` sends them |

While `asleep.wakes` is true, nothing is typed into the agent, because any message would end Claude Code's own wait. `queue/go`, `model`, `interrupt` and `send` with `now: true` answer 409 with `why: "asleep"`.

The queue is kept on this computer, so it survives a reload and a restart of the helper. It goes away when you remove the agent. When an agent ends in any other way, for example because the computer restarted, its messages stay for 30 days and come back when you continue the conversation.

## `POST /api/agents/<id>/limit/<what>`

Body `{}`. Answer: 200 `{}`, after Koi saw on the screen that it worked, or 409 with the reason.

| `what` | What it does |
|---|---|
| `wake` | "Wake up at reset": picks Claude Code's own row "Wait here, then continue automatically" |
| `stay` | "Don't continue": ends Claude Code's wait. Messages that wait stay in the queue |
| `go` | "Continue", only after a reset that the computer slept through |

## `POST /api/agents/<id>/interrupt`

Body `{}`. Stops what the agent does now, and holds its queue. Answer: 200

```json
{"draft": "Count to 200", "pictures": ["0a1b2c3d4e5f.png"]}
```

`pictures` is only there when the draft had some: add them to the page's box too.

`draft` is text that was in its message box: a message you sent just before, or something typed in its terminal. That box is empty now, so **put the draft into the page's box**, or it is lost. `""` when there was none. A message sent with `now: true` that it hadn't read yet is different: Claude Code stops the step and goes on with that message. 409: `Answer its question first.` or `This agent is still starting.`

`POST /api/agents/<id>/stop` does the same, stops its sub-agents too, and gives the same answer.

## `POST /api/agents/<id>/mode`

Body `{"mode": "plan"}`: `default`, `acceptEdits`, `plan` or `auto`. Works while the agent works. Answer: 200 `{"mode": "default", "next": "plan"}`. `mode` is the one that is on now. `next` is the choice that still has to come, because the agent asks something, sleeps, or its terminal is busy. Koi makes that change as soon as it can. `null`: nothing has to come.

| Status | Sentence | More |
|---|---|---|
| 400 | Koi doesn’t offer that mode. | |
| 409 | Claude Code doesn’t offer that mode here. | `mode`: the one that is on |

## `POST /api/agents/<id>/model`

Body `{"model": "opus@high"}`: an `id` or a `name` from `GET /model` (see below), with an effort if you want one. For this conversation only. Answer: 200 `{"model": "Opus 5.6", "effort": "high", "next": null}`. While the agent works, the model stays as it is, and `next` is the choice that comes when it has finished.

In a long conversation Claude Code asks once more. Then nothing has changed yet, and the answer is 409:

```json
{"again": true, "error": "Your next response will be slower and use more tokens. This conversation is cached for the current model. Switching to Sonnet 5.6 means the full history gets re-read."}
```

Show that sentence, and send the same with `"sure": true` when the user agrees.

| Status | Sentence | More |
|---|---|---|
| 409 | (Claude Code's own words, as above) | `again: true` |
| 409 | Claude Code doesn’t offer that model here. | `models`: the names it has |
| 409 | Claude Code didn’t show its list of models. Open its terminal under “…”. | `why: "terminal"` |
| 409 | Koi couldn’t choose that model. Open its terminal under “…”. | `why: "terminal"` |
| 409 | Koi couldn’t see whether the model changed. Open its terminal under “…”. | `why: "terminal"` |

## `POST /api/agents/<id>/pictures`

The body is the picture itself, not JSON: PNG, JPEG, GIF or WebP, up to 10 MB. One picture for each call. Answer: 201 `{"id": "0a1b2c3d4e5f.png"}`. Then send the id with a message (`pictures`). Koi keeps a copy until the agent is removed.

| Status | Sentence |
|---|---|
| 413 | That picture is larger than 10 MB. |
| 415 | Koi can add PNG, JPEG, GIF and WebP pictures. |
| 409 | This agent already has a lot of pictures. |

## `GET /api/agents/<id>/earlier?at=<before>`

`log` holds only the newest 60 lines. This reads the ones before them from the conversation's file: `{"lines": [the same as in log], "before": 51200}`. Each answer has at least 4 of your messages when there are so many, and begins with one. Ask again with the new `before`, until it is `null`. The first lines can be ones you already have, so leave out every `n` that you know. `&sub=<id>` is for a sub-agent. 400 for a place that can't be, 404 when the chat is gone, 410 when the file can't be read.

## `GET /api/agents/<id>/pictures/<picture>`

The picture itself: one of a message (`pics` in `log`), or one that you added (its id without the ending). Only pictures of this agent, only PNG, JPEG, GIF and WebP by their content, up to 10 MB. `?download=1` saves it. 404 `Koi doesn’t know that picture.` or 410 `Image not available.`: show an "Image not available" box.

## `POST /api/agents/<id>/complete`

Body `{"kind": "command", "text": "con"}` or `{"kind": "file", "text": "src/me"}`. `text` is what follows the `/` or the `@`. Answer: 200, at most 50:

```json
{"found": [{"name": "/config", "about": "Open settings", "insert": "/config ", "screen": true}]}
{"found": [{"name": "src/my menu.js", "about": "", "insert": "@\"src/my menu.js\" ", "screen": false}]}
```

`text` may start with the `/` or the `@`. Folders end with a `/`. Commands of plugins are not in the list, but they work when you type them. `insert` is what goes into the message box. `screen: true` means the command opens a screen of its own: send it, then open its terminal and say why. 400: `Koi can complete commands and files.`

## `POST /api/agents/<id>/remove`

Closes the agent and takes it off the page. Its conversation stays with Claude Code. Every field can be left out. Answer: 200 `{}`

| Field | What it does |
|---|---|
| `tasks` | The ids of tasks that go too, such as `["t-1a2b3c"]`. Only tasks of this agent count, and those of `project` |
| `project` | The id of a project whose last agent this is. Then its other tasks in `tasks` go too, but never one that an agent still works on. When no task is left, the project leaves the page. Its folder stays |
| `only` | `true`: the agent goes because `tasks` are all it had. If it has another task by now, nothing is removed |

| Status | Sentence | More |
|---|---|---|
| 409 | Price list is still working. Stop it before you remove it. | |
| 409 | Price list has another task now, so nothing was removed. | only with `only` |

## More for an agent

| Address | Body | Answer |
|---|---|---|
| `POST /api/agents/<id>/done` | `{"done": true}` | 200 `{}`. You said that its project is done. `false` takes it back. The agent stays |
| `POST /api/agents/<id>/restart` | `{}` | 200 `{}`, when it is open again with the same conversation. 409 with the reason when it works, asks something, sleeps, or a command it started still runs |
| `POST /api/agents/<id>/subs` | `{"task": "Check the login page", "type": "Explore"}` | 202 `{}`. Asks the agent to start a sub-agent. `type` can be left out. When it is there, its entry in `subs` has `asked` (your task) and `words`: `same`, `more` (the agent added something) or `changed`. Both are `null` for one the agent started by itself |
| `POST /api/agents/<id>/subs/<sub>/send` | `{"id", "text"}` | 202, as for `send`. The agent passes the message on |
| `POST /api/agents/<id>/subs/<sub>/stop` | `{}` | 202 `{}` |
| `POST /api/agents/<id>/subs/<sub>/remove` | `{}` | 200 `{}`. Only for one that has finished. It comes back when it gets new work |
| `GET /api/agents/<id>/files/<file>` | | The file itself, by its `id` in `files`. `?download=1` saves it. 404, or 410 when it was moved or deleted |

## Alerts

| Address | Body | Answer |
|---|---|---|
| `GET /api/alerts` | | `on`, `need`, `done`, `failed`, `computer`, `name`, `sound`, `offered`, `paused` (until when, in milliseconds, or 0) and `can` (this computer can show alerts) |
| `POST /api/alerts` | the ones that change, and `"pause": true` for one hour or `false` to end it | the same as `GET` |
| `POST /api/alerts/test` | `{}` | 202 `{}` |
| `POST /api/alerts/<alert>/claim` | `{}` | `{"yours": true}` for the first page that asks. Only that one shows the alert |

News: `alerts` (the settings), `alert` (`id`, `agent`, `kind`, `title`, `text`), `quiet` (`{"agent"}`: you answered, so its alert can go) and `unshown` (`{"id"}`: the computer couldn't show a test).

## `POST /api/conversations`

Old conversations, newest first. Body `{"folder": "~/Documents/shop", "text": "menu"}`, both optional. Answer: 200, at most 100:

```json
{"conversations": [{"id": "1d12fb9e-95ed-4e97-a5d0-c253838d81e0", "title": "Blue to yellow", "last": "Then reply DONE.", "folder": "/home/me/shop", "label": "~/Documents/shop", "at": 1798656399947, "open": false, "agent": null, "waiting": 0, "why": ""}]}
```

`last` is the last thing you wrote. `waiting` is how many messages still waited when it closed. They come back into `queue` when you continue it, and wait there until you send them. Koi keeps them for 30 days. `why` is empty when it can be continued. Otherwise it says why not, and the row is off: `It is still open. Close it there first.` or `It is open in Koi.` (both with `open: true`, and `agent` is its id on the page), `Its folder is gone.` or `The page can’t use its folder. To allow it, type koi allow in it.`

## `POST /api/agents` with `resume`

Body `{"resume": "1d12fb9e-…", "mode": "default", "model": null}`. The folder comes from the conversation. Without `mode` it goes on in the mode it had, or in `default` when Koi doesn't offer that one. `model` is one of the short names of the New agent window. Answer: 201 `{"id": "koi-1a2b3c"}`. The errors are the same as for `continue`.

## `POST /api/agents/<id>/continue`

Body `{}`. "Continue in Koi", for an agent that Koi only watches. Answer: 201 `{"id": "koi-1a2b3c"}`, the new agent.

As long as the conversation is open in its other window, the answer is 409 and nothing happens:

```json
{"open": true, "agent": "41234-1798656399947", "conversation": "1d12fb9e-…", "error": "This conversation is still open in another window. Close it there first: type /exit, or close that window. Then it can go on in Koi."}
```

When the user closes that window, the agent leaves the page (`gone`). The old id still works here for as long as the helper runs. (After a restart of the helper it is 404. Then use `POST /api/agents` with `resume` and the `conversation`.) So keep the note open, and ask again every two seconds until it is 201.

| Status | Sentence | More |
|---|---|---|
| 403 | Koi can’t start agents in that folder. Use one inside your home, or run koi allow in it first. | |
| 404 | Koi can’t find that conversation. | |
| 404 | Its folder is gone, so it can’t go on. | |
| 409 | (as above) | `open: true`, `conversation`, `agent`: its id on the page |
| 400 | Koi doesn’t offer that permission mode. | |
| 400 | Koi doesn’t know that model. | |
| 409 | This conversation is already open in Koi. | `open: true`, `agent`: its id |

## `GET /api/account`

Answer: 200 `{"signedIn": true}`, `false`, or `null` when Koi can't tell.

## `GET /api/usage`

```json
{"session": {"percent": 79, "resets": 1767282300000}, "week": null, "at": 1767274500000, "key": false}
```

The event `usage` has the same data. The numbers are the `rate_limits` that Claude Code gives to its status line. `session` and `week` are `null` until an agent's first answer, and `percent` is `null` after its reset. `at` is when the last number came. `key: true` means that Claude is used with an API key, which has no such limits.

`POST /api/usage` is only for `koi statusline`, the command Koi gives its own agents as their status line. It passes the numbers on and then runs your own status line, if you have one.

## `POST /api/account/login`

Body `{}`. Answer: 201 `{"terminal": "login-1a2b3c"}`. Open a terminal at `/api/agents/login-1a2b3c/terminal`, the same as an agent’s terminal. It runs `claude auth login` and nothing else. When it says `ended`, ask `GET /api/account` again. The terminal address says 404 `That sign-in is over. Start it again.` when it was used or is too old. Closing the connection ends the sign-in. Each one opens once, within a minute, so a reload needs a new one. The text can hold a private code: never keep it. 409: `A sign-in is already open in another window.`

## Claude's rules

Only two files can be opened: `CLAUDE.md` in the Claude settings folder (`"which": "all"`) and `CLAUDE.md` in one project (`"which": "project"`, with `project`). All of these are `POST`.

| Address | Body | Answer |
|---|---|---|
| `/api/rules/read` | `which`, `project` | `state` (`file` or `missing`), `text`, `stamp`, `label`, `project`, `config`, `git`, `agentsMd`, `elsewhere`, `copies`. For a project also `every`: how many lines the rules for all projects have, or `null` when Koi can't open them. `about`: for a missing file, what the project is, `{"what", "commands": [{"does", "run"}], "folders": [{"name", "is"}]}`, only from what is there. `draft`: see below |
| `/api/rules/save` | `which`, `project`, `text`, `stamp` | 409 with `now` when the file isn't the one with that `stamp` any more |
| `/api/rules/undo` | `which`, `project`, `stamp` | The same as `read`. Puts the text from before the last save back, or takes a new file away again. 409 when the file isn't exactly what Koi saved |
| `/api/rules/projects` | `{}` | `[{"project", "name", "agents", "rules"}]`: projects with running agents first, then recent folders. `rules` says whether there is a `CLAUDE.md` |
| `/api/rules/old`, `/api/rules/old/text` | `which`, `project`, and `id` for the text | The older versions |
| `/api/rules/write` | `project` | Starts an agent that reads the project and drafts its rules. Nothing is saved in the project |
| `/api/rules/write/look` | `project` | How it goes |
| `/api/rules/write/stop` | `project` | Stops it, or lets go of a finished draft |

The three `write` addresses answer `{"draft": null}` or `{"draft": {"project", "state", "text", "why", "at", "agent", "ask", "files", "step"}}`. `state` is `reading`, `ready` or `failed`. While it reads, `ask` can hold Claude Code's own question. Kind `trust` is answered with `POST /api/agents/<agent>/answer`, and only the user may do that. Kind `terminal` needs the agent's terminal. A finished draft stays until `stop`, also after a reload.

## What an agent may do, and its model

- `POST /agents/<id>/mode {mode}` answers `{mode, next}`. `next` is the choice that still has to come: the agent is asking something, it sleeps, or its terminal is busy. It starts by itself as soon as it can. Choosing the current mode takes it back.
- `GET /model` answers `{usual, own, models: [{id, name, about, old, full, efforts}], projects: [{project, name, model}]}`. Koi asks Claude Code for the list, at most once in ten minutes, and keeps only the models of the answer. `own` is what Claude Code would choose itself. `models` is empty if there was no answer. Then `opus`, `sonnet`, `haiku` and `fable` still work.
- `POST /agents/<id>/model {model, sure?}` answers `{model, effort, next}`. `model` is an `id` or a `name` from that list, with its effort if you want one: `opus@high`. The same form works wherever Koi takes a model. An agent has `model` and `effort` of its own.
- An agent has `modeNext` and `modelNext` while a choice waits, else `null`. If one goes back to `null` and the mode or model is still the old one, it couldn't be changed.
- `POST /model {project, model}`: the model new agents start with. `project: null` is for all projects, and a folder is for that project. `model: null` takes the choice away. A project's choice also changes the agents Koi runs there: `{model, usual, changed: [{id, was}], later: [id], failed: [{id, name, why, again}]}`. Koi keeps it in `models.json` in its own folder, and never in Claude's settings.

## Files an agent made

A web page (`.html`) runs its own scripts and forms in a box of its own: no cookies, no way to Koi's page, and no network except Google Fonts. Every other file runs nothing.

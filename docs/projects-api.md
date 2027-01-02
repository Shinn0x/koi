# The addresses for starting projects, and their boards

This goes on from `docs/api.md`. The same rules hold: `POST` takes and gives JSON, an error is `{"error": "<a sentence for the user>"}` with more fields for the code, and every text is plain text.

**Many errors here have `field`.** It names the field in the form that the sentence belongs beside: `idea`, `folder`, `name`, `url`, `who`, `text`, `title`, `detail`, `owner`. Without `field`, show the sentence for the whole window.

Errors that every address here can give, besides those in `docs/api.md`:

| Status | Sentence | More |
|---|---|---|
| 404 | Koi doesn’t know that project. | |
| 404 | That task isn’t on the board any more. | `project`: the board now |
| 404 | That unfinished project is gone. | |
| 409 | The board changed in the meantime. Look at it, then try again. | `why: "rev"`, `project`: the board now |
| 507 | Koi couldn’t save that. Is the disk full? | nothing was changed |

## The big picture

1. `POST /api/projects/plan` starts a planning agent and gives a **draft**.
2. Follow the draft through `draft` news. The agent's questions are in the agent itself (`asks`), and are answered with `POST /api/agents/<id>/answer`, as always.
3. `change` as often as you like, then `approve`, then `create`. Out of that comes a **project**, which has the board.
4. A folder on this computer: `POST /api/projects/open`. A Git address: `POST /api/projects/copy`, follow the **copy**, then `open` with its folder.

## `GET /api/projects`

Everything at once. 200:

```json
{"projects": [], "drafts": [], "copies": [], "trouble": [], "place": "~/Projects"}
```

`projects`, `drafts` and `copies` are lists of the shapes below, newest first. `place` is a good first value for "Where should it go?". `trouble` is a list of sentences about saved files that Koi can't open and that aren't a board, for example `Koi couldn’t open an unfinished project. Its file is kept as d-1a2b3c.json.broken-1798656399947.` Mostly it is empty.

## News on `GET /api/events`

| Event | Data |
|---|---|
| `draft` | A whole draft. When it is over: `{"id": "d-1a2b3c", "state": "gone", "project": null}`. `project` is the id of the project when it was created, or `null` when it was thrown away |
| `copy` | A whole copy. When it leaves the list: `{"id": "0a1b2c3d4e5f", "state": "gone"}` |
| `project` | A whole project, new or changed |
| `projectGone` | The id of a project that was forgotten, as text: `"p-1a2b3c4d"` |

`/events` begins with `all` (the agents), as before, and sends it again when a page fell behind. **Each time `all` comes, ask `GET /api/projects` too.** Only what changes after that comes as news.

Agents get two more fields:

| Field | What it is |
|---|---|
| `draft` | The id of the draft it plans for, or `null`. Its island opens the New window |
| `task` | `{"project": "p-1a2b3c4d", "id": "t-1a2b3c", "title": "Order form"}`, the task it has now, or `null` |

A planning agent only plans. For it: `answer` with `yes` to its plan is 409 `Approve this plan in the New window.` with `draft`; `mode`, `restart` and `subs` are 409 `This agent only plans. It can’t do that.`; a "no" to its plan with `why` is the same as `change`. Its permission questions never reach the page: Koi has already said no.

## A draft

```json
{
  "id": "d-1a2b3c",
  "state": "planned",
  "idea": "A website where I show my harbor photos",
  "kind": "website",
  "model": null,
  "ask": true,
  "agent": "koi-1a2b3c",
  "said": null,
  "step": null,
  "plan": {
    "text": "# Harbor Prints\n…",
    "seen": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
    "name": "Harbor Prints",
    "summary": "A small website that shows harbor photos.",
    "features": ["A gallery of 12 harbor photos"],
    "stack": ["Pages: plain HTML and CSS"],
    "tasks": [{"title": "Home page", "detail": "One big photo, one sentence and a link to the gallery."}],
    "trouble": null
  },
  "at": 1798656399947,
  "rev": 1798656412310
}
```

`rev` is higher with every change, also after a restart of the helper. An answer can arrive after newer news: keep the one with the higher `rev`.

| `state` | What happens, and what the page shows |
|---|---|
| `thinking` | The agent works: on its questions, the plan, or your changes. `plan` can hold the plan from before |
| `asking` | It has a question. It is in the agent's `asks`: `question`, `trust` or `terminal` |
| `said` | It rests without a plan. `said` is the last thing it wrote. Show it, and answer with `change` |
| `planned` | The plan is there. Also when its agent has closed since, or the computer was restarted |
| `closed` | Its agent closed before the plan was ready. `resume` goes on, or start again with `replace` |
| `approved` | You approved it. Now the name and place. Nothing was made yet |
| `creating` | Koi makes the project. `step` is `files`, `commit` or `move` |
| `gone` | Only as news, see above |

- `agent` is `null` when it isn't running. `model` is one of the short names, or `null` for your usual one.
- `plan` is `null` before the first plan. `text` is all of it, and that is what gets saved. The other fields are what Koi read from it, so the board will hold exactly `tasks`.
- `seen` goes back with `approve`.
- `plan.trouble` is `null`, or why there are no good tasks. Then `tasks` is `[]`:

```json
{"why": "none", "text": "Koi couldn’t find the tasks in this plan"}
{"why": "many", "text": "This plan has more than 40 tasks"}
```

Then offer "Ask for the task list" (`change` with `list`) and "Use it without tasks" (`approve` with `empty`).

### `POST /api/projects/plan`

Body `{"idea": "…", "kind": "website", "model": null, "ask": true, "replace": null}`. Only `idea` is needed. `kind` and `model` are those of the New agent window, `null` for general and your usual model. `ask: false` skips the questions. `replace` is the id of a draft that this one takes the place of ("Back to my idea"): its agent closes and it goes away, but only when the new one started.

201 `{"draft": {…}}`, in the state `thinking`.

| Status | Sentence | More |
|---|---|---|
| 400 | Write a sentence or two about your idea first. | `field: "idea"` |
| 400 | That idea is too long. | `field: "idea"` (20,000 letters) |
| 400 | Koi doesn’t know that kind of project. | |
| 400 | Koi doesn’t know that model. | |
| 409 | There are already 20 unfinished projects. Throw one away first. | |
| 500 | Koi can’t find Claude Code. Install it, then run the Koi installer again. | |

### `POST /api/projects/drafts/<id>/…`

| Address | Body | Answer |
|---|---|---|
| `change` | `{"text": "Leave out the contact page"}` or `{"list": true}` | 200 `{"draft"}`, `thinking` |
| `approve` | `{"seen": "<plan.seen>", "empty": false}` | 200 `{"draft"}`, `approved` |
| `create` | see below | 201 `{"project"}` |
| `resume` | `{}` | 200 `{"draft"}`, `thinking`. "Go on", when it is `closed` |
| `stop` | `{}` | 200 `{"draft"}`. Closes the agent and keeps the draft |
| `drop` | `{}` | 200 `{}`. Throws the draft away and closes its agent |

`change` works while it is `planned`, `said`, `closed` or `approved`. A closed agent is opened again with the same conversation. `list: true` asks for the task list in Koi's own words.

| Address | Status | Sentence | More |
|---|---|---|---|
| `change` | 400 | Write what should change first. | `field: "text"` |
| `change` | 400 | That message is too long. | `field: "text"` |
| `change` | 409 | The agent is still working on it. Wait for the plan. | |
| `change` | 409 | Answer its question first. | `why: "question"` |
| `approve` | 409 | There is no plan yet. | |
| `approve` | 409 | The agent is still changing the plan. Wait for the new one. | |
| `approve` | 409 | The plan changed while you were reading. This is the new one. | `why: "changed"`, `draft` |
| `approve` | 409 | Koi couldn’t find the tasks in this plan. | `why: "tasks"`. Send `empty: true` to go on without |
| `resume` | 409 | Its agent is still there. | |
| all | 409 | Koi is making this project right now. | |

### `POST /api/projects/place`

Ask this while someone types the name and place, for a new project and for a copy. It changes nothing. Body `{"folder": "~/Projects", "name": "Harbor Prints", "copy": false}`: `folder` is where it should go, `name` is the project's name, not the folder's. `copy: true` for a Git address: then the folder keeps capitals and dots, like `My.Repo`. 200:

```json
{"ok": true, "target": "~/Projects/harbor-prints", "field": null, "why": "", "who": {"name": "Mia", "email": "mia@example.com"}, "git": true, "free": 41.2}
```

- `target` is where the project will be. Always show it: `Koi will create ~/Projects/harbor-prints`. It is `null` when there is none.
- `ok: false`: `why` is the sentence for `field` (`folder` or `name`).
- `who` is the name and email that Git knows, or `null`. Then show the two fields and send `who` with `create`. A copy doesn't need it.
- `git: false`: Git isn't installed. `free` is in GB, or `null`.

The sentences: `Give the project a name.`, `That name has no letters or numbers that a folder can have.`, `This folder already has files in it. Choose another name.`, `There is already a file with that name. Choose another name.`, `~/Projcts doesn’t exist.`, `That is a file, not a folder.`, `The page can use folders inside your home, but not hidden ones.`, `You don’t have access to create a folder here. Choose another place.`

When only the last part of `folder` is missing, Koi makes it too, so `~/Projects` is fine on a new computer.

### `POST /api/projects/drafts/<id>/create`

Body `{"folder": "~/Projects", "name": "Harbor Prints", "who": null}`. `folder` and `name` as for `place`, `who` is `{"name", "email"}` when Git has none.

It can take a while, because your own Git hooks and signing run. Follow `step` through the news. 201 `{"project": {…}}`. If something fails, nothing is left behind and the draft is `approved` again.

| Status | Sentence | More |
|---|---|---|
| 400, 403, 404, 409 | (those of `place`) | `field` |
| 400 | Git needs a name and an email for its commits. | `field: "who"` |
| 400 | Write the name that your commits should show. | `field: "who"` |
| 400 | Write an email address, like name@example.com. | `field: "who"` |
| 409 | Approve the plan first. | |
| 409 | Git isn’t installed on this computer. Install it, then try again. | |
| 409 | Git couldn’t make the first commit: … | `why: "commit"`, with Git's own reason |
| 507 | There is less than 500 MB free on this disk. Make some room first. | |
| 500 | Koi couldn’t create the project: … | with the computer's reason |

## A project

```json
{
  "id": "p-1a2b3c4d",
  "rev": 7,
  "name": "Harbor Prints",
  "kind": "website",
  "folder": "/home/me/Projects/harbor-prints",
  "label": "~/Projects/harbor-prints",
  "git": true,
  "plan": true,
  "github": null,
  "mode": null,
  "model": null,
  "review": "f-0123456789",
  "archived": null,
  "trouble": null,
  "tasks": [],
  "at": 1798656399947
}
```

| Field | What it is |
|---|---|
| `rev` | Goes up with every change of the board. Send the one you see with every change |
| `git` | The folder uses Git |
| `plan` | The folder has a `docs/PLAN.md` |
| `github` | `null`, or `{"url": "https://github.com/harbor-kim/harbor-prints", "owner": "harbor-kim", "name": "harbor-prints", "public": false, "sent": true}`. `sent: false`: it exists on GitHub, but it is still empty. Offer "Send again" |
| `mode`, `model` | What its agents may do and their model, or `null`. See the end of this page |
| `review` | Its id for the addresses in `docs/review-api.md`, or `null` |
| `archived` | `null`, or `{"at", "commit", "summary"}` when it is in the archive. See `docs/finish-api.md` |
| `at` | When it was made |

`trouble` is `null`, or one of these. `text` is the sentence to show:

| `why` | `text` | What can be done |
|---|---|---|
| `earlier` | Koi opened an earlier save. The newest one was damaged. Check the last thing you changed. | Everything. `seen` takes the note away |
| `broken` | These tasks can’t be opened. Their saved file is damaged. | `rebuild` (when `plan` is true), `forget`. `tasks` is `[]`. `folder` can be `null`: then `rebuild` needs one |
| `newer` | These tasks were saved by a newer Koi. Update Koi to change them. | Look only |
| `moved` | There is no folder here any more. Your tasks are safe. | `find`, `forget`, and changing tasks, but not starting them |

### A task

```json
{
  "id": "t-1a2b3c",
  "title": "Price list",
  "detail": "Sizes and prices come from one file you can edit.",
  "docs": [{"id": "d-4f0c2a9b11de", "name": "Price list.pdf", "size": 48213}],
  "col": "doing",
  "agent": {"id": "koi-1a2b3c", "sid": "1d12fb9e-95ed-4e97-a5d0-c253838d81e0", "name": "Price list", "state": "work", "now": true},
  "from": "8c5f0e2f6a…",
  "turns": 0,
  "wait": null,
  "note": "",
  "at": 1798656399947
}
```

| Field | What it is |
|---|---|
| `col` | `todo`, `doing`, `review` or `done` |
| `agent` | `null` before it is started. It stays on the card when the agent leaves |
| `from` | The commit when it was started, or `null` |
| `turns` | How often its agent finished |
| `wait` | `{"id", "name"}` of the agent it waits for, or `null`. Only in `todo` |
| `note` | One line about what came out, or the last step of an agent that closed. `Changed gallery.html and 2 more files`, `Edited prices.html`. When its agent couldn't start, the task is back in `todo` and this says why |
| `at` | When it came into this column |

`agent.state`:

| `state` | In words |
|---|---|
| `starting` | It opens |
| `work` | Working |
| `need` | It has a question |
| `rest` | It rests. In `review`: Finished |
| `asleep` | A usage limit stopped it, and it goes on by itself |
| `limit` | A usage limit stopped it, and it won't go on by itself |
| `stopped` | You stopped it, or an error did. In `doing`: "Stopped", with **Go on** and **Back to To do** |
| `closed` | It isn't running. In `doing`: "Its agent closed", with the same two. In `done`: "Its agent has left" |

What it does right now (`doing`, `since`, `asks`) is in the agent with the same `id`. `now: false` means that this agent has another task by now.

**How a task moves:** `start` brings it to `doing`. Koi moves it to `review` when its agent finished and its tests have ended, and back to `doing` when you write to that agent. Only `move` brings it to `done`.

### `POST /api/projects/<id>/…`

Each gives 200 `{"project": {…}}` when nothing else is said.

| Address | Body | |
|---|---|---|
| `tasks` | `{"rev", "title", "detail", "docs"}` | 201. Adds a task at the end of To do. `detail` can be empty. `docs`: the ids of up to 10 documents, or nothing |
| `find` | `{"folder": "~/new/place"}` | The folder was moved |
| `forget` | `{"agents": ["koi-1a2b3c"]}` | 200 `{"removed": ["koi-1a2b3c"]}`. Takes the board off the page, and closes the agents named in `agents`. One that still works, or has a task in another project, stays. `removed` says who left. Without `agents`, nobody closes. The project's folder stays as it is |
| `rebuild` | `{"folder": null}` | Only when `trouble.why` is `broken`: a new board from `docs/PLAN.md`, with every task in To do. The damaged file is kept |
| `seen` | `{}` | Takes the `earlier` note away |
| `adopt` | `{"rev", "agent": "koi-1a2b3c"}` | Makes a task of an agent that already works in this folder. Nothing is typed to it. `POST /api/projects/open` with `agents: true` does this for all of them |

| Address | Status | Sentence | More |
|---|---|---|---|
| `tasks`, `edit` | 400 | Give the task a title. | `field: "title"` |
| `tasks`, `edit` | 400 | That title is too long. | `field: "title"` (200 letters) |
| `tasks`, `edit` | 400 | That text is too long. | `field: "detail"` (5,000 letters) |
| `tasks`, `edit` | 400 | A task can have up to 10 documents. | `field: "docs"` |
| `tasks`, `edit` | 410 | One of the documents isn’t there any more. Take it out and add it again. | `field: "docs"`, `gone`: their ids |
| `tasks` | 409 | There are already 500 tasks on this board. | |
| all that change a board | 409 | (the sentence of `trouble`) | `why`: `broken` or `newer`, `project` |
| `find`, `rebuild` | 404 | ~/x doesn’t exist. | `field: "folder"` |
| `find`, `rebuild` | 403 | The page can use folders inside your home, but not hidden ones. | `field: "folder"` |
| `find` | 409 | That folder’s tasks are in Koi already. | `field: "folder"`, `project`: that one |
| `rebuild` | 409 | These tasks can be opened, so Koi leaves it as it is. | |
| `rebuild` | 409 | Koi couldn’t find tasks in docs/PLAN.md. | |

### `GET /api/projects/<id>/agents`

Who can do the next task. The page asks again when an agent or a task changed.

```json
{"agents": [{"id": "koi-1a2b3c", "name": "Order form", "free": true, "asks": false, "left": null, "percent": 12, "task": null, "tidy": true}], "best": "koi-1a2b3c"}
```

`free`: it can begin now. `asks`: its last answer ends with a question to you, so it isn't free until you write to it, or mark that work as done. `left`: something of it still waits for you, `review` (a task in Review) or `changes` (work in its copy that isn't merged, or Koi can't tell). `percent`: how full its chat is, or `null`. `task`: what it does now. `tidy`: it had tasks, all are done, and nothing is left, so **Tidy up** lists it. `best`: the one Koi suggests: free, and no task waits for it. Those with nothing left come first, then those whose chat is less than 60% full. `null`: nobody is free.

### `POST /api/projects/<id>/tasks/<task>/…`

| Address | Body | |
|---|---|---|
| `edit` | `{"rev", "title", "detail", "docs"}` | An agent that already has the task doesn't see the change. Without `docs` the documents stay as they are |
| `start` | `{"rev", "agent": null, "together": false, "mode": "default", "model": null, "copy": true}` | From `todo`. Without `agent`, a new agent gets it. `agent` is the id of one that rests in the same folder. The new one works in its own copy of the project if the folder can have one, `copy: false` for the folder itself. An agent that has its own copy, with nothing in it that isn't merged, first gets the newest commit of your project there (only `merge --ff-only`) |
| `wait` | `{"rev", "agent": "koi-1a2b3c"}` | From `todo`. The task starts by itself when this agent is free, also with no page open. `agent: null`: it doesn't wait any more. The task has `wait: {"id", "name"}` or `null`. If that agent closes, `wait` goes and `note` says why. Several tasks can wait for one agent, and begin in the order of the board |
| `go` | `{"rev"}` | "Go on", for `stopped` and `closed` in `doing`. Opens the same conversation again |
| `back` | `{"rev", "text": "The photos open too small"}` | "Send back", from `review`. The same agent gets the message, also when it has closed |
| `move` | `{"rev", "to": "done"}` | `todo`, `review` or `done`. "Mark done" is `done`. `todo` takes the agent off the card |
| `order` | `{"rev", "before": "t-1a2b3c"}` | Your own order. `before` is the task that comes right after it, or `null` for the end |
| `remove` | `{"rev"}` | The agent stays. To remove both, use `POST /api/agents/<id>/remove` with `only` (`docs/api.md`) |
| `restore` | `{"rev"}` | Undo of `remove`: the same task in the same place, with its agent. Until Koi is restarted |

| Address | Status | Sentence | More |
|---|---|---|---|
| `start` | 409 | Price list is still being worked on in this folder. Two agents can overwrite each other’s files. | `why: "together"`, `agents: [{"id", "name", "task"}]`. Send it again with `together: true` to start anyway. For an agent without a task the sentence says `… is still working in this folder. …`. Only for agents without their own copy |
| `start` | 409 | This task isn’t in To do any more. | `project` |
| `start`, `wait` | 409 | That agent works in another folder. | |
| `start`, `wait` | 404 | That agent has closed. | |
| `start` | 409 | Koi couldn’t bring the newest work of your project into this agent’s copy, so it didn’t start. Choose a new agent for this task. | Nothing in the copy changed |
| `start` | 409 | Order form asked you something. Answer it first, or choose another agent. | `why: "asks"` |
| `start` | 409 | That agent isn’t free. Choose one that rests, or start a new one. | |
| `start` | 409 | That agent is asleep because of a usage limit. Choose another one. | |
| `start`, `go`, `back` | 404 | There is no folder here any more. Your tasks are safe. | `why: "moved"` |
| `start` | 400 | Koi doesn’t offer that permission mode. | |
| `start` | 400 | Koi doesn’t know that model. | |
| `go` | 409 | Its agent is still there. | |
| `go` | 409 | This task isn’t in Doing any more. | `project` |
| `back` | 400 | Write what should change first. | `field: "text"` |
| `back` | 409 | This task isn’t in Review any more. | `project` |
| `back`, `go` | 409 | Its agent works on Order form now. Wait until that is finished. | |
| `move`, `remove` | 409 | Its agent is still working. Stop it first. | `why: "working"` |
| `move`, `remove` | 409 | Its agent is asleep and goes on later. Choose “Don’t continue” first. | `why: "asleep"` |
| `move` | 400 | Koi doesn’t know that column. | |
| `move` | 409 | This task has no agent yet. Start it first. | for `review` |

**The first agent in a new project asks if you trust the folder.** Claude Code asks this once for every Git project, also for one that Koi just made. The task is then in `doing` with `agent.state: "need"`, and the question is a `trust` question in the agent's `asks`. Koi never answers it, so show it clearly.

`start`, `go` and `back` can also give the sentences of `POST /agents`, `continue` and `send`. Then the task is where it was.

## Documents for tasks

A document arrives before its task: the page sends the file, gets an id, and names the id in `docs` when it adds or edits a task. In a task, `docs` is a list of `{"id", "name", "size"}`.

| Address | What it does |
|---|---|
| `POST /api/projects/docs?name=<file name>` | The body is the file itself, up to 10 MB. 201 with `{"id", "name", "size", "kind"}`. 415 when the name is one that can hold passwords or keys, 400 when the file is empty or has no name, 413 when it is too large |
| `GET /api/projects/docs/<id>` | The file, with the same safety rules as an agent's files. 410 when it isn't there any more |

Koi keeps the copies in `documents/` in its state folder. The settings of Koi's own agents allow `Read` there and nothing else. A copy that no board names is deleted after a week.

## `POST /api/projects/look`

About a folder on this computer, before opening it. Body `{"folder": "~/Documents/shop"}`. Koi only looks. For the list of folders and Browse there is still `POST /api/folders`. 200:

```json
{"folder": "~/Documents/shop", "git": true, "project": null, "brings": {"claude": ["settings.json"], "mcp": true, "instructions": true, "submodules": ["lib/x"]}, "working": [{"id": "koi-1a2b3c", "name": "Price list", "task": null}]}
```

`project` is the id of the board it already has. `brings` is what the folder has for Claude, by name only: files in `.claude/`, a `.mcp.json`, a `CLAUDE.md`, and linked projects. `working` are agents that work there now. Errors: the 403 and 404 of `find`, and 409 `That is a file, not a folder.`, all with `field: "folder"`.

## `POST /api/projects/open`

Body `{"folder": "~/Documents/shop", "task": "", "kind": null, "mode": "default", "model": null, "together": false, "copy": true}`. Only `folder` is needed. Koi changes none of your files. For an agent's own copy it adds one line to Git's private list, `.git/info/exclude`.

201 `{"project": {…}, "agent": null}`. When the folder already has a board, that one comes back, with 200. With `task`, it is put on the board and a new agent starts with it: `agent` is its id. The first line is the title, the rest is the detail.

Errors: those of `look` and `start`. Nothing was made then.

## A copy

```json
{
  "id": "0a1b2c3d4e5f",
  "state": "copying",
  "url": "https://github.com/harbor-kim/tide-times",
  "name": "tide-times",
  "folder": "~/Projects/tide-times",
  "step": "receive",
  "percent": 62,
  "mb": 38.0,
  "free": 41.2,
  "why": null,
  "hint": null,
  "said": null,
  "signin": false,
  "brings": null,
  "at": 1798656399947,
  "rev": 1798656412310
}
```

`rev` works as in a draft.

| `state` | |
|---|---|
| `copying` | `step`: `connect`, `receive` (files arrive), `join` (Git puts them together), `files` (they are written). `percent` is `null` while it connects |
| `done` | It is in `folder`. `brings` is as in `look`. Show it, then `POST /api/projects/open` with that `folder`, which takes the copy off the list |
| `failed` | `why` and `hint` are the sentences. `said` is what Git wrote, or `null`. `signin: true`: it may be a private GitHub project, so offer the GitHub sign-in. Nothing is left on the disk |
| `cancelled` | Nothing is left on the disk |
| `gone` | Only as news |

Copies are not kept when the helper restarts. A half one is cleaned up then.

### `POST /api/projects/copy`

Body `{"url": "https://github.com/harbor-kim/tide-times", "folder": "~/Projects", "name": "tide-times"}`. Without `name`, the last part of the address. 202 `{"copy": {…}}`.

| Status | Sentence | More |
|---|---|---|
| 400 | Paste the address of the project first. | `field: "url"` |
| 400 | That isn’t the address of a Git project. It looks like https://github.com/name/project or git@github.com:name/project. | `field: "url"` |
| 400 | Koi copies projects from https:// and ssh addresses only. | `field: "url"` |
| 400 | This address has a password or key in it. Take it out, and sign in to Git on this computer instead. | `field: "url"`. Don't keep the address |
| … | (those of `place`) | `field` |
| 409 | Git isn’t installed on this computer. Install it, then try again. | |
| 409 | Koi already copies three projects. Wait for one of them. | |
| 507 | There is less than 500 MB free on this disk. Make some room first. | |

### `POST /api/projects/copies/<id>/cancel` and `…/drop`

Body `{}`. `cancel`: 200 `{"copy": {…}}`, `cancelled`, or `done` when it was already whole. `drop`: 200 `{}`, takes one that is over off the list and leaves the files. 404 `That copy is gone.`, and for `drop` 409 `It is still copying. Cancel it first.`

## GitHub

Koi uses GitHub's own program, `gh`, and never sees the sign-in.

### `GET /api/github`

```json
{"state": "ready", "owners": [{"name": "harbor-kim", "you": true}, {"name": "pier-studio", "you": false}], "why": ""}
```

`state`: `missing` (`gh` isn't installed), `signed out`, or `ready`. `owners` is empty unless it is `ready`. When GitHub didn't answer, it is `ready` with no owners, and `why` is `GitHub didn’t answer. Check your internet connection, then try again.` It can take a few seconds.

### `POST /api/github/login`

Body `{}`. 201 `{"terminal": "login-1a2b3c"}`, exactly like `POST /api/account/login`: open its terminal, and ask `GET /api/github` again when it says `ended`. 409: `A sign-in is already open in another window.`, or `Koi needs GitHub’s program gh for this. Get it from cli.github.com.` with `why: "missing"`.

### `POST /api/projects/<id>/github/look`

Body `{}`. What would be sent. Asks only this computer. 200:

```json
{"name": "harbor-prints", "commits": 1, "files": ["CLAUDE.md", "README.md", "docs/PLAN.md", ".gitignore"], "count": 4, "branch": "main"}
```

`files` holds the first 200, `count` is how many there are. The 409 answers of `github` below come here too, so ask before you show the form.

### `POST /api/projects/<id>/github`

Body `{"owner": "harbor-kim", "name": "harbor-prints", "public": false}`. Only exactly `true` makes it public. 201 `{"project": {…}}` with `github.sent: true`. It takes a few seconds, or longer for a big project.

To send again after it stopped halfway, send `{"again": true}`. That never makes a second repository.

| Status | Sentence | More |
|---|---|---|
| 400 | A repository name can have letters, numbers, dots, dashes and underscores. | `field: "name"` |
| 400 | Choose who owns it. | `field: "owner"` |
| 409 | harbor-kim already has a repository with this name. Choose another one. | `field: "name"` |
| 409 | Koi needs GitHub’s program gh for this. Get it from cli.github.com. | `why: "missing"` |
| 409 | Sign in to GitHub first. | `why: "signed out"` |
| 409 | This project is already on GitHub. | `why: "there"` |
| 409 | This project already has an address to send to: … | `why: "origin"` |
| 409 | This project doesn’t use Git yet. | `why: "nogit"` |
| 409 | There is nothing to send yet. Make a first commit. | `why: "empty"` |
| 409 | A file that can hold passwords or keys is in this project’s history, so Koi didn’t send it: .env | `why: "secret"`, `files` |
| 409 | Koi is already sending this project. | |
| 409 | There is nothing to send again. | for `again` |
| 502 | GitHub didn’t make the repository: … | nothing was made |
| 502 | Koi can’t see whether GitHub made the repository. Look at github.com before you try again. | `why: "unknown"` |
| 502 | The repository exists, but it is still empty. Your files are safe on this computer. | `why: "half"`, `said`: what Git wrote, `project` with `github.sent: false` |

## What the agents of a project may do

A project has `mode` (`default`, `acceptEdits`, `auto`, or `null` when nothing was chosen) and `model` (a short name, or `null` for the same as all projects). `GET /projects` has `usual`, the model for all projects.

`POST /projects/<id>/mode {rev, mode}` sets it for the agents Koi runs there and for new ones: `{project, changed: [{id, was}], later: [id], failed: [{id, name, why}]}`. An agent that plans goes on planning.

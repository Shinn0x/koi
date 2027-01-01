# Review, tests, commit, merge and undo: what the helper can do

The code is in `helper/repo.py`, `review.py`, `comments.py`, `run.py`, `change.py` and `copies.py`, with tests. This page says what each function needs, what it gives, and what it can refuse. The examples are real output.

## The addresses

All start with `/api`. Refusals are `{"error": sentence, "why": …, …}` as below. What an address gives is named after the function that makes it.

| Address | Body | Answer |
|---|---|---|
| `GET /agents/<id>/changes?since=<state>` | | the list of changes, and `project`, `reviewed`, `comments` (the conversation about them), `test`, `preview` (`{"cmd", "last"}` or `null`; `last` of `test` only if it belongs to exactly these files), `scripts` (names), `busy`, `behind` (names of your open files in the main folder that the agent's copy doesn't have, at most 20). A refusal has `project` too, so that **Turn on Git** knows where |
| `GET /agents/<id>/changes/file?state=&path=&since=&long=1` | | one file |
| `GET /agents/<id>/changes/picture?state=&path=&side=old\|new` | | the bytes |
| `POST /agents/<id>/viewed` | `{state, path, on}` | `{}` |
| `POST /agents/<id>/reviewed` | `{state}` | Looks good: `{"reviewed"}` |
| `POST /agents/<id>/comments` | `{state, comments}` | 202 `{"comments", "reviewed"}`, after the message went to the agent. When the message can't be sent, nothing is kept |
| `POST /projects/<id>/{commit,merge,undo,git}/look` | as in "look, then click" | `{"facts", "seen", "stop"}` |
| `POST /projects/<id>/{commit,merge,undo,git}/go` | the same, and `seen` | the result |
| `POST /projects/<id>/who` | `{name, email}` | `{}`: the name for commits, for this project only |
| `GET /projects/<id>/undone` | | the backups |
| `GET /projects/<id>/copies` | | `{"copies": […], "include": bool, "private": [names]}`: `private` are the ignored files such as `.env` that a new copy would get with `include` |
| `POST /projects/<id>/copies/<name>/look`, `…/go` | `{}`, `{seen}` | removing one copy: `facts` has `{"name", "branch", "path", "ignored": [names]}` |
| `POST /projects/<id>/include` | `{on}` | `{}` |
| `POST /projects/<id>/commands` | `{kind: "test"\|"preview", cmd}` | `{}` |
| `GET /projects/<id>/runs` | | `{"test": run or null, "preview": run or null}` |
| `POST /projects/<id>/runs/{test,preview}` | `{agent}` or `{"folder": true}` | 202 `{"run"}` |
| `POST /projects/<id>/runs/stop` | `{run}` | `{"run"}` |

`<id>` of a project is what `changes` gives as `project`. It is there for every folder with an agent, also without a task board: `f-` and letters made from the folder's path. A board keeps the same one as `review` in its own view, also when its folder moves. The addresses take a board's `p-…` too.

A run is `run.view()` with `agent` (the id, or `null` for the project's folder). Keys in its lines are shown as `•••`: the values from the folder's `.env` files, and words that look like a key.

News: `changes` `{"agent", "changed"}` when the files of an agent are different. `runLine` `{"project", "kind", "run", "lines": [texts], "count"}` at most four times a second, with the last 200 lines of a program that prints more than that. `count` is how many lines there were up to here, and a run has it too: a page that got the run itself skips news with the same or a smaller `count`. `runState` `{"project", "kind", "run": the run, "last"}` when it starts, answers, gets a `why`, or ends.

One of `copies`, the ones in use first:

```json
{"agent": "koi-3fa9c1", "name": "Cart fix", "copy": "koi-3fa9c1", "sid": "1d12fb9e-…", "path": "/home/you/shop/.claude/worktrees/koi-3fa9c1", "branch": "worktree-koi-3fa9c1",
 "from": "4c8bc7db…", "head": "295c7959…", "dirty": 2, "merged": "no", "gone": false, "running": true}
```

- `copy` is the `<name>` for the addresses, `name` is the agent's. `agent` is `null` when it has closed; then resume it with `sid`.
- `dirty`: files that aren't committed. `null`: Koi can't tell. `merged`: `yes` also when there is nothing to merge, `undone` when you undid the merge. `gone`: only the branch is left.
- Only copies that Koi started are listed (`koi-…`).

Removing one: `ignored` are the ignored files that go with it, private ones first, at most 200, and `more` counts the rest. `branch` or `path` is `null` when it is gone already. Result: `{"name"}`. `stop`: "An agent still works in this copy. Close it first.", "This copy is locked: …. Koi leaves it alone.", "The agent switched to another branch in this copy, so Koi leaves it alone.", "The work in this copy isn’t merged yet.", "You undid the merge of this copy. You need it to merge that work again.", "Koi can’t tell if this copy has open changes. …", "This copy has changes that aren’t committed. Merge them or undo them first.", "There is another Git project inside: …. Move it away first." `failed`: "Git didn’t remove this copy.", "The copy is removed, but Git kept its branch." 404 "Koi doesn’t know that copy."

`include` with `on` writes the names in `private` into `.worktreeinclude`, between two lines of Koi's own. `false` takes only those out. Refused: 409 "There are no private files here that a copy would miss.", "Someone changed Koi’s lines in .worktreeinclude. Take them out by hand, then try again.", and one for a file that is a link.

Every agent in the news has:

| Field | |
|---|---|
| `copy` | `{"name", "branch", "path"}` or `null`: its own copy of the project. `folder` stays the project's folder |
| `changed` | `{"state", "files": 9, "add": 32, "cut": 8, "reviewed": "never\|asked\|ok\|changed"}`, or `null` when nothing changed, or nothing is known yet |

**Own copies.** `POST /agents`, `POST /projects/open` and a task's `start` take `copy`: `false` for no copy. Otherwise a new agent gets its own copy when the folder is the main folder of a Git project with a first commit. Two agents with their own copies don't disturb each other, so `why: "together"` is only for agents without one. An agent that starts with `koi` in a terminal works in the folder itself, and so does every agent when Claude Code is older than 2.1.133.

- In a folder you didn't trust yet, the agent first shows Claude's own question (`ask.kind: "trust"`). After your yes it goes on with the same id and task. After a no it is gone.
- When Claude Code can't start in a copy, the agent has `failed`: a sentence with what it said. **Restart** (`POST /agents/<id>/restart`) tries again. If a task started it, the agent goes away instead, the task is back in To do, and its `note` has the sentence.

## What the caller passes

```python
project = repo.Project(id, folder, state, read, change, agent)
```

| | |
|---|---|
| `id` | the project's id, letters, digits, `-` and `_`, at most 64. It names Koi's own folders for snapshots and backups, so it must stay the same |
| `folder` | the project's folder |
| `state` | Koi's state folder, `~/.local/state/koi`. It must exist |
| `read()` | gives the project's saved file as a dict |
| `change(how)` | calls `how(dict)`, which changes the dict in place, and saves it. It must be safe when two threads call it |
| `agent(id)` | gives a `repo.Agent`, or `None` when it has closed |

```python
repo.Agent(id='koi-3fa9c1', folder='/home/you/shop/.claude/worktrees/koi-3fa9c1', sid='1d12fb9e-…', name='Cart fix', base=None, busy=False)
```

- `folder`: where the agent works, its own copy or the project's folder.
- `sid`: Claude's id of the conversation. Reviews are saved under it, because the agent's id changes when it is resumed.
- `base`: only for an agent **without** its own copy: the commit where its task began (`from` in milestone 3's board). Without it, only open changes are shown.
- `busy`: it works right now. Undo of open changes then says no.

Saved in the project's file, all plain JSON:

| Key | What |
|---|---|
| `reviews` | `{"<sid>": {"is": "asked\|ok", "state", "at", "viewed": {path: key}, "comments": […]}}` |
| `test`, `preview` | `{"cmd", "last"}` |
| `undone` | `[{"commit", "tip", "by", "text", "at", "back"?}]`: a commit or merge that you undid, `by` is the undo commit. With `back` it was brought back later. A merge without `back` counts as "undone" in the list of copies |

**Wait in a thread, not in the news loop.** Looking takes 0.05 to 0.5 seconds, a commit as long as the project's hooks (10 minutes at most).

## Words used everywhere

- **`state`**: 64 letters that stand for exactly these files. Everything you see, tick, test or approve belongs to one `state`. A commit of the same files keeps it.
- **`seen`**: 64 letters that stand for everything a window showed. The click sends it back.
- Times (`at`) are milliseconds. Commit ids are whole.
- File names, code, output and commit texts are plain text. Use `textContent`.

## When something is refused

Every refusal is a `Refused` with a status and a sentence. `helper/koi.py` already turns it into `{"error": sentence, "why": …}`. Show the sentence as it is. `why` is for the code:

| Status | `why` | Sentence | What the page does |
|---|---|---|---|
| 409 | `nogit` | This folder doesn’t use Git yet, so Koi can’t show what changed. | Offer **Turn on Git** (`look(project, "git", {})`) |
| 409 | `unsafe` | one of the sentences below | Show it. There is no way around it |
| 409 | `changed` | Something changed while you were looking, so nothing was done. Look again. | Has `facts`, `seen` and `stop` of now: show them in the same window, mark what is different, keep the message and the ticks |
| 409 | `changed` | The files changed while you were looking. Look at the new version first. | From Looks good. No `facts`. Offer the new version |
| 409 | `changed` | The files changed while you were writing. Your comments are still here. Look at the new version first. | From sending comments. No `facts`. Keep the drafts |
| 409 | `failed` | see commit, merge and undo | `detail` is what Git or a hook printed, at most 40 lines. Show it as text |
| 410 | `old` | Koi doesn’t have this version any more. Open the new one. | Ask for the changes again |
| 410 | `since` | Koi doesn’t have your last reviewed version any more. | Show all changes |
| 409 | | Koi is still busy with this project. Try again in a moment. | A second click, or another window. The first one goes on |
| 404 | | That agent has closed. | |
| 404 | | This file didn’t change. | |
| 507 | | The disk is almost full, so Koi can’t look at the changes. Make some room first. | |
| 507 | | The disk is full, so Koi stopped. Nothing was changed. | |
| 500 | | Koi couldn’t save its copy. Git says: … | |

All `unsafe` sentences (`status()` gives them as `why`, with `ok: false`):

- Git isn’t installed on this computer. Install it, then try again.
- This folder isn’t there any more.
- This folder belongs to another user of this computer, so Git doesn’t open it.
- This folder is only a part of a bigger Git project, or its settings point to another folder. Open the project’s main folder instead.
- Koi can’t read this folder safely, because its path has a line break in it.
- Koi can’t read this folder safely: its Git settings name a program in a way that Koi can’t switch off.
- Koi can’t read this folder safely: its Git settings add a program to Git LFS.
- Koi can’t read this folder safely. Git says: …
- Koi can’t read this folder’s Git settings safely. Git says: …
- Koi couldn’t read this folder. Git says: …
- Reading a project safely needs Git 2.26 or newer. This computer has 2.20.
- Trying a merge first needs Git 2.38 or newer. … (2.40 for undoing a commit or merge and for merging again after an undo, 2.41 "in a project with a merge program")

## The list of changes

`review.changes(project, agent, since=None)`, for `GET /agents/<id>/changes?since`

```json
{
  "state": "40a53d3a…", "from": "4c8bc7db…", "own": true, "branch": "worktree-koi-aaaaaa", "into": "main",
  "files": [
    {"path": ".env", "was": null, "is": "new", "add": null, "cut": null, "kind": "secret", "weaker": null, "long": false, "hidden": 0, "run": null, "sizes": [null, null], "viewed": false},
    {"path": "cart.js", "was": null, "is": "changed", "add": 1, "cut": 1, "kind": "code", "weaker": null, "long": false, "hidden": 0, "run": null, "sizes": [44, 45], "viewed": false},
    {"path": "tests/cart.test.js", "was": null, "is": "changed", "add": 0, "cut": 1, "kind": "test", "weaker": {"removed": 1, "tests": 0, "skipped": 0}, "long": false, "hidden": 0, "run": null, "sizes": [46, 33], "viewed": false}
  ],
  "add": 1, "cut": 2, "made": {"add": 0, "cut": 0}, "since": null, "gone": false
}
```

| Field | What it is |
|---|---|
| `from` | the commit where the work starts. Newer work that the agent took in from the main branch doesn't count as its own |
| `own` | `false`: the agent works in your project's folder. Say that its changes and yours are mixed |
| `into` | the branch a merge would go to: the one that is open in the project's folder. `null` when it isn't on a branch |
| `files` | sorted by path. Empty: nothing changed, or everything is merged |
| `add`, `cut` | lines, without files that a program wrote. Those are in `made` |
| `since`, `gone` | with `since`: only what is different from that `state`. `gone: true`: Koi doesn't have that version any more, and this is the whole list. Say so |

One file:

| Field | What it is |
|---|---|
| `is` | `new`, `changed`, `gone`, or `moved` (then `was` is the old name) |
| `kind` | `code`, `test`, `made` (lock files, `dist/`, `*.min.*`, very long lines), `big`, `image`, `binary`, `secret`, `link` (a link, or another repository inside) |
| `add`, `cut` | `null` for `secret` and `binary`. A picture can have numbers when it is text (SVG) or `null` |
| `weaker` | only for tests, or `null` when nothing got weaker. `removed`: lines with a check that are gone. `tests`: tests that are gone. `skipped`: tests that are now skipped, or an `only` |
| `long` | over 1 MB or over 5,000 changed lines. The lines come only on request |
| `hidden` | how many invisible signs the new version has. Show "hidden sign" where they are. In JavaScript: `/[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0\u{e0000}-\u{e0fff}]/gu`, without a `\ufeff` at the very start of a file |
| `run` | `on` or `off`: the file can now be started as a program, or can't any more |
| `sizes` | `[before, after]` in bytes, `null` when it isn't there |
| `viewed` | your tick. It goes away when this file changes. Always `false` with `since` |

`review.reviewed(project, agent)` gives `{"is": "never|asked|ok|changed", "state": "40a53d3a…", "at": 1798693580426}`. `changed`: you said Looks good, and the files are different now. For **Since my review**, pass this `state` as `since`.

`review.viewed(project, agent, state, path, on)`, for `POST /agents/<id>/viewed`, gives nothing. `review.mark(project, agent, state, 'ok')` is **Looks good**.

## One file

`review.file(project, agent, state, path, since=None, long=False)`, for `GET /agents/<id>/changes/file?state&path&since&long`

It has the fields of the list without `viewed`, and:

```json
{"state": "40a53d3a…", "path": "cart.js", "…": "…",
 "rows": [[" ", 1, 1, "let a = 1;"], ["-", 2, null, "if (stock === 0) return;"], ["+", null, 2, "if (stock < want) return;"], [" ", 3, 3, "add(a);"]],
 "more": false, "ends": []}
```

- `rows`: `[sign, old line number, new line number, text]`, always the whole file. The page folds what didn't change. A file that only got a new name comes with all its lines.
- `rows: null` and `more: true`: the file is long. Offer **Show the first 5,000 lines**, and ask again with `long`. Then `more: true` means that there is even more.
- `ends`: the signs of rows without a line break at the end of the file, such as `["-"]`.
- `kind: "secret"`: only `state`, `path`, `kind`, `rows: null`, `more: false`. Say that Koi doesn't show it.
- `kind: "link"`: `rows: null`, and `link: [before, after]`, each `null`, `{"target": "../x"}`, `{"commit": "id"}` or `{"file": true}` (it was a normal file).
- `kind: "image"` and `"binary"`: `rows: null`. The sizes are there.

`review.picture(project, agent, state, path, side)`, `side` is `old` or `new`, gives `(content type, bytes)`. Use a normal page policy with `sandbox` and `nosniff`, and show an SVG only in an `<img>`. Refused: 404 "There is no picture to show.", 413 "This picture is too big to show." (20 MB).

## Comments

1. `comments.prepare(project, agent, state, comments)` checks them and changes nothing. It gives `(message, kept)`.
2. Send `message` to the agent as a normal message.
3. When that worked: `comments.sent(project, agent, kept)`. It also marks the review as `asked`.

For `POST /agents/<id>/comments`, body `{"state", "comments": [{"path": "cart.js", "side": "new", "line": 2, "said": "What if there are 3 left?"}]}`. `side: "old"` is a removed line, with its old number. `line: null` is for the whole file. The words of the line come from the file, not from the page. For a secret file only `line: null` works.

```text
Please change this one thing. Don’t commit.
Answer it on a new line that starts with its tag.

[koi-3102] cart.js, line 2: if (stock < want) return;
What if there are 3 left?
```

`comments.conversation(project, agent, state, rows)` gives all sent comments with answers and places. `rows` are all rows of the agent's transcript, oldest first, as dicts.

```json
[{"id": "c7625936cf3f", "tag": "koi-3102", "path": "cart.js", "side": "new", "line": 2, "text": "if (stock < want) return;",
  "before": ["let a = 1;"], "after": ["add(a);"], "said": "What if there are 3 left?", "state": "40a53d3a…", "at": 1798693580304,
  "arrived": true, "over": true, "answer": "It now checks the number.",
  "now": {"is": "same", "path": "cart.js", "line": 2}}]
```

| Field | What it is |
|---|---|
| `text`, `before`, `after` | the line you commented on, and three lines around it, for "the old line" |
| `arrived` | the message is in the transcript: "Sent" |
| `answer` | the agent's own words, Markdown, or `null` |
| `over` | the agent finished a turn after the message. With `answer: null`: "No answer to this one came back" |
| `now.is` | `same`: "This line didn't change", `line` is where it is now. `changed`: "This line changed". `gone`: "This line is gone", `line` is the nearest place, or `null` when the file is gone. `unknown`: Koi doesn't have the old version any more |

Refused: 400 "Write a comment first.", "That is too much for one message. Send at most 100 comments at a time.", "One of your comments is empty.", "One of your comments is too long. 4000 letters is the most.", "Koi doesn’t know which line this comment belongs to.", and `changed` as above.

## Tests and preview

`run.save(project, 'test' | 'preview', cmd)` keeps a command. An empty one forgets it. A new command forgets the old result. `run.scripts(folder)` gives the names of the project's own scripts, such as `["test", "dev"]`: mention them, don't fill them in.

`run.test(project, agent, line=, end=, hide=)` and `run.preview(project, agent, line=, end=, ready=, hide=)` give a `Run` at once. For the project's folder itself, pass `review.folder(project)` as the agent. A second start gives the one that already runs: compare `run.cwd`, it can belong to another agent. `line(run, text)` comes for every line, `end` once: `end(run)`, and for tests `end(run, last)`. They are called from other threads.

`run.view()`:

```json
{"id": "cca03d699c1e", "kind": "test", "cmd": "npm test", "cwd": "/home/you/shop", "lines": ["ℹ pass 3", "ℹ fail 0"],
 "result": {"code": 0, "ended": "exit", "at": 1798693580337, "seconds": 0.4}, "url": null, "why": null}
```

`result` is `null` while it runs. `ended`: `exit`, `stopped` or `limit` (10 minutes for tests), and `code` is `null` for the last two. `run.find(id)` gives a `Run` or `None` (also after Koi started again), `run.running(project.id, kind)` the one that runs, `run.stop()` ends it and takes up to 10 seconds.

The last test, saved as `test.last` and given to `end`:

```json
{"at": 1798693580337, "state": "40a53d3a…", "agent": "<sid>", "code": 0, "is": "passed", "found": 3, "moved": false}
```

- `is`: `passed`, `failed`, `stopped`, or `unsure`. `found`: how many tests ran, without skipped ones. `null`: Koi couldn't read a number, say so.
- `unsure` with `found: 0`: no test ran. `unsure` with `moved: true`: the files changed during the test, so it proves nothing.
- `run.tested(project, state)` gives it only if it belongs to exactly these files, otherwise `None`.

**Preview.** `{port}` in the command and `PORT` in its environment are a free port. Without a command, a folder with an `index.html` is shown as plain pages: no secret files, no hidden folders, nothing outside. `ready(run)` is called when `run.url` is there, `http://127.0.0.1:<port>`. A program that only answers on IPv6 gets `http://[::1]:<port>`, which doesn't get Koi's cookie either. Open it with `rel="noopener noreferrer"`. `run.why` has a sentence when something is wrong:

- It hasn’t answered on port 41234 yet. If your program uses a port of its own, write {port} in the command where the number goes. *(it goes on, `ready` is called with `url: null`)*
- This program was open to other computers in your network, so Koi stopped it. Tell it to use only 127.0.0.1. For many programs you add: --host 127.0.0.1

Call `run.stop_all(folder)` before a copy is removed, and `run.stop_all()` when Koi stops (it leaves deploys alone).

`run.start(project_id, kind, cmd, cwd, env=, limit=, line=, end=, hide=)` is the runner under all of it, also for `deploy`. `hide(line)` gets whole lines and gives back what may be shown.

Refused: 409 "There is no test command yet. Type one first.", "There is no preview command yet. Type the one that starts your project.", "There is no command yet. Type one first." 400 "That command is too long.", "Type a command." 410 "The folder for this command isn’t there any more." 500 "The command didn’t start: …"

## Commit, merge, undo: look, then click

```python
change.look(project, what, body) -> {"facts": {…}, "seen": "e1d217d6…", "stop": None | "a sentence"}
change.go(project, what, body, seen) -> the result
```

`what` is `commit`, `merge`, `undo` or `git`. For `POST /projects/<id>/<what>/look` with `body`, and `…/go` with `{…body, "seen"}`.

- With `stop`, show the sentence and turn the main button off. Going on anyway gives 409 with the same sentence.
- `go` collects everything again. When anything is different, it is refused with `why: "changed"` and the new facts.
- In all facts: `files` as in the list above, plus `key`. `programs`: `{"names": ["hook pre-commit", "filter lfs"], "sum"}`: the project's own programs that will run. Name them before the click. `sum` changes when one of them does. `who`: `{"name", "email"}` or `null`.
- `who` is `null`: ask, then `repo.introduce(folder, name, email)`, saved for this project only. Refused: 400 "Write the name that your commits should show.", "Write an email address, like name@example.com."

Sentences in `stop` for all three:

- A merge was started here and isn’t finished. Finish it or cancel it first. *(or rebase, cherry-pick, revert)*
- This folder isn’t on a branch, so a commit could get lost. Switch to a branch first.
- Git doesn’t know your name and email yet. Add them first.

### Commit

Look: `{"agent": id}`, or `{"folder": true}` for the project's folder itself. Go: also `"message"`, and `"files"`, the ticked paths. Without `files`, all that can be committed.

```json
{"place": {"agent": "a1"}, "folder": "/home/you/shop/.claude/worktrees/koi-aaaaaa", "branch": "worktree-koi-aaaaaa", "head": "4c8bc7db…", "state": "40a53d3a…",
 "who": {"name": "Mia Test", "email": "mia@example.com"}, "files": [{"path": "cart.js", "…": "…", "viewed": false}],
 "can": ["cart.js", "tests/cart.test.js"], "programs": {"names": [], "sum": "055539df…"}, "tests": null, "reviewed": "ok"}
```

- `files` are the **open** changes, compared with the last commit. `can`: the paths that may be ticked. Secret files are never in it.
- `tests`: the last result for exactly these files, or `null`. `head` is `null` before the first commit.
- `stop` can also be "There is nothing to commit." After "Looks good" with nothing to commit, go straight on to the merge.

Result:

```json
{"commit": "295c7959…", "branch": "worktree-koi-aaaaaa", "files": 2, "changed": [], "message": null, "state": "40a53d3a…"}
```

`changed`: paths where the commit has something else than you saw, because a hook or filter changed them. `message`: the new message if a hook changed it. When one of them isn't empty, show it, and don't go on to the merge by yourself: the user looks first.

Refused: 400 "Write what this commit is about.", "Tick at least one file.", "Koi can’t commit one of these files." `failed`: "Git didn’t commit. One of the project’s own hooks, or Git itself, said no. Your files are as they were.", "Git couldn’t prepare the new files. Nothing was committed."

### Merge

Body: `{"agent": id}`, or `{"commit": "<full id>", "label": "main on GitHub"}` after a fetch. Go can also have `"message"`. It always goes into the branch that is open in the project's folder.

```json
{"into": "main", "head": "4c8bc7db…", "source": {"agent": "a1"}, "label": "Cart fix", "tip": "295c7959…", "how": "merge", "count": 1,
 "commits": [{"id": "295c7959…", "text": "Check stock"}], "files": ["…"], "tree": "82a1d7b5…",
 "clash": [{"path": "a.js", "parts": [{"line": 2, "yours": ["mine"], "theirs": ["agent"]}]}],
 "mine": [], "staged": [], "open": 0, "back": [], "secrets": [], "who": {}, "programs": {}, "tests": null, "reviewed": "ok"}
```

| Field | What it is |
|---|---|
| `how` | `merge`, or `forward` when nothing of yours is new (only for `commit`) |
| `commits`, `count` | the newest 100, and how many there are |
| `files` | what changes in your folder. Empty while it doesn't fit |
| `clash` | files that don't fit, with both sides. `parts` is empty when one side removed the file, or it isn't text. Offer **Ask … to fix it** |
| `mine` | your own open or ignored files that are in the way |
| `open` | how many files the agent hasn't committed. They stay behind: say so |
| `back` | not empty: "This brings back what you undid". `[{"commit", "by", "at", "text"}]` |
| `secrets` | secret names in the commits. For an agent this is also a `stop`, for commits from GitHub only a note |

`stop`: "There is nothing new to merge. main has it all.", "One file doesn’t fit together. Nothing was merged." (or "2 files don’t fit together. Nothing was merged."), "You have your own open changes in a.js. Commit them first.", "You have files that are ready to commit: b.js. Commit them first.", "This would bring a private file into main: key.pem. Ask the agent to take it out of its commits first.", "The agent’s copy isn’t on a branch.", "These two have no common beginning, so Koi doesn’t merge them."

Result: `{"commit": "baf683c2…", "into": "main", "how": "merge", "changed": [], "back": []}`. `changed`: paths that came out different from what was shown. `back`: the commits that brought undone work back.

Refused: 404 "Koi can’t find that commit." 409 "This agent works in your project’s folder itself, so there is nothing to merge.", "There is no commit to merge yet.", "Git couldn’t try this. It says: …" `failed`: "Git didn’t merge. Your folder is as it was.", "What you undid is back, but Git didn’t merge the newer work.", "Git couldn’t bring back what you undid. Nothing was merged.", "Git could bring back only a part of what you undid."

### Undo

There are three kinds, told apart by the body and by `facts.kind`.

**Open changes**, `{"agent": id}` or `{"folder": true}`, go with `"files"` for some, or without for all. Files go back to how they were at `from`, so this also takes back what the agent committed in its copy. Its commits stay.

```json
{"kind": "open", "place": {"agent": "a1"}, "folder": "…", "own": true, "from": "295c7959…", "state": "83f2f600…", "files": ["…"], "cannot": [".env"], "programs": {}}
```

- `cannot`: secret files and repositories inside. Koi leaves them alone. `own: false`: say that your own edits in these files go too, and that the backup has them.
- Result: `{"undone": ["cart.js"], "left": [{"path": "b.js", "why": "It was edited after you looked, so Koi left it alone."}], "backup": 1, "state": "4f88641a…"}`. Other `why`: "Its folder is a link to another place now.", "Koi couldn’t write it: …" Always show `left`.
- When only some files were edited after the look, Koi undoes the others and names the edited ones. When all were, or something else is different, it is `changed`.
- `stop`: "There is nothing to undo.", "It is still working. Stop it first, or wait until it is done."
- Refused: 400 "Choose at least one file.", "Koi can’t undo one of these files." 507 "The disk is almost full, so Koi can’t make a backup. Nothing was undone.", "Koi couldn’t make a backup, because the disk is full. Nothing was undone." 500 "Koi couldn’t make a backup. Git says: …. Nothing was undone.", "Git couldn’t write the old files. Nothing was changed."

**A commit or merge**, `{"commit": id}`, in the project's folder. It stays in the history, and a new commit takes its changes out.

```json
{"kind": "merge", "commit": "baf683c2…", "text": "Merge Cart fix", "into": "main", "head": "baf683c2…", "files": ["…"], "tree": "43e7c57b…", "clash": [], "mine": [], "staged": [], "who": {}, "programs": {}}
```

- Result: `{"commit": "763230bb…", "changed": []}`.
- `stop`: "You undid this one already.", "Newer work changed the same places in a.js, so this can’t be undone by itself.", "There is nothing left to undo from this commit.", "This is the first commit of the project. Koi doesn’t undo that one.", and the two about your own files as in merge.
- Refused: 404 "This commit isn’t in your project’s folder." `failed`: "Git couldn’t undo this. Your folder is as it was."

**Get it back**, `{"back": 1}`, from the list of backups:

```json
{"kind": "back", "back": 1, "at": 1798693580925, "folder": "…", "files": [{"path": "cart.js", "is": "ready"}], "programs": {}}
```

- `is`: `ready`, `back` (it is back already) or `edited` (it was changed since, so Koi leaves it alone).
- Result: `{"returned": ["cart.js"], "left": [], "state": "83f2f600…"}`. `why` in `left` can also be "It was changed since, so Koi left it alone."
- `stop`: "All of it is back already.", "These files were changed since, so Koi leaves them alone."
- Refused: 404 "Koi can’t find that backup." 410 "The copy that this came from isn’t there any more." 409 "That folder belongs to another project now."

`change.undone(project)`, for `GET /projects/<id>/undone`, newest first. Koi never deletes one:

```json
{"backups": [{"back": 1, "at": 1798693580925, "name": "Cart fix", "folder": "…", "files": ["cart.js"]}], "bytes": 1963}
```

### Turn on Git

`look(project, "git", {})` for a folder without git. Facts: `{"folder", "files": [names], "bytes", "left_out": [secret names and repositories inside], "ignore": [lines that Koi adds to .gitignore], "who", "sum"}`. Result: `{"commit", "files": 12}`. If it fails, the folder is as it was.

- `stop`: the one about name and email, "This folder has 53000 files. That is too many for a first commit. Add the big folders to a file named .gitignore first.", "This folder has more than 1 GB of files. Add the big ones to a file named .gitignore first."
- Refused: 409 "This folder uses Git already.", "Koi can’t read this folder. Git says: …", "The .gitignore in this folder isn’t a normal file.", "There is already a .git in this folder." `failed`: "Git couldn’t make the first commit. The folder is as it was."

## Status, and copying a project

`repo.status(folder)` never raises:

```json
{"ok": true, "why": null, "branch": "main", "head": "4c8bc7db…", "files": [{"path": "cart.js", "was": null, "is": "changed", "staged": false, "secret": false}], "half": null, "programs": ["hook pre-commit"]}
```

`is`: `new`, `changed`, `gone`, `moved`, `clash`. `half`: `merge`, `rebase`, `cherry-pick`, `revert` or `null`. With `ok: false` nothing else counts: never read it as "all committed".

`repo.address(text)` gives an `Address(url, host, name)`, or refuses with 400: "Paste the address of the project first.", "That isn’t the address of a Git project. It looks like https://github.com/name/project or git@github.com:name/project.", "Koi copies projects from https:// and ssh addresses only.", "This address has a password or key in it. Take it out, and sign in to Git on this computer instead." The refusal never repeats the address. Don't log or save what was typed.

`repo.Copy(address, target).start()` runs in the background, `.cancel()` waits until all is cleaned up, `.view()`:

```json
{"state": "copying", "step": "receive", "percent": 45, "mb": 3.2, "why": null, "hint": null}
```

- `state`: `new`, `copying`, `done`, `failed`, `cancelled`. `step`: `connect`, `receive`, `join`, `files`. `percent` is `null` at first.
- `why` and `hint` are sentences after `failed`, `hint` can be `null`.
- `start()` refuses: 409 "There are already files in that folder. Choose another name.", 400 "The folder for the copy isn’t there.", 403 "Koi can’t write there: …", 507 "There is less than 500 MB free on this disk. Make some room first."
- Call `repo.tidy()` once when the helper starts. It removes what a copy left behind when the computer stopped, and only what Koi made and wrote down.

`repo.brings(folder)`: `{"claude": ["hooks", "settings.json"], "mcp": true, "instructions": true, "submodules": ["libs/x"]}`. Names only, to show before an agent starts there.

## What it can't promise

- A project's own hooks and filters run when Koi writes, as they do in a terminal. They can do anything. Koi names them first.
- "Not for other computers" is checked when the preview answers and every five seconds after. On macOS without a network Koi can't check it.
- A key inside a file with a normal name is shown. Koi only knows secret files by their names, and a renamed or copied one by its content.
- A snapshot that nobody looked at for two weeks is let go. The last reviewed one stays.

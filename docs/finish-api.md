# The addresses for finishing a project

This goes on from `docs/projects-api.md`. `<id>` is the board's id, `p-…`. The helper file is `helper/finishing.py`, the window is `web/src/finish.js`.

Starting the checks, `fix`, publishing and `archive` refuse an archived project: 409, `why: "archived"`. Looking at it still works.

**Look, then click.** `look` changes nothing and gives `facts` and `seen`. `go` needs that `seen` back. When something is different by then, nothing is done: 409, `why: "changed"`, with new `facts`, `seen` and `stop`.

## The checks

### `GET /api/projects/<id>/check`

Runs nothing. The same body comes as `check` news.

```json
{"project": "p-1a2b3c4d", "review": "f-0123456789", "now": null, "why": null,
 "checks": [{"key": "tests", "is": "ok", "text": "14 tests", "cmd": "npm test"}],
 "deploy": {"cmd": "./deploy.sh", "url": "https://example.com", "last": null},
 "sent": {"push": null, "pr": null}, "runs": {"test": null, "deploy": null}}
```

- `key`: `tasks`, `tests`, `secrets`, `readme`, `committed`. Always all five, in this order.
- `is`: `ok`, `fix`, `huh` (Koi can't tell, never read it as fine), `old` (from before the last change), `you` (you decided).
- `now`: `tests` or `secrets` while that one runs. `why`: a sentence when the check couldn't end.
- `review`: the id for commands, runs, commit and merge in `docs/review-api.md`.
- `secrets` has `places` and `more`. A place never has the secret in it: `name`, `file`, `line`, `commit`, `date`, `sure`, `now` (still in the files), `as`, and `key` for marking it. Without a `key` it can't be marked.
- `committed` has `do`: `commit`, `review` (with `agent` when it is open) or `git`.

| Address | Body | Answer |
|---|---|---|
| `POST …/check` | `{}` or `{"only": ["secrets"]}` | 202, the view. A second click while it runs starts nothing |
| `POST …/check/stop` | `{}` | `{}`. If something was running, the view comes as `check` news |
| `POST …/check/<key>/mark` | `{"place": "…", "as": "off"}` | the view. `as`: `off`, `not-secret`, `fine` (README), or `null` to take it back |
| `GET …/check/<key>/message` | | `{"title", "text"}`, to show before it is sent |
| `POST …/check/<key>/fix` | `{"text": "…"}` | `{"project", "task", "agent", "why"}`. When no agent can start, the task waits in To do and `why` says so |

For `message` and `fix`, `<key>` can also be `write-tests` and `deploy`.

## Publishing

| Address | Body | Answer |
|---|---|---|
| `POST …/push/look`, `…/pr/look` | `{}`, for `pr` `{"name": "…"}` | `{"facts", "seen", "stop", "draft"}`. `draft` only for `pr` |
| `POST …/push/go` | `{"seen": "…"}` | `{"is": "sent", "url", "branch", "count"}` |
| `POST …/pr/go` | `{"seen", "name", "title", "text"}` | the same |
| `POST …/deploy` | `{"cmd": "…", "url": ""}` | the view. 400 with `field` when a key is in it |
| `POST …/deploy/look` | `{}` | `{"facts", "seen", "stop", "run"}` |
| `POST …/deploy/go` | `{"seen": "…"}` | 202 `{"run"}`. Its lines come as `runLine` and `runState` news with `kind: "deploy"` |

- `is: "unknown"` means that nobody knows if it arrived. Look again, never send again by yourself.
- `stop` is `null` or `{"why", "text"}`. `why`: `nohub`, `behind`, `same`, `secret`, `signed out`, `missing`, `first`, `branch`, `empty`, `address`, `elsewhere`, `command`, `archived` (on GitHub).
- 502 with `why: "half"`: the branch arrived, the pull request didn't. `said` is what GitHub wrote.
- Koi never forces a push, and it doesn't save what a deploy command prints.

## Summary and archive

### `GET /api/projects/<id>/summary`

`name`, `about`, `done` (titles), `left`, `steps` and `title` (from the README), `folder`, `links`, `commit`, `checks`, `text` (Markdown to copy), `leave` (what archiving leaves: `agents`, `files`, `copies`), `seen`, `archived`. For an archived project it is the summary from that day.

### `POST /api/projects/<id>/archive`

Body `{"rev": 7, "seen": "…"}`. Changes nothing in the folder. The mark is saved first, and then the resting agents close. 200 `{"project", "still": []}`. `still` names agents that didn't close.

| Status | `why` | More |
|---|---|---|
| 409 | `busy` | `agent`: it works, waits for you or is starting |
| 409 | `asleep` | `agent`: it sleeps because of a usage limit and goes on later |
| 409 | `deploy` | the deploy command still runs |
| 409 | `changed` | `summary`: the new one |
| 409 | `rev` | `project`: the board now |

### `POST /api/projects/<id>/reopen`

Body `{"rev": 8}`. 200 `{"project"}` with the board as you left it. No agent starts by itself.

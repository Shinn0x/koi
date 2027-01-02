# Release check

Shin's list "The final version" (word for word in `docs/superpowers/next/final-version.md`), then milestones 4 to 7, line by line.

**How to read it**

- **PASS**: built, and a test that runs on every push proves it. Page tests run in a real Chrome.
- **Real**: also tried with the real Claude Code on Shin's Linux laptop. "No" means: only with a stand-in for Claude.
- **OPEN**: not finished yet. **NOT TESTED**: built, but nobody has tried it where it counts.

**Result for version 1.1.2: GO for Linux, macOS and Windows with WSL 2.** Shin decided on 2 January 2027 to make Koi public. Koi has been used with real agents on Linux, and since 2 January 2027 for one task on a Windows PC. What nobody has tried yet is listed at the end, and the guide says it too. Last change: 2027-01-02.

## 1. The agent panel

| Line | Result | Proof | Real |
|---|---|---|---|
| Tables, lists, headings, links, code with Copy. Never raw HTML | PASS | `md.test.mjs`: tables, lists, code blocks, "nothing in it can become code of the page" | Yes |
| Agent text on the plain background, bubbles only for you | PASS | `panel.test.mjs`: messages. Pictures before and after | Yes |
| Tool steps in one line that opens | PASS | `panel.test.mjs`: messages | Yes |
| "Jump to latest" never covers text | PASS | `panel.test.mjs`: the chat keeps its place | Yes |
| One compact header, names on icons | PASS | `panel.test.mjs`: one compact header | Yes |
| Pinned sub-agents, minimize, resize | PASS | `panel.test.mjs`: sub-agents are pinned, minimized, dragging | Yes |
| Large fills everything under the top bar, Chat left, Results right, a divider to drag | PASS | `panel.test.mjs`: full size | Yes |

## 2. The status

| Line | Result | Proof | Real |
|---|---|---|---|
| "Starting" on a finished session | PASS | Cause: Claude Code's status "shell" (finished, but a command still runs) was unknown to Koi. Fixed in `9a69bfc`, `test_control.py` | Yes |
| The same status in panel, island, list and top bar | PASS | `quick.test.mjs`: counters. All four read one field | Yes |

## 3. Talking with agents

| Line | Result | Proof | Real |
|---|---|---|---|
| Message box always at the bottom | PASS | `panel.test.mjs`: nothing spills over, on a phone | Yes |
| Sending, sent, or failed with Retry | PASS | `arrive.test.mjs`: it never arrives, and Retry; `test_sent.py` | Sending and sent yes, failing no |
| A draft survives a reload | PASS | `panel.test.mjs`: nothing typed is lost, after a reload | Yes |
| Queue, edit, cancel, interrupt | PASS | `talk.test.mjs`: messages wait while it works; `test_talk.py` | Yes |
| Approve or deny, with the exact command or change | PASS | `talk.test.mjs`: a command, whole; a change in a file | Yes |
| Result card with Accept, Ask for changes, Try again | PASS | `talk.test.mjs`: the result card | Yes |
| The next result shows what changed since the last | PASS | `talk.test.mjs`: the result card | Yes |
| Watch-only note and "Continue in Koi", never in two programs | PASS | `talk.test.mjs`: continue in Koi; `test_old.py`: continue waits until the window is closed, two clicks open it once | No |

## 4. Claude's rules

| Line | Result | Proof | Real |
|---|---|---|---|
| Opens from the top bar and from an agent | PASS | `rules.test.mjs`: the button follows what is selected | Yes |
| The two files, also with `CLAUDE_CONFIG_DIR` | PASS | `test_rules.py`: all projects, another settings folder, one project | No, on purpose: it would change your own file |
| Says what each affects, quick rules, line counter, starter | PASS | `rules.test.mjs`: a new file; lines, quick rules and starters | Yes |
| Shows changes first, keeps a backup, warns when the file changed | PASS | `rules.test.mjs`: change, look and save; the file changes on disk | No |
| The helper opens only these two files | PASS | `test_rules.py`: links that lead elsewhere, things that are not normal files | No |
| Offers a restart, never does it alone | PASS | `test_rules.py`: only resting agents are restarted, one restart at a time | No |

## 5. Design

| Line | Result | Proof |
|---|---|---|
| Koi's theme, one clear next step | PASS | Looked at the pictures of every new screen |
| Loading, empty and error states | PASS | Tests named "nothing, loading and trouble", "trouble, phones and a lost folder", "no conversations, and errors" |
| Small laptop, wide and phone | PASS | Every page test file measures 320, 390, 1280 and 1440 pixels |
| Board: one agent does several tasks, a task waits for a busy agent, Tidy up | PASS | Real agent: `REPO=… ONLY=three tests/real.py`, all pass on 1 January 2027. Stand-ins: `test_board.py`, `test_copies.py`, `board.test.mjs` |
| Looked at the pictures after each part | PASS | Found this way: crooked ticks in Review, a broken Review column on the board |
| No text or picture is marked or dragged by accident, on 20 screens | PASS | `marks.test.mjs`, in Chrome and in Firefox |
| A real phone, a real screen reader | NOT TESTED | Only the phone size in Chrome |

## 6. The moving koi

| Line | Result | Proof |
|---|---|---|
| Koi flying at the back can be turned off, the pond stays | PASS | `panel.test.mjs`: flying koi |

## 7. The new agent form

| Line | Result | Proof | Real |
|---|---|---|---|
| Large pop-up, dimmed background, full screen on a phone | PASS | `fresh.test.mjs`: fits every screen | Yes |
| Idea first, examples you can edit, type and name suggested, never over your own text | PASS | `fresh.test.mjs`: idea first, and Koi suggests the rest; `ideas.test.mjs` | Yes |
| Types for an API, a full app with login, and improving a project | PASS | `fresh.test.mjs`: every type has a picture | No |
| Recent folders, Browse, new or existing, the final path | PASS | `page.test.mjs`: the folder window, choosing the folder | Yes |
| More options: model, permission mode, project rules | PASS | `fresh.test.mjs`: the draft, the keyboard and more options | Yes |
| Live preview of robot and island | PASS | `fresh.test.mjs`: every type has a picture | Yes |
| Errors beside the field, Start says why it is off | PASS | `fresh.test.mjs`: errors beside the field | No |
| Esc keeps the draft, Ctrl+Enter starts, focus stays inside | PASS | `fresh.test.mjs`: the draft, the keyboard and more options | No |
| Camera flies, robot lands, chat opens | PASS | `page.test.mjs`: new agent; `fresh.test.mjs`: no motion | Yes |

## 8. Small upgrades

| Line | Result | Proof |
|---|---|---|
| Ctrl+K jumps to any agent or action | PASS | `quick.test.mjs`: search |
| "Need you", "working", "resting" are clickable | PASS | `quick.test.mjs`: counters |
| Hover shows status and last message. A robot that needs you waves | PASS | `quick.test.mjs`: the card over a robot. The wave was looked at, no test |
| First visit: one clear button | PASS | `fresh.test.mjs`: first visit |
| Short messages, with Undo where possible | PASS | Undo for: rules, result accepted, project done, agent removed, task removed or moved, message cancelled, model, mode, alerts off, merge. Not for: a commit without merge, a removed copy, a removed sub-agent |
| Animations under half a second, reduced motion | PASS | `web/style.css`, `fresh.test.mjs`: no motion. Longer on purpose: the camera, walking robots, and bars that show that something loads |

## Asked for later

| Line | Result | Proof | Real |
|---|---|---|---|
| One message shows once, with its picture | PASS | `double.test.mjs`, `arrive.test.mjs`, `test_sent.py` | Yes, 16 of 16 messages arrived once |
| Rules button follows what you look at, the project tab | PASS | `rules.test.mjs`: the button follows what is selected, the list of projects | Yes |
| Center island at least 30% bigger, places to sit and sleep, exactly two koi | PASS | `garden.test.mjs` | Looked at |
| Usage ring, and agents that sleep until the limit resets | PASS | `test_usage.py`, `test_limit.py`, `usage.test.mjs`: 0, 79, 80 and 100%, missing data, a restart, five sleepers | The numbers yes (`tests/real.py`), a real limit NOT TESTED |

## Milestones 4 to 7

| Line | Result | Proof | Real |
|---|---|---|---|
| **4** Review: files, code, chat, comments, answers under the comment, only what changed since | PASS | `review.test.mjs`, `test_comments.py`, `test_review.py` | Yes |
| **4** One worktree and branch for each agent | PASS | `test_copies.py` | Yes |
| **4** Tests with your command, Preview | PASS | `test_run.py` | Tests yes, Preview no |
| **4** Commit, merge and undo only on a click, undo keeps a backup | PASS | `test_change.py` | Commit and merge yes, undo NOT TESTED |
| **5** The five checks, "Fix this" | PASS | `finish.test.mjs`, `test_check.py`, `test_leaks.py` | The checks yes, "Fix this" NOT TESTED |
| **5** Push, pull request, deploy only on a click, after showing it | PASS | `test_publish.py`, `test_github.py` | NOT TESTED on the real GitHub |
| **5** Summary, archive, reopen | PASS | `test_finishing.py`, `finish.test.mjs` | Yes |
| **5** One tiny project from idea to finished, with a restart | PASS | `tests/whole.py`, 1 January 2027: idea, plan, build, comment, merge, checks, archive, Koi started again, reopened. ALL PASS in 124 seconds | Yes, with real agents |
| **6** Alerts when an agent needs you, finishes or fails | PASS | `alerts.test.mjs`, `test_alerts.py` | One real alert shown on Linux. macOS NOT TESTED |
| **6** Windows: compare and recommend | PASS | `docs/superpowers/next/6-alerts-and-windows/plan.md`. psmux passed every point of `tests/proof_windows.py` on GitHub's Windows machine | |
| **6** Windows without WSL 2: installer, startup task, agents, tests on GitHub | LATER | Not part of 1.1.1. Windows works through WSL 2 | |
| **7** The public guide page | PASS | `docs/public-page/`, with install steps for each system and new pictures. Measured at 1280, 720 and 320 px | |

## New in 1.1.1

It runs on Shin's laptop since 2 January 2027. The proofs use a stand-in for Claude.

| Line | Result | Proof |
|---|---|---|
| Any question can be answered once all of it was visible, with the whole folder, "Try again" and "Open Terminal" | PASS | `cards.test.mjs`: short, long and empty texts, 100 to 150 %, a phone, only the keyboard |
| **Testing** has its own colour and filter, and the filter stays on in Tasks | PASS | `quick.test.mjs`: testing is a status of its own; `test_results.py` |
| A task goes to Review only when its tests have ended | PASS | `test_board.py`: not finished while its tests run |
| **Mark done** does the same on a card and in the review | PASS | `board.test.mjs`: Mark done is the same as in the review |
| Times in the chat, in Projects and on task cards | PASS | `talk.test.mjs`: when each message was; `board.test.mjs`: when a task moved; `test_reader.py` |
| The Terminal tab stays until you remove it | PASS | `terminal.test.mjs`: its tab stays with one agent |
| Welcome in seven steps | PASS | `hello.test.mjs`, also at 320 px |
| About says what Koi is, with every licence in full | PASS | `hello.test.mjs`: each licence is complete. The build stops if a library has none |
| Removing a project or a task also removes agents that have nothing else to do | PASS | `test_board.py`, `board.test.mjs` |
| An updated Git counts at once, without starting Koi again | PASS | `test_repo.py`: an updated git counts at once |
| A restart never gets stuck with tmux 3.2 (Ubuntu 22.04) | PASS | `test_rules.py`: a program that ended counts as closed. 366 restarts in a row with tmux 3.2a, before about 4 of 100 got stuck |
| A plan never stays on "Reading your idea" when Claude has already asked something | PASS | `start.test.mjs`: "news can be faster than an answer", and the store alone. Both fail with Koi 1.1.0. Found on the real Windows of GitHub, where the browser draws slowly |

## Last additions to 1.1.1

Built on 2 January 2027, after the lines above. Every test was green on the final code on Shin’s laptop, and on GitHub’s Linux, macOS and Windows computers before the release. The proofs use a stand-in for Claude, except where a line says real agents.

| Line | Result | Proof |
|---|---|---|
| A to-do goes to a free agent before a new one, also when its last task is still in Review | PASS | `test_board.py`: one with room and nothing left comes first; `board.test.mjs`: who does a task |
| An agent that asked you something gets no new to-do until you answer, or mark that work as done | PASS | `test_board.py`: one that asks you something gets no task, a question is settled when you say done; `test_results.py`: whether it waits for you |
| **Start next task** asks who does it, and starts only after your yes | PASS | `board.test.mjs`: Start next task asks who, and once more; starts only who you said yes to |
| **Add new to-do** and **Edit** open the same window, and what you typed is never lost | PASS | `board.test.mjs`: what you typed is never lost, what you typed in Edit is never lost |
| The chat goes back to its very first message and keeps your place | PASS | `test_earlier.py`; `panel.test.mjs`: back to older messages, leaving while older messages load |
| Light and dark: follows the computer until you choose, stays after a reload, the same in every tab | PASS | `dark.test.mjs`: one button for it, follows your computer until you choose, another tab |
| At night the chat and the sky can be told apart, and your own messages don’t glare | PASS | `dark.test.mjs`: the chat and the sky can be told apart at night |
| Every text can be read in light and in dark | PASS | `dark.test.mjs`: everything can be read |
| Leaves and wind never take a click, stand still with reduced motion, and can be turned off | PASS | `dark.test.mjs`: leaves in the wind |
| Alerts with real agents: needs you, finished, closed by itself. Each comes once, and "finished" waits for sub-agents | PASS | `ONLY=alerts tests/real.py`, and 8 rounds with 4 agents at once; `test_alerts.py`: a quick last answer after a sub-agent, no second alert after your answer |
| A sub-agent gets exactly your words, also several lines, quotes and typos, and so does a later message | PASS | `tests/real.py` with real agents; `test_control.py`: gets your words |
| The window for a new sub-agent, in light, dark and on a phone | PASS | `helper.test.mjs` |
| Learn with a teacher: the form, the steps, the three answers, and an island that grows | PASS | `learn.test.mjs`; `test_lesson.py`; `ideas.test.mjs`: a teacher. Also tried by hand with a real Claude: it did not accept work that wasn't there |
| Larger Help and About | PASS | `hello.test.mjs`: help, ideas and who made it |
| **Testing** says where: on this computer or on GitHub. An agent that waits for GitHub's tests isn't shown as resting | PASS | `test_results.py`; `quick.test.mjs`: testing is a status of its own |
| The window that starts a task shows its whole text, large | PASS | `board.test.mjs`: a task is easy to read before it starts |
| A file in Results can be made larger and smaller, with limits | PASS | `viewer.test.mjs`, in Chrome and Firefox |
| Documents for a to-do: added with a button, dropped or pasted, never lost when the window closes, and refused when they can hold keys | PASS | `docs.test.mjs`; `test_board.py`: documents for a task; `test_account.py`: documents |
| An agent reads the documents of its task without asking, and can't change them | PASS | `ONLY=docs tests/real.py` with a real agent, a text document |

## New in 1.1.2

| Line | Result | Proof |
|---|---|---|
| The handle of the Tasks sheet stays in your hand when a task changes meanwhile, and the change shows when you let go | PASS | `board.test.mjs`: a sheet over the islands. It fails with 1.1.1 |
| `koi doctor` says when Git is too old to add an agent's work to a project | PASS | `test_doctor.py`: an old git is named |
| A page that opens while Koi still starts waits until every board and every unfinished project is read. Before, it could get only some of them | PASS | `test_board.py`: the page opens while Koi still reads. `test_project.py`: nobody sees half of the unfinished projects. Both fail with 1.1.1 |
| "Continue in Koi" doesn't stay on "One moment…" when its window is closed and opened again very quickly | PASS | `talk.test.mjs`: continue in Koi. It fails with 1.1.1 |
| The button "All islands" doesn't appear after a plain click. It did with some numbers of agents, because pressing the mouse counted as zooming in | PASS | `clicks.test.mjs`: a plain click is not zooming in. It fails with 1.1.1 |
| Six tests no longer depend on how fast the computer is | PASS | `test_sent.py`, `test_finishing.py`, `test_copies.py`, `cards.test.mjs`, `clicks.test.mjs`, `terminal.test.mjs` |

## Safety

| Line | Result | Proof |
|---|---|---|
| Only the official `claude`, never its login files | PASS | `test_doctor.py`, `test_account.py`. Signing in happens in Claude's own screen |
| Never skips permission checks | PASS | `test_control.py`: other models and modes are refused; `test_old.py`: a mode that skips questions is not taken over |
| Never deletes uncommitted work | PASS | `test_change.py`: own edit in same file is named, full disk undoes nothing, never forces |
| `.env` files and keys stay hidden | PASS | `test_leaks.py`, `test_check.py`, `review.test.mjs`. A key inside normal code can't always be spotted |

## The last safety review (1 January 2027)

Somebody who hadn't written the code looked through all of it and found 12 problems. All are fixed, and each has a test that failed before.

| What could happen | Now |
|---|---|
| A commit made while Koi was creating the GitHub repository was sent without a check for keys | Koi sends exactly the commit it checked |
| `prod.env`, `.git-credentials`, `terraform.tfstate` and others didn't count as secret everywhere | One list for review, commits, questions, previews and `.gitignore` |
| A waiting message could be typed twice when Claude Code was slow | It is typed once. Koi looks in the conversation before it does anything more |
| Waiting messages were lost when the computer restarted | They stay for 30 days and come back when you continue the conversation |
| Turning on Git could undo your own edit of `.gitignore`, or a commit made at the same moment | Koi takes back only what it wrote itself |
| Removing a copy that had been moved behind a link could delete files nobody had looked at | Koi leaves it alone and says so |
| Some kinds of keys showed in test and preview output | They are hidden |
| A pasted text with control characters could press keys | They are removed |
| A question that appeared in the last moment could get your message's Enter | Koi looks at the screen as the very last step |
| Two answers to the trust question could press keys on the next screen | Only the first one counts |
| The page could overwrite the usage numbers | It can only read them |
| A name could be read as markup in a desktop alert | It is plain text |

Fixing these turned up three more, also fixed: a message whose text showed late stayed stuck, an older message could count as proof that a new one arrived, and a preview of plain pages could take half a minute to start on a Mac.

## Known problems and what nobody has tried

- macOS has only been tested at GitHub with a stand-in for Claude. Windows through WSL 2 is tested the same way, in a real Chrome window. On a real PC, Shin tried one task with a real agent on 2 January 2027: make a web page in Docker, run it, and remove it again. It worked. Windows without WSL 2 isn't built. ARM computers were never tried.
- Never tried for real: push and pull request on GitHub, making a GitHub repository, signing in to Claude and GitHub from the page, restarting an agent for new rules, a real phone, a screen reader.
- Between Koi's last look at the screen and its key press there are a few thousandths of a second in which a question could still appear. Claude Code offers no way to close that gap.
- After Koi itself crashes, a running Preview stays open.
- A plain "No" to a question ends the agent's turn, as in Claude Code. "No, and say why" lets it go on.

## Before a GO

1. Windows without WSL 2: left for later.
2. Shin said yes to the release on 2 January 2027. The guide page is updated with each release.
3. All tests are green on the released commit, here and at GitHub. The four Firefox tests only run here: on GitHub's computers, without a graphics card, Firefox never gets the 3D page open.

<img src="web/icon.svg" width="72" alt="">

# Koi

**See all your Claude Code agents as little robots on floating islands, and take a project from idea to finished on one page.**

![Five projects on floating islands around a pond, each with its own robot](docs/public-page/koi-islands-3.webp)

**[See the guide with pictures](https://claude.ai/artifact/RkuzWccvSW2FzFgM2TTPAQ)**, [install it](#install), read the [full guide](docs/guide.md) or check [if it is safe](#is-it-safe).

## What is this about?

[Claude Code](https://code.claude.com/docs) is an AI agent from Anthropic that writes code for you in a terminal. One agent is easy to follow. With three or five it gets hard: every agent has its own window, one waits for your answer, another finished an hour ago, and you don't see it.

Koi puts all of them on one friendly web page, a bit like a small game:

- Every agent is a **robot with its own floating island**.
- A robot at work builds something on its island. A resting one sits or sleeps in the garden in the middle, by the koi pond.
- When an agent needs you, its island gets an **orange ring**.
- Click a robot to talk to it, answer its question, or see what it made.

Koi is more than something to look at. You can take a project all the way on this page: describe the idea, agree on a plan, follow the tasks, check the code, and finish the project. After the setup you hardly need the terminal.

The page runs on your own computer and uses the Claude Code you already have. Koi is a personal project. It is free and open source, and nothing is for sale.

## Who is it for?

- You run **more than one agent** and want to see at a glance who needs you.
- You are **new to coding** or don't like the terminal, and want buttons and plain words.
- You want to **check what an agent changed** before you keep it.
- Your agents run **on a server**, and you want to see them from your own browser.

## From idea to finished

**1. Say what you want to make.** Claude asks a few questions and writes a plan. No code is written until you say yes.

![The New agent window with a field for your idea, kinds of projects, and a preview of the new island](docs/public-page/koi-new-3.webp)

**2. Watch the tasks.** The plan becomes tasks: To do, Doing, Review and Done. Start one with a click, and a robot gets to work.

![The tasks of a plant shop in four columns, below the islands](docs/public-page/koi-board-3.webp)

**3. Answer when an agent asks.** You see the exact command or change before you allow it.

**4. Check the code.** Read every changed line, click one to comment, and send it back if something should be different. In a Git project, each agent you start on the page works in its own copy, and nothing is merged until you click. When you like it, click **Mark done**.

![Changed code with a comment on one line and the answer of the agent](docs/public-page/koi-review-3.webp)

**5. Finish it.** Koi checks the tasks, tests, common kinds of secret keys, setup steps and unsaved work. An agent can fix what is missing.

## Also in Koi

- **Choose how they work.** Pick the model, its effort, and what an agent may do without asking. For all projects, one project or one agent.
- **Learn with a teacher.** An agent explains a little, then you do it yourself, step by step, and it checks your work.
- **Rules.** Write down once how Claude should work, for every project or just one.
- **Alerts** when an agent needs you, finishes or fails. Each one comes once: from your browser, or from your computer when the page is closed.
- **See who is doing what.** Show only the agents that need you, test, work or rest.
- **Times.** Every message and every task says when it happened.
- **Light and dark.** Koi follows your computer until you choose, with one button.
- **The whole chat.** Scroll up to go back to your very first message.
- **A terminal tab** for an agent, when you want to see what Claude Code itself shows.
- **Sub-agents.** Give an agent a helper for one job. It gets your words through its main agent, and Koi tells you whether they arrived unchanged.
- **Documents for a task.** Add a PDF, a table or a picture to a to-do, and its agent reads it.
- **Results.** Files and links from an agent are in one place. You can open them there, and make them larger or smaller.
- **Your usage.** See how much of your Claude plan is used, and when it starts again.
- **Tidy up safely.** When you remove an agent, its tasks go too. When you remove a task or a project, agents that have nothing else to do go with it. Koi asks first, you can undo it, and your files stay.
- **Different looks**, and islands that are never all the same.

## How it works

| Part | What it does |
|---|---|
| **The page** in your browser | Shows the islands and sends your messages |
| **The Koi helper**, in the background | Serves the page, starts your agents and passes your messages on |
| **Claude Code**, the official program | Does the work, with your own sign-in and plan |

All three run on your computer. Your agents keep running when you close the page.

## Install

You need Claude Code, and you need to be signed in to it: type `claude` once and follow the steps. On Linux and macOS, if you don't have it yet, run the command below first. A new Ubuntu has no `curl` and no Git, so before that, run `sudo apt update` there, then `sudo apt install curl git`.

    curl -fsSL https://claude.ai/install.sh | bash

If it says that `~/.local/bin` is not in your PATH, run the line it shows. Then open a new terminal.

Git is needed for code reviews. On a Mac without Git, run `xcode-select --install`. To add an agent's work to your project, it has to be Git 2.38 or newer. Ubuntu 22.04 comes with 2.34, so [update Git](docs/guide.md#if-something-is-wrong) there. Koi brings Python and tmux itself if they are missing, and it never asks for your password.

| Your computer | How to install | Tested with |
|---|---|---|
| **Linux** | In a terminal, run the two commands below | Automatic tests and real agents |
| **macOS** | In the Terminal app, run the two commands below | Automatic tests on a Mac, not with real agents yet |
| **Windows 10 or 11** | Set up WSL 2 first (see [Install in the guide](docs/guide.md#install)), then run the two commands in the Ubuntu window | A real agent on a Windows PC, and automatic tests on GitHub's Windows computers, with WSL 2 |
| **A server** | Connect with SSH, run the two commands there, then see [Use it on another computer or server](docs/guide.md#use-it-on-another-computer-or-server) | |

    curl -fsSL https://github.com/Shinn0x/koi/releases/latest/download/install.sh | sh
    koi up

If it says that `koi` was not found, run the line that the installer shows under "Add it to your path". Then open a new terminal and type `koi up`.

`koi up` prints an address. Open it in your browser. The long key in it keeps other people out, so don't share it.

**Windows:** the guide has the [steps for WSL 2 and Claude Code](docs/guide.md#install). Do them first, then run the two commands above in the Ubuntu window. Open the address in your normal Windows browser.

**With Docker (Linux only, optional):** the page runs in a container, and the helper still runs beside it.

    docker run --rm shin31/koi install | sh
    koi up --docker

## Your first agent

1. Click **New agent** on the page.
2. Write what you want to make, and choose a folder.
3. Click **Plan it first** to see a plan, or **Start without a plan**.

A robot arrives on its own island. When it turns orange, it has a question for you.

## Every day

| Type this | What it does |
|---|---|
| `koi up` | Opens the page and shows its address |
| `koi down` | Closes the page. Your agents keep running |
| `koi doctor` | Shows what is missing and how to fix it |
| `koi update` | Gets the newest Koi. Your agents keep running. Then reload the page in your browser |
| `koi uninstall` | Removes Koi, after showing what it will remove. Your projects stay |

## Is it safe?

- The page is only open to your own computer, and it needs the key in its address.
- Koi uses the official `claude` program with your own sign-in. It never reads your login.
- Agents ask before they change files or run commands, unless you choose something else.
- Koi has no tracking, and it sends nothing to its maker. The page loads its fonts from Google.

More in [What Koi can and can't see](docs/guide.md#what-koi-can-and-cant-see).

## Need help, or have an idea?

Start with `koi doctor`. Then click **Help and about** at the bottom right of the page: it has answers to common problems, and ways to write to Shin.

## For developers

| Folder | What it is |
|---|---|
| `helper/` | The `koi` command. It runs on your computer, starts agents in tmux and reads Claude Code's files |
| `helper/page.py` | The small web server for the page, inside the helper or in Docker |
| `helper/system.py` | Everything that differs between Linux, macOS and WSL 2 |
| `web/` | The 3D page |

    (cd web && npm ci)
    node web/build.mjs                 # builds the page
    tests/all.sh                       # every test
    tests/real.py <a trusted folder>   # real agents, uses a little of your Claude usage
    python3 helper/pack.py             # prints the installer
    docker build -t koi:dev .

What is tested, and what isn't yet, is in the [release check](docs/RELEASE-CHECK.md).

## Made by

Naing Shin Thant Zaw (Shin), with Claude.

Koi is a personal project. Shin made it to solve their own daily problems and shares it for free. Nothing is for sale.

Koi isn't made or approved by Anthropic. "Claude" and "Claude Code" belong to Anthropic, and are only named here to say what Koi works with.

## License

MIT, see [LICENSE](LICENSE). Koi comes as it is, without any warranty.

The page is built with [Three.js](https://threejs.org) (MIT), [xterm.js](https://xtermjs.org) (MIT) and [highlight.js](https://highlightjs.org) (BSD 3-Clause). Their full licences are in the page, under **Help and about**, **About**, **Licences**.

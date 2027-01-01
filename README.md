<img src="web/icon.svg" width="72" alt="">

# Koi

**See all your Claude Code agents as little robots on floating islands, and take a project from idea to finished on one page.**

![Five projects on floating islands around a pond, each with its own robot](docs/public-page/islands.webp)

Koi is a web page that runs on your own computer. Say what you want to make, and [Claude Code](https://code.claude.com/docs) agents build it. Each agent is a small robot with its own island, so you can see who is working, who is resting and who needs you.

**[See the guide with pictures](https://claude.ai/artifact/TayixMCAVfdxR9xJZb56wQ)** or read the [full guide](docs/guide.md).

## What you can do

- **Start with an idea.** Describe it in your own words. Claude asks a few questions and writes a plan before any code.
- **Talk to your agents.** Send messages and pictures, answer their questions, and stop them.
- **Keep track of tasks.** Every project has To do, Doing, Review and Done.
- **Check the code.** Read each changed line, comment on it, and merge only when you like it.
- **Finish properly.** Koi checks the tasks, tests, common kinds of secret keys, setup steps and unsaved work.
- **Choose how they work.** Pick the model, its effort, and what an agent may do without asking.
- **Get an alert** when an agent needs you, finishes or fails.
- **Find the results.** Files and links from an agent are in one place, and you can open them there.
- **Know your usage.** See how much of your Claude plan is used, and when it starts again.
- **Tidy up safely.** When you remove an agent, its tasks go too. Koi asks first, you can undo it, and your files stay.

## Install

You need Claude Code, and you need to be signed in to it: type `claude` once and follow the steps. Git is needed for code reviews. Koi brings Python and tmux itself if they are missing, and it never asks for your password.

| Your computer | How to install | Tested with |
|---|---|---|
| **Linux** | In a terminal, run the two commands below | Automatic tests and real agents |
| **macOS** | In the Terminal app, run the two commands below | Automatic tests on a Mac, not with real agents yet |
| **Windows 10 or 11** | Set up WSL 2 first (see below), then run the two commands in the Ubuntu window | Not tested on a real Windows PC yet |
| **A server** | Connect with SSH, run the two commands there, then see [Use it on another computer or server](docs/guide.md#use-it-on-another-computer-or-server) | |

    curl -fsSL https://github.com/Shinn0x/koi/releases/latest/download/install.sh | sh
    koi up

`koi up` prints an address. Open it in your browser. The long key in it keeps other people out, so don't share it.

**Windows:** open PowerShell, run `wsl --install`, restart, and open the new Ubuntu window. Install Claude Code there and sign in, then install Koi there. Open the address in your normal Windows browser.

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
| `koi update` | Gets the newest Koi. Your agents keep running |
| `koi uninstall` | Removes Koi, after showing what it will remove. Your projects stay |

## Is it safe?

- The page is only open to your own computer, and it needs the key in its address.
- Koi uses the official `claude` program with your own sign-in. It never reads your login.
- Agents ask before they change files or run commands, unless you choose something else.
- Koi has no tracking, and it sends nothing to its maker.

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

Naing Shin Thant Zaw (Shin) and Claude. Koi is a personal project, not an official Anthropic product.

## License

MIT, see [LICENSE](LICENSE)

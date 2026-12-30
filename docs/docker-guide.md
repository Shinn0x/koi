# Koi guide

Koi has two parts:

- **The page** runs in a Docker container. A container is a small sealed box with a program and everything it needs. An **image** is the recipe the box is made from.
- **The helper** is one small file that runs on the computer itself. The container can't see your Claude Code agents, so the helper reads them and passes them on.

## Install

You need Linux, Docker, Claude Code, Python 3.10 or newer, and tmux. The installer tells you if something is missing.

Install Koi and open the page:

    docker run --rm shin31/koi install | sh
    koi up

`koi up` prints an address. Open it in your browser. The long key in the address keeps other people out, so don't share it.

## Every day

| Type this | What it does |
|---|---|
| `koi` | Starts an agent in the folder you are in |
| `koi ls` | Lists your agents |
| `koi attach <name>` | Goes back to an agent. Close the window to leave it running |
| `koi allow` | Lets the page use a folder outside your home. Inside your home you don't need it |
| `koi up` | Starts the page and shows its address |
| `koi url` | Shows the address again |
| `koi down` | Stops the page. Your agents keep running |

You don't need the terminal to start an agent. On the page, click **New agent** and choose where it works:

- Click **Browse** and pick a folder like in any file window: one click selects, two clicks open. Or type the path.
- Koi then asks **Should Koi create a new folder for this project?** Choose **Yes** and give it a name for a brand-new project, or **No** to work in the folder you picked.

Agents you start with plain `claude` show up by themselves, but you can only watch those. Start agents with `koi`, or with **New agent** on the page, to message and stop them.

When Claude has questions, the page shows them one at a time with choices to click. You can also type your own answer or skip them. Only a few things, such as approving a plan, still need the agent's own terminal, and the page shows the command to get there.

When a robot stops working on a project, the page asks **Is this project done?** Say yes and its building is finished at once. You can still send it messages.

## Use it on another computer or server

Koi shows the agents of the computer it is installed on. On the other computer, do the same install as above.

If that computer is a server, the page is only open to the server itself. This is on purpose. To see it, run this on your own computer and leave it open:

    ssh -L 4747:localhost:4747 your-server

Then type `koi url` on the server and open that address in your own browser. If Koi also runs on your own computer, use another number for the server: `ssh -L 4748:localhost:4747 your-server`, and change 4747 to 4748 in the address.

To keep agents running after you log out of a server, run this there once:

    sudo loginctl enable-linger $(id -un)

## Update

    docker pull shin31/koi
    docker run --rm shin31/koi install | sh
    koi up

Agents that are running keep running.

## Remove Koi

    koi down
    systemctl --user disable --now koi
    rm ~/.local/bin/koi ~/.config/systemd/user/koi.service
    rm -r ~/.local/state/koi
    docker image rm shin31/koi

Agents started with `koi` keep running until you close them, so stop them first.

## If something is wrong

| You see | Do this |
|---|---|
| `permission denied` with `docker.sock` | Run `sudo usermod -aG docker $USER`, then log out and in |
| `pull access denied` | Check the name for typos: it is `shin31/koi`. If it still fails, run `docker logout` and try again |
| `port is already allocated` | Something else uses 4747. Try `KOI_PORT=4750 koi up` |
| "Koi needs its key" | Run `koi url` and open that address |
| "Koi's helper isn't answering" | Run `systemctl --user restart koi`. To see why: `journalctl --user -u koi` |
| `koi: command not found` | Open a new terminal. If it stays, add `~/.local/bin` to your path, as the installer explains |

## What Koi can and can't see

- The container has no access to your files or to `~/.claude`. It gets one read-only folder with the helper's socket and the key.
- The page can start agents in any folder inside your home, but not in hidden ones such as `.ssh`.
- The helper only offers files that agents made inside their own folder. It never offers hidden files, keys or passwords.
- Koi doesn't change your Claude Code settings.

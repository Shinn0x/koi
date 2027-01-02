<img src="../web/icon.svg" width="72" alt="">

# Koi guide

Koi has two parts:

- **The page** shows your agents. It opens in your browser, and only on your own computer.
- **The helper** is a small program that runs in the background. It reads your Claude Code agents and serves the page.

The first time you open the page, a short welcome shows you, step by step, what Koi is, what the robots and their colours mean, what you can make, how a bigger project gets finished, and how to move around. You find it again under **Help and about**, at the bottom right, or under **…** on a phone. **Help** has answers to **Common questions** and a button to write an email to Shin. **About** says what Koi is and who made it, with Shin's email, LinkedIn, GitHub and website. **Licences** there shows the licences of Koi and of the free libraries in it.

When an agent shows you a picture, for example a mockup, you see it right in the chat. Click it to see it large. A web page that it made has a line that opens it. Clicking the name of a file in the chat opens it too. Koi shows files from the agent's project folder, and the ones an agent names from Claude's own temporary folder.

In the window of a file you choose how large things are. **−** and **+** change the picture, the text or the web page, and a click on the percentage brings back the normal size. You can also hold Ctrl and turn the mouse wheel on a picture or a text, and move a large picture with the mouse. The button with two arrows uses the full window. Drag the corner at the bottom right to change the window itself. Nothing gets too small to read or leaves the screen, and Koi remembers what you chose.

## The islands

You move around like on a map:

- Drag to move. Scroll to go to the place under the mouse, or away from it.
- Walk with the arrow keys or W A S D. Q and E turn, plus and minus go nearer and farther.
- Drag with the right mouse button to turn.
- On a phone, one finger moves, and two fingers zoom and turn.
- Double-click an island to go there. Press Esc or **All islands** to see everything again.

Every agent works on an island of its own, with its own bridge to a **main island**. Agents rest there when they have nothing to do.

- A main island has nine places. The tenth agent brings a second main island, the nineteenth a third, and so on.
- All main islands have the same size and height. Each has a look of its own: koi garden, beach, snow, camp, moon and city. Then the looks start again.
- A wide bridge joins each one to the first main island.
- Agents of one project stay together while there is room.
- Nobody moves when an agent comes or leaves, as long as there is space. A main island without agents goes away.

To see only some agents, click **needs you**, **testing**, **working** or **resting** at the top. The other islands hide, and every island keeps its place. The list on the left follows too. To see everybody again, click the same button once more, **Show all** above the list, or **All islands**. Esc works too. The choice stays when you open **Tasks**.

**Testing** means that tests run, and Koi says where: **on this computer** or **on GitHub**. It also counts when the agent has already answered and its tests go on in the background, when it waits for the tests on GitHub, and when its sub-agent runs them. Then it stays at its desk, its project says **Testing now**, and above the message box you read **Not finished yet**. Koi knows this from what the agent does. It doesn't ask GitHub itself, so when an agent only pushes and doesn't wait for the tests there, it shows as resting.

## Install

You need Claude Code, installed and signed in, and one of these systems:

| System | Where to type the commands | Tested with |
|---|---|---|
| Linux | A terminal | Automatic tests and real agents |
| macOS | The Terminal app | Automatic tests only, so far |
| Windows 10 or 11 | A WSL 2 window (Linux inside Windows) | A real agent on a Windows PC, and automatic tests on GitHub's Windows computers, with WSL 2 |

**On Linux and macOS**, get Claude Code ready first. A new Ubuntu has no `curl` and no Git, so run `sudo apt update` there, then `sudo apt install curl git`. If you don't have Claude Code yet, run this:

    curl -fsSL https://claude.ai/install.sh | bash

If it says that `~/.local/bin` is not in your PATH, run the line it shows. Then open a new terminal, run `claude`, follow the sign-in steps and type `/exit`.

**On Windows**, do these steps first:

1. Open PowerShell with **Run as administrator**, run `wsl --install`, and restart your computer.
2. Open PowerShell again, run `wsl -d Ubuntu`, and make up a username and a password. If it says that there is no distribution with that name, run `wsl --install -d Ubuntu` first.
3. Install Claude Code in Ubuntu, even if you already have it on Windows:

       curl -fsSL https://claude.ai/install.sh | bash

4. Close the window. Open PowerShell and run `wsl -d Ubuntu` again, so that Ubuntu finds the new program.
5. Run `claude`, follow the sign-in steps, then type `/exit`.

Type the next commands in this Ubuntu window too, and open the address in your normal Windows browser.

**On all systems**, install Koi and open the page:

    curl -fsSL https://github.com/Shinn0x/koi/releases/latest/download/install.sh | sh
    koi up

If it says that `koi` was not found, run the line that the installer shows under "Add it to your path". Then open a new terminal and type `koi up`.

`koi up` prints an address. Open it in your browser. The long key in the address keeps other people out, so don't share it.

The installer never asks for your password. If Python 3.10 or tmux is missing, it downloads its own copy into Koi's folder and leaves the rest of your computer alone.

Koi doesn't install Git. You need it for reviews, and Git 2.38 or newer to add an agent's work to your project. `git --version` shows which one you have. On a Mac without Git, run `xcode-select --install`. Ubuntu 22.04 comes with 2.34, so [update it](#if-something-is-wrong) there.

## Every day

| Type this | What it does |
|---|---|
| `koi` | Starts an agent in the folder you are in |
| `koi ls` | Lists your agents |
| `koi attach <name>` | Goes back to an agent. Close the window to leave it running |
| `koi allow` | Lets the page use a folder outside your home. Inside your home you don't need it |
| `koi up` | Opens the page and shows its address |
| `koi url` | Shows the address again |
| `koi down` | Closes the page. Your agents keep running |
| `koi doctor` | Shows what is missing and how to fix it |
| `koi update` | Gets the newest Koi. Agents that are running keep running. Then reload the page in your browser |
| `koi uninstall` | Removes Koi, after showing what it will remove |

You don't need the terminal to start an agent. On the page, click **New agent**:

1. Write what you want to make, or click an example and change its text. Koi suggests a type and a name. You can change both.
2. Under **Folder**, choose **New folder** or **Existing folder**. Type a path, pick a recent one or click **Browse**. The full path is always shown at the bottom.
3. For a new folder, click **Plan it first** or **Start without a plan**. For an existing folder, click **Start agent**. Ctrl+Enter makes a plan first in a new folder, and starts the agent in an existing one.

**More options** has the model and what Claude may do without asking:

- **Ask me first**: it asks before each change, and you accept the result.
- **Change files, ask the rest**: it changes project files by itself, and asks before most commands.
- **Do it all**: it doesn't ask, and there is no Accept at the end. Claude Code checks its steps and stops risky ones, but that check can be wrong.
- **Plan**: it writes a plan and changes nothing until you say so.

You can change this at any time: for one agent under its chat, or for a whole project with the button at the top of its tasks. If an agent is waiting for your answer, the new choice starts after it. Agents ask first unless you choose something else. Koi remembers your last choice, except **Do it all**.

The model works the same way. Open **Rules**, then **Model**, to choose one for all projects or for a single project. Each model has its own effort levels, from Low to Max. More effort means longer thinking, and it uses more of your plan. You can also change both for one agent under its chat. Koi shows the models that Claude Code offers your account, so the list is always up to date. If you close the window, what you typed is still there when you open it again.

Agents started with `koi` in a terminal are different: they begin with what your own Claude Code settings say. You can change it under their chat.

Agents you start with plain `claude` show up by themselves, but you can only watch those. To go on with one in Koi, click **Continue in Koi** and close its other window. Agents that you start with `koi`, or with **New agent** on the page, can get messages and be stopped right away.

**New agent** has two more tabs. **Git address** copies a project from the internet to your computer. **Old conversations** lets you go on with an agent that has ended. To find any agent or action, press Ctrl+K.

The islands are the main view:

- The label on a robot says what it does, or when it took its last step: **Last step 12 s ago**. If that number keeps growing, it may be stuck.
- Click a robot to open its panel. A small menu on its island has **Message**, **Tasks**, its results and **Stop**. Double-click an island to go there and open its panel. Click empty space to see them all again.
- A name is gold while the agent works, pale gold while its tests run, blue while it rests, and orange when it needs you.
- **About**, the first tab of the panel, says what the agent was asked, what it does now, who else works on the project, and where the project is.
- The list on the left puts agents under their project. Click a project to go to its tasks. The button at the top hides the list.
- The moon at the top turns on dark mode, and the sun turns it off. On a phone, press **…** and choose **Dark mode** or **Light mode**. Until you choose, Koi follows your computer.
- **Look** changes the style. Clay and Sketch are light and have a sun beside them. **Dark mode** has a moon and is the same as the moon button at the top. **Flying fish** and **Leaves and wind** in the same menu can be turned off. The leaves and the wind stand still when your computer asks for less motion.

Click an agent to open its panel:

- Drag the left edge to make it wider or narrower. Double-click the edge for the normal size. The buttons at the top minimize it, bring back your size, or use almost the full page. Koi remembers the size.
- With the keyboard, go to the edge with Tab. The arrow keys, Page Up, Page Down, Home and End change the size, and Enter brings back the normal one.
- Sub-agents are in one line under the tabs. Click the line to see them all, and click one to see what it does. **Escape** goes back.
- **Add** starts a new sub-agent. Write what it should do, and choose what kind of helper it is. The main agent passes your words on, and Koi compares them: the sub-agent's chat says whether it got exactly your words.
- Every message shows its time, and a line marks each new day. Open the steps to see when each one was. The **Projects** list shows when something last happened with each agent.
- If you scroll up in the chat, it stays where you are, and older messages come by themselves, back to the very first one. Two buttons appear then: the arrow goes to your message above, and **Jump to latest** brings you to the newest message.

When Claude has questions, the page shows them one at a time with choices to click. You can also type your own answer or skip them. You can read and approve a plan here too.

You can say yes once you have seen the whole text. If it is long, scroll to its end first. If the text is missing, click **Try again** or **Open Terminal**.

Only a few things, such as a question that is too long to show, still need the agent's own terminal. You open it under **...** at the top of its panel, with **Open its terminal**. That agent then keeps a **Terminal** tab, also after a reload, until you choose **Remove the Terminal tab** in the same menu.

An agent's reply is a card with its face. What it did on the way is the quiet line above it. **Copy** takes the whole reply, one command, one piece of code or a quoted text. A click on a `name` in the text copies that.

Click **Rules** at the top to change what Claude reads before it works. The button follows what you look at: with an agent selected it opens the rules of its project, and with nothing selected the rules for all projects. On a phone it is in the **...** menu.

- **All projects** is the `CLAUDE.md` in your Claude settings folder. The other tab has the name of a project, and is the `CLAUDE.md` in that project. A label beside the title says which one you are changing: **Every project** or **Only** and the project's name.
- Choose another project from the list at the top. Projects with running agents come first, and a tick shows which ones already have rules. If you have unsaved changes, Koi asks what to do with them.
- A project without rules starts with a short text that fits it, such as its test command. Nothing is created until you save.
- **Add a rule** puts a common rule in your text. A second click takes it out again, unless you changed it.
- **Write it from my code** starts a Claude agent that reads the project and drafts the rules in the editor. It uses a little of your Claude usage. It can only read: it can't run commands, change files or open files with secrets. You check the draft and save it yourself.
- You see every changed line before you save, and **Undo** puts the old text back. Koi keeps the last 20 versions, under **More**, **Old versions**.
- If another program changed the file while you were typing, Koi says so and lets you choose. Your text is never lost.
- Agents that are already running may need a restart to read new rules. Koi offers it for agents that are resting, and never does it alone.

When a robot without a task stops working on a project, the page asks **Is this project done?** Say yes and its building is finished at once. You can still send it messages.

## Projects, from idea to finished

**Plan.** In **New agent**, describe your idea and click **Plan it first**. Claude asks a few questions and writes a plan with features and tasks. No code is written until you approve it. Then Koi creates the folder, a Git repository, a README and the first commit. It makes a GitHub repository only if you click for it, and that one is private unless you change it.

**Tasks.** Click **Tasks** at the top to see the tasks of all projects. **Tasks** on an island or in an agent's panel shows only that project. A sheet slides up over the islands, so you still see the robots at work. Drag its handle to make it bigger, smaller or to close it. **Add new to-do** also lists the folders where an agent works.

- **To do:** click **Add new to-do**, write what should be done, with details if it needs any, and click **Add**. **Add documents** gives the task files that its agent should read, for example a PDF, a Word file, a table or a picture. You can also drop files on the window or paste a picture. A task can have up to 10, each up to 10 MB. Click one to look at it. If you close the window before you add the task, your text and documents are still there when you open it again. **Edit**, under **…** on a card, opens the same window for a task you already have.
  - Koi keeps its own copy of each document, in its folder on your computer. Your own file stays where it is. An agent may read these copies without asking you, but not change them. An agent that was started before Koi 1.1.1 asks you first. Files that can hold passwords or keys, such as `.env`, are refused. A copy that no task needs any more is deleted after a week.
  - **Who does it:** each card shows who will do it. Koi suggests an agent that is resting and already knows the project, also when its last task is still in Review. It suggests a new one only when nobody is free. Click the name to choose someone else, or **Wait for** an agent that is busy. Then the task starts by itself.
  - **Start** on a card begins at once, with the agent you see there. **Start next task** at the top first asks who does it. Choose one and click **Yes, start**, or **Yes, wait** for an agent that is busy.
  - **An agent that asked you something** gets no new task until you answer it, or mark its work as done. You can still choose **Wait for** it. Then the task starts after your answer.
- **Doing:** an agent works on it. Click the card and its robot lights up. If it has a question, the card says **Answer**.
- **Review:** the agent has finished, and its tests have ended too. **See changes** or **See what it did** shows its work. **Mark done** first asks what to do with changed files: add them to your project, save them, or only mark the task done. To tell the agent what to change, choose **Send back** under **…**, or write to it in the chat.
- **Done:** a task goes there when you merge its changes, or when you click **Mark done**.

Every card says when the task was added, started, finished or done. Point at a time to see it to the second.

To change the order, drag a card, or choose **Do this next** under **...**. **Remove** is there too. It asks first and says what goes and what stays. **Remove from Tasks** in the menu at the top removes a project's tasks, never its folder.

**Agents go with their work.** When you remove a task, its agent goes too if that was its only task. When you remove a project, its agents go too. An agent stays if it is still working, or has another task or project. Koi says who goes and who stays before you confirm, and **Undo** brings everything back for a few seconds.

**Tidy up** appears when agents have finished all their tasks and their work is merged. Tick the ones that can go. Their tasks go with them. Koi never removes an agent by itself.

**Removing an agent** also removes its tasks. Koi names them and asks first, and **Undo** brings everything back for a few seconds. When it is the last agent of a project, you can tick a box to remove the project's other tasks too. Your files always stay.

**Own copies.** In a Git project, each agent you start on the page works in its own copy on its own branch, so two agents don't get in each other's way. Your project folder only changes when you merge. This needs a first commit, and Claude Code 2.1.133 or newer. You can turn it off for a new agent under **More options**. Agents started with `koi` in a terminal work in your project folder itself.

**Review.** When an agent has changed files, click **Review** in its panel.

- The files are on the left, the code in the middle and the chat on the right. Tick a file when you have seen it.
- Click a line to write a comment. **Ask for changes** sends all comments at once, and the answers appear under them. **Show only what changed since** hides what you already read.
- **Run tests** uses a command you set. **Preview** starts a web app.
- **Mark done** (or **Looks good**, when the agent has no task) asks one question, for what makes sense in your project. It is the same question as on the task card, and then the task is done. When the agent has its own copy: **Add to project**. When it worked in your project folder: **Save**, which makes a point you can go back to. Under **More** you can save without adding it yet, or only mark it as reviewed. The Git words for it are there too.
- **Without Git** there is nothing to add or to save. **Mark done** on the task moves it to Done. The first time, Koi says what Git would add and offers to turn it on.
- **Undo the changes** is under **...**. Koi saves a backup first.
- **Escape** goes back to where you were.

**Finish.** When all tasks are done, click **Finish project** at the top of its tasks.

- Koi checks five things: tasks, tests, secrets in Git, setup steps in the README, and work that isn't committed. **Fix this** asks an agent to help. Koi knows the common kinds of keys, but it can't find every secret.
- Then you can push, open a pull request or run your own deploy command. Koi shows what will happen first.
- At the end you get a summary, and the project goes to the **Archive**, in the same menu. You can reopen it there.

## Learn with a teacher

Press **New agent**, write what you want to learn, and choose **Learn**. Then say how much you know already, and press **Start learning**.

The agent makes a plan of small steps. Every step works the same way: it explains a little, shows one example, and then it's **your turn**. It waits until you have done the exercise.

- **I did it** asks your teacher to check your work. The next step comes only when it is right.
- **Give me a hint** gives a small hint, not the answer. Ask for the answer when you want it.
- **Explain it again** uses other words and a new example.
- The top of the chat shows your step. **All steps** shows the whole plan.

The plan and your progress are in `LEARNING.md` in the project folder, so you can go on another day. Your teacher works in your own folder, not in a copy, so it can see your exercises. It can read files and run commands there. What it can't see, such as a page in your browser, it asks you about.

## Usage limits

The ring at the top shows how much of your Claude plan is used: the session limit, or the weekly one (“Week 92%”) when that is almost full. Point at it, click it or reach it with Tab to see both, with their reset times. It is orange from 80% and red at 100%. The numbers come with an agent's answers, so **No data yet** is normal at first. With an API key there is no ring.

When a limit stops an agent, it goes to its main island and sleeps:

- **Asleep until 3:45 PM:** Claude Code waits and goes on by itself. Leave the agent open and the computer on. Messages you write wait until it has woken up and finished.
- **Don't continue** ends that. Your messages stay until you press **Send them now**.
- **Wake up at reset** is there when it won't go on alone, for example when a weekly limit resets days later.
- If your computer slept through the reset, the agent **needs you**: press **Continue**.

If you turned automatic continue off in Claude Code, Koi leaves it off. Agents that were running before you updated Koi give numbers after a restart.

## Alerts

Koi can tell you when an agent needs you, finishes or fails, while you do something else. Alerts are off until you turn them on: click the bell in the top bar, then **Turn on alerts**. On a phone, press **…** and choose **Alerts**.

- **What it says:** the agent's name and one fact, such as "my-shop needs you". Never a command, a file or a message. You can hide the name too.
- **Who shows it:** your browser while the page is open, and your computer when it is closed. You get one alert, however many tabs are open. Click it to go to the chat where it happened. If your browser shows the alert, you go to the tab that is already open. An alert of your computer can only open a new tab, so that one takes over, with everything you typed, and the old tab closes. On a Mac only the browser's alerts can be clicked. To get the browser's alerts, open **Alerts** and choose **Show them in this browser**.
- **Pause 1 hour** keeps everything quiet for a while. What happens in that time isn't shown later.
- **Send a test** shows whether it works. Do Not Disturb and your system's settings can hide alerts, and Koi can't see that.

"Finished" means Claude stopped working, not that the work is good. While one of its sub-agents still works, or something it started still runs in the background, such as a test server, Koi doesn't call it finished. "Needs you" comes once for each question. Agents you started with plain `claude` can say that they need you or finished, but not that they failed. Alerts only reach the computer Koi runs on, not your phone.

## Use it on another computer or server

Koi shows the agents of the computer it is installed on. On the other computer, do the same install as above.

If that computer is a server, the page is only open to the server itself. This is on purpose. To see it, run this on your own computer and leave it open:

    ssh -L 4747:localhost:4747 your-server

Then type `koi url` on the server and open that address in your own browser. If Koi also runs on your own computer, use another number for the server: `ssh -L 4748:localhost:4747 your-server`, and change 4747 to 4748 in the address.

To keep agents running after you log out of a server, run this there once:

    sudo loginctl enable-linger $(id -un)

## With Docker

You don't need Docker. If you like to run things in it, on Linux you can:

    docker run --rm shin31/koi install | sh
    koi up --docker

Then the page runs in a **container**, a small sealed box with a program and everything it needs. An **image** is the recipe the box is made from. The box can't see your files or your agents, so the helper still runs on the computer itself and passes them on.

`koi up` remembers your choice. `koi up --no-docker` goes back, with the same address.

## Remove Koi

    koi uninstall

It shows what it will remove and asks first. Your projects and your Claude Code settings stay. If agents are still running, it stops and names them, so you can finish them first.

## If something is wrong

Start with `koi doctor`. It checks everything and shows how to fix what is missing. On Windows, open PowerShell, run `wsl -d Ubuntu` and type these commands there.

| You see | Do this |
|---|---|
| `koi: command not found` | On Linux, run `echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc`. On a Mac, run `echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc`. Then open a new terminal |
| "Port 4747 is used by another program" | Try `KOI_PORT=4750 koi up` |
| "Koi needs its key" | Run `koi url` and open that address |
| "Koi's helper isn't running" | Run `koi up` |
| "Trying a merge first needs Git 2.38 or newer" | Update Git. On Ubuntu 22.04, run `sudo add-apt-repository ppa:git-core/ppa`, then `sudo apt update`, then `sudo apt install git`. The work stays in the agent's own copy until you add it. To undo a merge, Koi needs Git 2.40 |
| No alerts appear | Click the bell, then **Send a test**. `koi doctor` says whether this computer can show them. On Linux they need `notify-send` |
| macOS asks whether `python3` or `tmux` may open a folder | Say yes for folders your agents should work in. You can change it in System Settings > Privacy & Security > Files and Folders |
| On Windows, agents stop when you close WSL | Open PowerShell, run `wsl -d Ubuntu`, then `koi up`. `koi doctor` says whether Koi can keep WSL open |
| `permission denied` with `docker.sock` | Only with `--docker`: run `sudo usermod -aG docker $USER`, then log out and in |

## What Koi can and can't see

- The page is only open to your own computer, and it needs the key.
- The page can start agents in any folder inside your home, but not in hidden ones such as `.ssh`, and not in `Library` on a Mac.
- The helper only offers files that agents made inside their own folder, and pictures or documents in Claude's own temporary folder when the agent names them in a reply. It never offers hidden files, keys or passwords.
- Documents that you add to a task are copied into Koi's own folder on your computer. Agents that Koi starts may read them there without asking. Koi refuses files whose names say that they hold passwords or keys, such as `.env`.
- Koi doesn't change your Claude Code settings, and never reads your Claude login. For **Rules** it opens two files only: `CLAUDE.md` in your Claude settings folder, and `CLAUDE.md` in the project you chose. To keep your own status line working, it reads the `statusLine` entry of your settings, and nothing else in there.

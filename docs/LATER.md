# Ideas for later

Not built, and nothing depends on them.

## Small things that could be better

- Undo after removing a sub-agent or an agent's copy.
- Close a Preview that is still open after Koi itself crashed.
- Long messages reach Claude in a wrapper that Claude Code adds to pasted text. Koi shows them normally.
- An agent's copy whose merge was undone can't be removed from the page yet.
- Copies that a `WorktreeCreate` hook puts somewhere else aren't found.
- Alerts that come during a pause aren't shown afterwards.
- Browsers also send the page's key to other programs on `localhost`, whatever their port. Koi moves the page away from `127.0.0.1`, so a preview opened there doesn't get it.
- Measure how smooth the bigger center island is on a weak computer.
- Windows without WSL 2. A first proof works on GitHub's Windows machine, the rest isn't finished.

## Needs a machine or an account to try

- macOS and Windows with real Claude, and ARM computers.
- Push, pull request and a new repository on the real GitHub.
- Signing in to Claude and GitHub from the page.
- A real usage limit: the words and the menu that Claude Code shows then.
- A real phone and a screen reader.

## Bigger ideas

- Everything on the islands, without a second view: tasks as signs and boxes on each island (direction C of 1 January 2027). Nice to look at, but hard with many tasks, with the keyboard and on a phone.
- Alerts on a phone. Today they only reach the computer Koi runs on.

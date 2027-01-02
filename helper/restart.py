"""Closes a resting agent the normal way and opens it again with the same conversation, so that it reads its rules again.
Only when you ask. The official way: /exit, wait until the program is gone, then claude --resume <its session>."""
import os, signal, time
import screen
from talk import LEVELS, MODES

CLOSED = 'Closed for a restart, but it didn’t open again. Its conversation is safe.'


class Restarts:
    def __init__(self, koi, refused, scan, alive): self.koi, self.no, self.scan, self.alive, self.now, self.closed, self.leave, self.come = koi, refused, scan, alive, set(), {}, 15, 25  # closed: agents that didn't open again, and how to try once more

    def plan(self, a, s):
        """What to start. Claude Code itself remembers the conversation and its model, but not its effort. The permission mode is the one it had, and never one without checks."""
        if not os.path.isdir(a['folder']): raise self.no(409, 'Its folder isn’t there any more, so Koi left it running.')
        return a['folder'], [*self.koi.claude, *(['--worktree', a['copy']['name']] if a['copy'] else []), '--settings', self.koi.hooks(a['folder'], bool(a['copy'])), *(['--permission-mode', a['mode']] if a['mode'] in MODES else []), *(['--effort', a['effort']] if a['effort'] in LEVELS else []), *(['--resume', s.sid] if s.story.log else [])], s.sid if s.story.log else None

    def resting(self, s):
        """Checked right before Enter too, because an agent can start to work at any moment."""
        return self.live(s.info['pid']).get('status') == 'idle' and not self.koi.open_asks(s.sid)

    def live(self, pid): return next((i for i in self.scan(self.koi.home).values() if i['pid'] == pid), {})
    def pane(self, name):
        dead, _, pid = self.koi.tmux.run('display-message', '-p', '-t', f'={name}:', '#{pane_dead} #{pane_pid}').stdout.strip().partition(' ')
        return (int(pid or 0), dead == '1') if dead else (0, True)  # a closed one has no number any more

    def hold(self, name, on): self.koi.tmux.run('set-option', '-w', '-t', f'={name}:', 'remain-on-exit', 'on' if on else 'off')  # without this its tmux session goes away with the program

    def restart(self, name):
        with self.koi.lock:
            if name in self.now: raise self.no(409, 'It is already restarting.')
            self.now.add(name)
        try:
            with self.koi.hand(name): self.over(name)  # nobody else types into it meanwhile, and waiting messages keep waiting
        finally: self.now.discard(name)

    def over(self, name):
        with self.koi.lock:
            a, s = self.koi.find(name); again = self.closed.get(name)
            if not again:
                if a['ask'] or a['state'] == 'need': raise self.no(409, f"{a['name']} has a question. Answer it first.")
                if a['asleep'] and a['asleep']['wakes']: raise self.no(409, f"{a['name']} is asleep until its limit resets. A restart would end that wait.")
                if a['background']: raise self.no(409, f"A command that {a['name']} started is still running. It would stop too, so Koi left it alone.")
                if not s or a['state'] != 'rest' or not self.resting(s): raise self.no(409, f"{a['name']} is working. Wait until it rests, then restart it.")
        try:
            if not again: again = self.plan(a, s); self.close(name, s, a['copy']); self.gone(name, s.info['pid'])
            self.open(name, *again); self.closed.pop(name, None); self.hold(name, False)
        except self.no as e:
            if e.status == 500: self.closed[name] = again
            else: self.closed.pop(name, None); self.hold(name, False)
            raise

    def close(self, name, s, copy=None):
        """Types /exit. In its own copy it would ask whether to delete that, or do it without a word when nothing changed, so there its terminal is closed instead. If the message box already holds something you typed, it is left as it was."""
        k, full = self.koi, self.no(409, 'There is something in its terminal that Koi doesn’t want to disturb. Open its terminal under “…”, then try again.')
        if not k.watch(name, lambda t: screen.prompt(t) == ''): raise full
        if copy: return self.shut(name, s)
        k.tmux.paste(name, '/exit')
        if not k.watch(name, lambda t: screen.prompt(t) == '/exit') or not self.resting(s): k.tmux.key(name, *['BSpace'] * 5); raise full
        self.hold(name, True); k.tmux.run('set-option', '-t', f'={name}:', '@koi_conversation', s.sid); k.tmux.key(name, 'Enter')  # while it is closed, nobody else can open its conversation

    def shut(self, name, s):
        self.hold(name, True); self.koi.tmux.run('set-option', '-t', f'={name}:', '@koi_conversation', s.sid)
        try: os.kill(s.info['pid'], signal.SIGHUP)
        except ProcessLookupError: pass

    def gone(self, name, pid):
        end = time.time() + self.leave
        while time.time() < end:
            now, dead = self.pane(name)
            if dead and not self.alive(pid): return
            time.sleep(.1)
        raise self.no(409, 'It didn’t close, so Koi left it alone. Open its terminal under “…”.')

    def open(self, name, folder, argv, sid):
        tmux = self.koi.tmux; at = ('-t', f'={name}:'); tmux.run('send-keys', '-R', *at, ';', 'clear-history', *at)  # Claude Code draws the conversation again
        r = tmux.run('respawn-pane', *at, '-c', folder, *argv); end = time.time() + self.come
        if r.returncode: raise self.no(500, CLOSED)
        tmux.run('set-option', *at, '@koi_folder', folder[:-1] + '\\;' if folder.endswith(';') else folder, ';', 'set-option', *at, '@koi_counts', '1')  # it has Koi's newest settings now, so it says how much of the plan is used
        while time.time() < end:
            pid, dead = self.pane(name)
            if dead: raise self.no(500, CLOSED + self.last_words(name))
            if (i := self.live(pid)) and (not sid or i.get('sessionId') == sid): return
            time.sleep(.1)
        raise self.no(409, 'It is open again, but it waits for something. Open its terminal under “…”.')

    def last_words(self, name):
        said = [l.strip() for l in self.koi.tmux.run('capture-pane', '-p', '-S', '-', '-t', f'={name}:').stdout.splitlines() if l.strip() and not l.startswith('Pane is dead')]; return f' It said: {said[-1][:200]}' if said else ''

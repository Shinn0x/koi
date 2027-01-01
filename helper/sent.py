"""What you sent to one agent, each message under its own id, and whether it is in the conversation yet. The page makes the id, so a message that Koi knows is never typed twice, and every tab shows the same.
A row of the conversation belongs to a message when it came after Koi pressed Enter, holds the same words and as many pictures, and no other message has it. Koi's own pictures even have a name that is there only once."""
import re, time
from message import tight

WAIT, NEAR, EARLY, KEEP = 20, 2, .05, 100  # EARLY: both clocks are this computer's, so a row from before Enter is another message
ID = re.compile(r'[A-Za-z0-9_-]{8,64}')
RESTARTED = 'Koi was started again before it could send this.'
LOST, UNSEEN = 'Koi typed it, but it never came into the conversation.', 'Koi typed it, but can’t see what this command did. Its terminal shows it.'
PASSED = 'Koi asked its agent to pass this on, but can’t see whether it arrived.'


def same(e, h):
    """Whether this row can be that message, by what is in it."""
    if h.get('unknown'): return e['text'].split()[:1] == [h['text']]
    if e['sub']: return bool(tight(e['text'])) and tight(e['text']) in tight(h['text'])  # its agent may have added a word
    if e['pictures'] and h.get('names'): return h['names'] == e['pictures']
    return h['pictures'] == len(e['pictures']) and tight(e['text']) in (tight(h['text']), tight(h['raw']))


class Sent:
    """states: sending (Koi types it), sent (Enter was pressed), arrived, failed, unsure. at: when Enter was pressed, 0 before that."""
    def __init__(self, saved, save):
        self.save, self.items = save, [{'sub': None, 'why': '', 'stuck': None, 'n': None, **e} for e in saved if isinstance(e, dict) and isinstance(e.get('id'), str) and isinstance(e.get('text'), str) and isinstance(e.get('pictures'), list) and isinstance(e.get('at'), (int, float)) and e.get('state') in ('sending', 'sent', 'arrived', 'failed', 'unsure')] if isinstance(saved, list) else []
        for e in self.items:
            if e['state'] == 'sending': e.update(state='sent') if e['at'] else e.update(state='failed', why=RESTARTED)

    def find(self, id): return next((e for e in self.items if e['id'] == id), None)

    def begin(self, id, text, pictures=(), sub=None):
        self.items = [e for e in self.items if e['id'] != id]; self.items.append({'id': id, 'text': text, 'pictures': list(pictures), 'sub': sub, 'state': 'sending', 'at': 0, 'why': '', 'stuck': None, 'n': None})
        old = [e for e in self.items if e['state'] == 'arrived'][:-KEEP]; self.items = [e for e in self.items if e not in old]; self.save()

    def pressed(self, id, done=True):
        if e := self.find(id): e['at'] = time.time() if done else 0; self.save()

    def taken(self, id):
        """It left the message box after all. From here on the conversation tells."""
        if e := self.find(id): e.update(state='sent', why='', stuck=None); self.save()

    def done(self, id):
        if (e := self.find(id)) and e['state'] == 'sending': e['state'] = 'sent'; self.save()

    def failed(self, id, why, stuck=None):
        if (e := self.find(id)) and e['state'] != 'arrived': e.update(state='failed', why=why, stuck=stuck); self.save()

    def drop(self, id): self.items = [e for e in self.items if e['id'] != id]; self.save()

    def match(self, heard, sub=None):
        """Finds the rows of messages that are on their way. heard: what is in the conversation, from Story."""
        ours = [e for e in self.items if e['sub'] == sub]; open = [e for e in ours if e['state'] != 'arrived' and e['at']]
        if open:
            taken = {e['n'] for e in ours}; free = [h for h in heard if h['n'] not in taken]
            for e in open:
                if h := next((h for h in free if h['at'] >= e['at'] - EARLY and same(e, h)), None): free.remove(h); self.take(e, h)
            for e in open:  # if Claude Code ever changes the words in a new way: the only row that came right after Enter
                if e['state'] == 'arrived' or sub or time.time() - e['at'] < 3: continue
                near = [h for h in free if -EARLY <= h['at'] - e['at'] < NEAR and h['command'] == e['text'].startswith('/')]
                if len(near) == 1: free.remove(near[0]); self.take(e, near[0], False)
            if any(e['state'] == 'arrived' for e in open): self.save()
        names = {e['n']: e for e in ours if e['state'] == 'arrived'}
        for h in heard:
            if (e := names.get(h['n'])) and h['line'] is not None: h['line'].update(id=e['id'], **({'t': e['text']} if e['text'] else {}))

    def take(self, e, h, words=True):
        """From now on only its id and its row count. The words stay only where the conversation has others."""
        e.update(state='arrived', n=h['n'], why='', stuck=None, text='' if not words or tight(e['text']) == tight(h['text']) else e['text'][:24000], pictures=[])

    def judge(self, since):
        """since: from when on nothing was on its way any more, because the agent rests with an empty message box. None while something can still be."""
        late = [e for e in self.items if e['state'] == 'sent' and since is not None and time.time() - max(since, e['at']) > WAIT]
        for e in late: e.update(state='unsure', why=PASSED) if e['sub'] else e.update(state='unsure', why=UNSEEN) if e['text'].startswith('/') else e.update(state='failed', why=LOST)
        if late: self.save()

    def back(self, text):
        """It is in your hands again, so it isn't on its way."""
        if e := next((e for e in reversed(self.items) if e['state'] != 'arrived' and not e['sub'] and tight(e['text']) == tight(text)), None): self.drop(e['id'])

    def view(self, sub=None, but=(), note=''):
        """What the page shows below the conversation."""
        return [{'id': e['id'], 'text': e['text'], 'pictures': e['pictures'], 'state': e['state'], 'why': e['why'] or (note if e['state'] == 'sent' else ''), 'stuck': e['stuck']} for e in self.items if e['state'] != 'arrived' and e['sub'] == sub and e['id'] not in but]

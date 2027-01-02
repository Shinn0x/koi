import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'helper'))
import lesson

PLAN = '''# Docker

Goal: my own small website.

- [x] 1. Run your **first** container
- [X] Step 2: Use `docker ps`
- [ ] Run a small [website](https://example.com)
  - [ ] a small thing inside a step
* [ ] my_file_name and __all__ of it

```md
- [ ] only an example
```

How we learn:
1. Teach one step
'''


class Lesson(unittest.TestCase):
    def setUp(self): self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.d = Path(self.t.name); self.f = self.d / lesson.NAME
    def test_the_steps(self):
        self.f.write_text(PLAN); self.assertEqual([(s['title'], s['done']) for s in lesson.read(self.d)], [('Run your first container', True), ('Use docker ps', True), ('Run a small website', False), ('my_file_name and all of it', False)])
    def test_no_plan_yet(self):
        self.assertIsNone(lesson.read(self.d)); self.f.write_text('# Docker\n'); self.assertIsNone(lesson.read(self.d)); self.assertIsNone(lesson.read(self.d / 'nowhere'))
    def test_a_change_is_seen(self):
        self.f.write_text('- [ ] One\n'); self.assertFalse(lesson.read(self.d)[0]['done']); self.f.write_text('- [x] One\n- [ ] Two\n'); self.assertEqual([s['done'] for s in lesson.read(self.d)], [True, False]); self.f.unlink(); self.assertIsNone(lesson.read(self.d))
    def test_only_a_plain_file_of_a_normal_size(self):
        other = self.d / 'secret.txt'; other.write_text('- [ ] not yours\n'); self.f.symlink_to(other); self.assertIsNone(lesson.read(self.d)); self.f.unlink()
        self.f.mkdir(); self.assertIsNone(lesson.read(self.d)); self.f.rmdir()
        if hasattr(os, 'mkfifo'): os.mkfifo(self.f); self.assertIsNone(lesson.read(self.d)); self.f.unlink()
        self.f.write_text('- [ ] One\n' + 'x' * lesson.BIG); self.assertIsNone(lesson.read(self.d))
    def test_never_too_much(self):
        self.f.write_text(''.join(f'- [ ] {"long " * 60}{i}\n' for i in range(90))); l = lesson.read(self.d); self.assertEqual(len(l), lesson.MOST); self.assertTrue(all(len(s['title']) <= 120 for s in l)); self.f.write_bytes(b'- [ ] \xff\xfe odd \x1b[31m\n'); self.assertNotIn('\x1b', lesson.read(self.d)[0]['title'])


if __name__ == '__main__': unittest.main()

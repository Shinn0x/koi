"""GitHub’s small computers run the same tests, but slower. SLOW makes every wait and every time limit longer there."""
import os
SLOW = 4 if os.environ.get('CI') else 1

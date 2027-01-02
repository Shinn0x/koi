#!/bin/sh
# Inside WSL on GitHub's throwaway Windows computers, from the folder of the project on the Windows side: every card, in the Chrome of Windows.
[ "${GITHUB_ACTIONS:-}" = true ] || { echo 'This only runs on GitHub’s own machines.' >&2; exit 2; }
export PATH="/opt/node/bin:$PATH" KOI_WINDOWS_NODE="/mnt/c/Program Files/nodejs/node.exe" KOI_WINDOWS_RELAY="$PWD/tests/windows_chrome.mjs"
cd ~/koi && exec node --test --test-concurrency=1 --test-timeout=840000 --test-reporter=spec tests/cards.test.mjs

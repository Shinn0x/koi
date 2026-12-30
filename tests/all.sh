#!/bin/sh
# Runs every test file at the same time and shows only what matters.
cd "$(dirname "$0")/.." || exit 1
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
for t in reader files folders control api install service public; do [ -f "tests/test_$t.py" ] || continue; (python3 -m unittest "tests.test_$t" >"$out/$t" 2>&1 || echo "$t" >>"$out/failed") & done
[ ! -f tests/server.test.mjs ] || (node --test --test-timeout=20000 --test-reporter=spec tests/server.test.mjs >"$out/server" 2>&1 || echo server >>"$out/failed") &
[ ! -d web/node_modules ] || (node web/build.mjs >/dev/null && node --test --test-timeout=60000 --test-reporter=spec tests/page.test.mjs $(ls tests/extra.test.mjs 2>/dev/null) >"$out/page" 2>&1 || echo page >>"$out/failed") &
wait
for f in "$out"/*; do case "$f" in */failed) ;; */server|*/page) printf '%s: ' "$(basename "$f")"; grep -E '^(# |ℹ )(pass|fail)' "$f" | tr '\n' ' '; echo ;; *) printf '%s: ' "$(basename "$f")"; grep '^Ran' "$f" || echo 'did not run' ;; esac; done
if [ -f "$out/failed" ]; then for t in $(cat "$out/failed"); do echo "---- $t"; tail -n 60 "$out/$t"; done; echo FAILED; exit 1; fi
echo OK

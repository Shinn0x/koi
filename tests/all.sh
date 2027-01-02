#!/bin/sh
# Runs every test file at the same time. Each one reports as soon as it is done, and what failed is shown at the end.
# tests/all.sh page runs only the browser tests and shows everything, or only those you name: tests/all.sh page board rules. tests/all.sh rest runs all others.
cd "$(dirname "$0")/.." || exit 1
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
# Two groups for each processor, because they mostly wait. Everybody takes a ticket and puts it back.
mkfifo "$out/tickets"; exec 9<>"$out/tickets"; n=$(($(getconf _NPROCESSORS_ONLN) * 2)); while [ $n -gt 0 ]; do echo >&9; n=$((n - 1)); done
run() { # name, then its command
    name=$1; shift; read -r _ <&9; "$@" >"$out/$name" 2>&1 || echo "$name" >>"$out/failed"; echo >&9
    printf '%s: %s\n' "$name" "$(grep -E '^Ran|^(# |ℹ )(pass|fail)' "$out/$name" | tr '\n' ' ' | grep . || echo 'did not finish')"
}
pages() { grep -l 'browser.mjs' tests/*.test.mjs | sed 's/.*\///; s/\.test\.mjs//'; } # every test that opens a browser
page() { # the names of some page tests, or nothing for all
    [ $# -gt 0 ] || set -- $(pages)
    for p in "$@"; do shift; [ ! -f "tests/$p.test.mjs" ] || set -- "$@" "tests/$p.test.mjs"; done
    node web/build.mjs >/dev/null && node --test --test-concurrency="${PAGES:-5}" --test-timeout="${CI:+4}60000" --test-reporter=spec "$@"
}
names() { sed -n "/^class $2(/,/^class /s/^    def \(test_[a-z0-9_]*\).*/tests.test_$1.$2.\1/p" "tests/test_$1.py" | awk "NR % 2 == $3"; } # every second test of a slow class
[ "$1" != page ] || { shift; page "$@"; exit; }
for t in usage limit screen asks earlier lesson talk message sent results old complete account reader files folders rules control api alerts page_mode doctor system service public repo review run comments copies clicks finishing github leaks check publish starter writer; do [ ! -f "tests/test_$t.py" ] || run "$t" python3 -m unittest "tests.test_$t" & done
run change python3 -m unittest tests.test_change.Commit tests.test_change.Merge tests.test_change.TurnOn tests.test_change.Source &
run reading_plans python3 -m unittest tests.test_project.Reading tests.test_project.Copying tests.test_board.Files tests.test_board.Notes &
run planning python3 -m unittest tests.test_project.Planning &
run creating python3 -m unittest tests.test_project.Creating &
run board python3 -m unittest $(names board Tasks 0) &
run board_2 python3 -m unittest $(names board Tasks 1) &
run undo python3 -m unittest tests.test_change.Undo &
[ ! -f tests/test_install.py ] || { run install python3 -m unittest $(names install Install 0) & run install_2 python3 -m unittest $(names install Install 1) & }
run terminal python3 -m unittest tests.test_terminal.Frames tests.test_terminal.Attached &
run visitors python3 -m unittest tests.test_terminal.Through &
run update python3 -m unittest tests.test_update.Update &
run go_back python3 -m unittest tests.test_update.GoBack &
run uninstall python3 -m unittest tests.test_update.Uninstall &
[ ! -f tests/md.test.mjs ] || run md node --test --test-reporter=spec tests/md.test.mjs &
[ ! -f tests/server.test.mjs ] || run server node --test --test-timeout="${CI:+1}20000" --test-reporter=spec tests/server.test.mjs &
run ideas node --test --test-reporter=spec tests/ideas.test.mjs &
run lines env NODE_PATH=web/node_modules node --test --test-reporter=spec tests/lines.test.mjs &
run diff node --test --test-reporter=spec tests/diff.test.mjs &
[ ! -d web/node_modules ] || [ "$1" = rest ] || run page page &
left_out() { for p in $(pages); do grep -qE "part: page .*\\b$p\\b|name.*\\b$p\\b" .github/workflows/test.yml || echo "GitHub never runs tests/$p.test.mjs"; done | grep . && return 1; echo '# pass 1'; }
run github_runs_all left_out &
for t in layout words; do run $t env NODE_PATH=web/node_modules node --test --test-reporter=spec tests/$t.test.mjs & done
wait
if [ -f "$out/failed" ]; then while read -r t; do echo "---- $t"; tail -n 60 "$out/$t"; done <"$out/failed"; echo FAILED; exit 1; fi
echo OK

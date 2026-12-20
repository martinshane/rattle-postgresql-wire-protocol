#!/usr/bin/env bash

set -euo pipefail
cd "$(dirname "$0")/.."

# Run inside the pinned amd64 project box.
test "$PWD" = /opt/site
test "$(uname -m)" = x86_64
test "$(cat /opt/rattle-revision)" = 3237c1496bb7566637d2bacf51c67d8c984d4e56
test "${RATTLE_HOME:-}" = /opt/rattle/rattle
test -x "$RATTLE_HOME/build/rattle"
test "$(bazel --version)" = "bazel 9.3.1"

echo "f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0  $RATTLE_HOME/build/rattle" | sha256sum -c -

flags=(--config=recheck --jobs=4 --remote_download_outputs=all)

if [[ -d /opt/vendor ]]; then
    flags+=(--vendor_dir=/opt/vendor)
fi

check_verdict() {
    local exe="$1"
    test -x "$exe"
    test -s "$exe.verdict"
    cmp "$exe" "$exe.verdict"
    test ! -e "$exe.verdict.axioms"
    test ! -L "$exe.verdict.axioms"
    sha256sum "$exe.verdict"
}

case "${1:-project}" in
    project)
        ;;
    downstream)
        probe="$(mktemp -d /opt/pgwire-probe.XXXXXXXX)"
        trap 'rm -rf -- "$probe"' EXIT
        cp -R tests/downstream/. "$probe/"
        cd "$probe"
        bazel --batch build "${flags[@]}" //:probe
        check_verdict bazel-bin/probe
        bazel-bin/probe
        echo "pg_wire external module checks passed"
        exit 0
        ;;
    *)
        echo "usage: bash scripts/check.sh project|downstream" >&2
        exit 64
        ;;
esac

# Independent frame, Query, Bind, DataRow, backend, frontend,
# typed and consumer fixtures.
python3 -IB tests/vectors.py

# Check both libraries, both test harnesses and the linked IO CLI.
bazel --batch build "${flags[@]}" \
    //pg_wire:pg_wire \
    //pg_wire:pg_wire_test_harness \
    //consumer:consumer \
    //consumer:consumer_test_harness \
    //cli:pg_cli

# Execute the tests on every invocation of this script.
bazel --batch test "${flags[@]}" --nocache_test_results \
    //pg_wire:pg_wire_test \
    //consumer:consumer_test

# The pinned rules publish a proved executable by copying its verdict.
for exe in \
    bazel-bin/pg_wire/pg_wire_test_harness \
    bazel-bin/consumer/consumer_test_harness \
    bazel-bin/cli/pg_cli; do
    check_verdict "$exe"
done

python3 -IB tests/interop.py offline

echo "pg_wire project checks passed"

# shellcheck shell=bash
# SPDX-License-Identifier: GPL-2.0
# Helpers the scripts share; sourced after ROOT is set.

# pin_field FILE KEY: that field of the pin file FILE at the root (UPSTREAM, CORPUS); fails when it is missing.
pin_field() {
  local value
  value=$(sed -n "s/^$2=//p" "$ROOT/$1")
  [[ -n "$value" ]] || { echo "$(basename "$0"): $1 needs $2=" >&2; return 1; }
  printf '%s\n' "$value"
}

# upstream_field sha|url: that field of the pin in UPSTREAM.
upstream_field() { pin_field UPSTREAM "$1"; }

# corpus_field sha|url: that field of the bcachefs-test-images pin in CORPUS.
corpus_field() { pin_field CORPUS "$1"; }

# corpus_short: the CORPUS pin's short sha, as the reports print it.
corpus_short() { pin_field CORPUS short; }

# use_corpus: BCW_CORPUS set to the pinned bcachefs-test-images checkout (scripts/corpus-fetch.sh) and exported,
# for the corpus scripts and their tests. Not in $(...): the export would be lost.
use_corpus() {
  BCW_CORPUS=$("$ROOT/scripts/corpus-fetch.sh") || return 1
  export BCW_CORPUS
}

# build_writer CORPUS_DIR: the writer of the lz4 and gzip rows (docs/gaps.md G6), bcachefs-test-images'
# writer/build-writer.sh at our UPSTREAM pin with our toolchain; prints the binary's path.
build_writer() {
  "$1/writer/build-writer.sh" --url "$(upstream_field url)" --sha "$(upstream_field sha)" \
    --src "${BCW_WRITER_SRC:-/var/tmp/bcw/writer-pin}" --target-dir "${BCW_WRITER_TARGET:-/var/tmp/bcw/writer-target}" \
    --toolchain "${BCW_WRITER_TOOLCHAIN:-1.100.0}"
}

# build_fixture CORPUS_DIR [ORACLE]: bc-fixture, the writer of the subvolume and snapshot rows, built by
# bcachefs-test-images' fixture/build.sh against our patched bcachefs-tools/ with our toolchain (with ORACLE,
# its tests too); prints the binary's path. $BCW_FIXTURE, a bc-fixture built before, is taken as it is.
build_fixture() {
  if [[ -n "${BCW_FIXTURE:-}" ]]; then
    [[ -x "$BCW_FIXTURE" ]] || { echo "$(basename "$0"): BCW_FIXTURE=$BCW_FIXTURE: not executable" >&2; return 1; }
    printf '%s\n' "$BCW_FIXTURE"
    return
  fi
  local test=()
  [[ -z "${2:-}" ]] || test=(--test "$2")
  RUSTUP_TOOLCHAIN=${RUSTUP_TOOLCHAIN:-1.100.0} "$1/fixture/build.sh" --tools "$ROOT/bcachefs-tools" \
    --target-dir "${BCW_FIXTURE_TARGET:-${CARGO_TARGET_DIR:-/var/tmp/bcachefs-windows-target}/bc-fixture}" "${test[@]}"
}

# The commit identity of AGENTS.md section 4, unless the caller's environment names one.
export_identity() {
  export GIT_COMMITTER_NAME=${GIT_COMMITTER_NAME:-"Thomas Barth"}
  export GIT_COMMITTER_EMAIL=${GIT_COMMITTER_EMAIL:-"windwerfer@gmail.com"}
  export GIT_AUTHOR_NAME=${GIT_AUTHOR_NAME:-"$GIT_COMMITTER_NAME"}
  export GIT_AUTHOR_EMAIL=${GIT_AUTHOR_EMAIL:-"$GIT_COMMITTER_EMAIL"}
}

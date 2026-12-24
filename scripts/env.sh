# shellcheck shell=bash
# SPDX-License-Identifier: GPL-2.0
# The dev container's build and test environment. Source it, from bash or zsh, inside the checkout or worktree
# you work in; again after changing to another one:
#   . scripts/env.sh
# A worktree /var/tmp/NAME/wt builds in /var/tmp/NAME/target. BCW_CORPUS is a clone of bcachefs-test-images at
# the CORPUS pin, made on first use, so ../bcachefs-test-images may be at any commit.
# The shell that loads it, and all it starts, runs at the lowest priority from then on (the owner works on this
# computer too), and its `cargo` waits for any other heavy job (scripts/heavy.sh; `command cargo` does not wait).
bcw_env() {
  local top main short sha
  top=$(git rev-parse --show-toplevel) && main=$(git rev-parse --path-format=absolute --git-common-dir) || return 1
  main=${main%/.git}
  [[ -f "$top/CORPUS" && -f "$top/UPSTREAM" ]] || { echo "env.sh: $top is not a winbcachefs checkout" >&2; return 1; }
  if [[ "$top" != "$main" && "$top" != /var/tmp/* ]]; then
    echo "env.sh: $top: make the worktree as /var/tmp/NAME/wt, what it builds goes beside it" >&2
    return 1
  fi

  renice -n 19 -p $$ > /dev/null && ionice -c 3 -p $$ || return 1
  export BCW_TOP=$top
  export GIT_PAGER=cat GIT_EDITOR=true
  if [[ "$top" == "$main" ]]; then
    export CARGO_TARGET_DIR=/var/tmp/bcachefs-windows-target
  else
    export CARGO_TARGET_DIR=${top%/*}/target
  fi
  export WINEPREFIX=/var/tmp/bcw/wineprefix WINEDEBUG=-all CARGO_TARGET_X86_64_PC_WINDOWS_GNU_RUNNER=wine
  # the Linux oracle, the corpus writer, and our reader for Linux and Windows once built
  export ORACLE=/var/tmp/bcw/oracle-target/release/bcachefs WRITER=/var/tmp/bcw/writer-target/release/bcachefs
  export NATIVE=$CARGO_TARGET_DIR/debug/bcw EXE=$CARGO_TARGET_DIR/x86_64-pc-windows-gnu/release/bcw.exe
  export BCW_DEVCONTAINER=${main%/*}/.devcontainer
  # actionlint and shellcheck
  case ":$PATH:" in
    *:/var/tmp/bcw/tools:*) ;;
    *) export PATH="$PATH:/var/tmp/bcw/tools:/var/tmp/bcw/tools/shellcheck-v0.10.0" ;;
  esac

  sha=$(sed -n 's/^sha=//p' "$top/CORPUS") short=$(sed -n 's/^short=//p' "$top/CORPUS")
  export BCW_CORPUS=/var/tmp/bcw/corpus-$short
  if [[ ! -e "$BCW_CORPUS" ]]; then
    # from the checkout beside this one: it has the pin before GitHub does
    if ! { git clone --quiet --no-checkout "${main%/*}/bcachefs-test-images" "$BCW_CORPUS" &&
      git -C "$BCW_CORPUS" checkout --quiet --detach "$sha"; }; then
      echo "env.sh: no bcachefs-test-images at $sha" >&2
      rm -rf "$BCW_CORPUS"
      return 1
    fi
  fi
}
cargo() { "$BCW_TOP/scripts/heavy.sh" cargo "$@"; }
bcw_env

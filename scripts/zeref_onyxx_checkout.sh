#!/usr/bin/env bash
# Exit 2 only for a confirmed absent remote branch. Other failures never authorize initialization.
set -Eeuo pipefail
remote=$1
branch=$2
dest=$3
if [[ -e "$dest" || -L "$dest" ]]; then
  echo "Onyxx checkout destination already exists" >&2
  exit 1
fi
for attempt in 1 2 3; do
  if timeout --kill-after=5s 25s git ls-remote --exit-code --heads "$remote" "refs/heads/$branch" >/dev/null 2>&1; then
    break
  else
    rc=$?
    if [[ "$rc" == 2 ]]; then
      echo "Onyxx branch confirmed absent"
      exit 2
    fi
    echo "Onyxx branch lookup attempt $attempt failed (status $rc)" >&2
    if [[ "$attempt" == 3 ]]; then exit 1; fi
    sleep 2
  fi
done
# Isolate partial clones so a timed-out attempt never becomes the append base.
stage=$(mktemp -d "${dest}.checkout.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
for attempt in 1 2 3; do
  if timeout --kill-after=5s 45s git clone --quiet --depth 1 --branch "$branch" "$remote" "$stage/repo" >/dev/null 2>&1; then
    # A clone is accepted only when Git has checked out the requested branch.
    if [[ "$(git -C "$stage/repo" symbolic-ref --short HEAD)" != "$branch" ]]; then
      echo "Onyxx clone returned an unexpected branch" >&2
      exit 1
    fi
    mv -- "$stage/repo" "$dest"
    echo "Onyxx checkout ready (attempt $attempt)"
    exit 0
  else
    rc=$?
    echo "Onyxx clone attempt $attempt failed (status $rc)" >&2
    rm -rf -- "$stage/repo"
    if [[ "$attempt" == 3 ]]; then exit 1; fi
    sleep 2
  fi
done
exit 1

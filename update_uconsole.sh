#!/usr/bin/env bash
# WADAMESH uConsole Edition updater

set -euo pipefail

APP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BRANCH="uconsole-edition"
UPSTREAM_URL="https://github.com/ALLFATHER-BV/wadamesh.git"
MODE="${1:---check}"

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

step() {
    printf '\n=== %s ===\n' "$*"
}

cd "$APP_DIR"

case "$MODE" in
    --check|--apply) ;;
    *) fail "Usage: $0 [--check|--apply]" ;;
esac

[[ "$EUID" -ne 0 ]] \
    || fail "Do not run as root."

step "Checking repository"

[[ "$(git branch --show-current)" == "$BRANCH" ]] \
    || fail "Switch to branch $BRANCH first."

[[ -z "$(git status --porcelain)" ]] \
    || fail "Working tree is not clean. Commit changes first."

[[ "$(git remote get-url origin)" == "$UPSTREAM_URL" ]] \
    || fail "Unexpected upstream repository URL."

step "Fetching upstream changes"

git fetch --no-tags origin main

TARGET="$(git rev-parse FETCH_HEAD)"
CURRENT="$(git rev-parse HEAD)"

echo "Local commit:    $CURRENT"
echo "Upstream commit: $TARGET"

if git merge-base --is-ancestor "$TARGET" HEAD; then
    echo "Already up to date with upstream."
    exit 0
fi

step "Available upstream changes"

git --no-pager log --oneline "HEAD..$TARGET"

echo
git --no-pager diff --stat "HEAD...$TARGET"

if [[ "$MODE" == "--check" ]]; then
    echo
    echo "Check complete. No source files changed."
    echo "Run ./update_uconsole.sh --apply to merge."
    exit 0
fi

step "Checking running applications"

if pgrep -x wadamesh-host >/dev/null; then
    fail "Close WADAMESH before updating."
fi

if pgrep -f '[u]console_backend.py' >/dev/null; then
    fail "Stop the WADAMESH backend first."
fi

step "Confirming update"

read -r -p "Merge upstream changes? [y/N] " answer

[[ "$answer" == "y" || "$answer" == "Y" ]] \
    || fail "Update cancelled."

step "Creating recovery branch"

BACKUP_BRANCH="backup/uconsole-$(date +%Y%m%d-%H%M%S)"

git branch "$BACKUP_BRANCH" "$CURRENT"

echo "Recovery branch: $BACKUP_BRANCH"

step "Merging upstream"

if ! git merge --no-ff --no-edit "$TARGET"; then
    echo
    echo "Merge failed. Build has not been started."
    echo "Inspect the repository using git status."
    echo "To cancel an unfinished merge: git merge --abort"
    echo "Recovery branch: $BACKUP_BRANCH"
    exit 1
fi

step "Rebuilding WADAMESH"

if ! bash "$APP_DIR/install_uconsole.sh"; then
    echo
    echo "Installation failed."
    echo "Recovery branch: $BACKUP_BRANCH"
    echo "Do not start WADAMESH until the issue is resolved."
    exit 1
fi

step "Update complete"

git --no-pager log -1 --oneline

echo "Previous version: $BACKUP_BRANCH"
echo "Please test radio, GPS and audio."

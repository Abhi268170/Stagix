#!/usr/bin/env bash
# Opens the repo-preparation pull request and creates the ten phase 0 task
# issues. Needs a gh login that may write pull requests and issues on the repo.
# In each issue file the first line is the title and the rest is the body.
# Safe to run again: it skips the pull request and any issue that already exists.
set -euo pipefail
repo="Abhi268170/Qualys-WAS-Report-Converter"
here="$(cd "$(dirname "$0")" && pwd)"

if [ -n "$(gh pr list -R "$repo" --head agent-prep --state all --json number --jq '.[].number')" ]; then
  echo "pull request for agent-prep already exists, skipping"
else
  gh pr create -R "$repo" --base main --head agent-prep \
    --title "Add synthetic sample report, smoke tests and CLAUDE.md" \
    --body-file "$here/prep-pr.md"
fi

existing="$(gh issue list -R "$repo" --state all --limit 200 --json title --jq '.[].title')"
for f in "$here"/issues/*.md; do
  title="$(head -n 1 "$f")"
  if grep -Fxq -- "$title" <<<"$existing"; then
    echo "issue already exists, skipping: $title"
  else
    gh issue create -R "$repo" --title "$title" --body "$(tail -n +2 "$f")"
  fi
done

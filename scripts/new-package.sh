#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
	echo "usage: new-package.sh <name> <app|lib>" >&2
	exit 1
fi

name="$1"
kind="$2"

if ! [[ "$name" =~ ^[a-z][a-z0-9-]*$ ]]; then
	echo "name should use lowercase letters, digits, or dashes; start with a letter" >&2
	exit 1
fi

case "$kind" in
app) parent="apps" ;;
lib | package) parent="libs" ;;
*)
	echo "usage: new-package.sh <name> <app|lib>" >&2
	exit 1
	;;
esac

dir="$parent/$name"
if [[ -e "$dir" ]]; then
	echo "$dir already exists" >&2
	exit 1
fi

# uv registers the new member in the root workspace itself.
env -u VIRTUAL_ENV uv init --package --vcs none "$dir"

cat >"$dir/Taskfile.yml" <<EOF
version: "3"

includes:
  python: ../../taskfiles/python.yml

tasks:
  check:
    desc: Run all checks
    cmds:
      - task: python:check
EOF

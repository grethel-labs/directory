#!/bin/sh
# Starts the Directory panel image as OpsTend does (read-only, no capabilities, its own
# user) and runs its commands. Usage: image-smoke.sh IMAGE
set -eu
image=$1
name=directory-panel-smoke

fail() { echo "FAIL: $*" >&2; docker logs "$name" 2>&1 | tail -20 >&2 || true; exit 1; }

said=$(docker run --rm "$image" directory-panel --version)
echo "$said"
case $said in "directory-panel "*) ;; *) fail "unexpected version line: $said" ;; esac

docker run -d --name "$name" --read-only --tmpfs /tmp:rw,size=64m --cap-drop=ALL \
  --security-opt=no-new-privileges "$image" >/dev/null
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
sleep 2
[ "$(docker inspect -f '{{.State.Running}}' "$name")" = true ] || fail "the service did not stay up"
[ "$(docker inspect -f '{{.Config.User}}' "$name")" = "10001:10001" ] || fail "not its own user"

docker stop -t 10 "$name" >/dev/null
[ "$(docker inspect -f '{{.State.ExitCode}}' "$name")" = 0 ] || fail "did not stop cleanly on SIGTERM"
echo "image smoke passed"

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

# An action without the Directory: an error envelope on stdout, exit 1, nothing on stderr.
set +e
out=$(docker exec -i "$name" directory-panel people </dev/null 2>/tmp/smoke-err)
code=$?
set -e
echo "$out"
[ "$code" = 1 ] || fail "people without the Directory exited with $code"
[ ! -s /tmp/smoke-err ] || fail "the action wrote to stderr: $(cat /tmp/smoke-err)"
echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["format"]==1 and "not connected" in d["error"], d'

# A preview needs no connection to the Directory, only the panel's account.
out=$(echo '{"uid": "alice"}' | docker exec -i \
  -e OPSTEND_PREVIEW=1 \
  -e OPSTEND_DIRECTORY_URL=https://ipa.example.org/ipa \
  -e OPSTEND_DIRECTORY_BIND_DN=uid=opstend-panel,cn=users,cn=accounts,dc=ipa,dc=example,dc=org \
  -e OPSTEND_DIRECTORY_TOKEN=not-used \
  "$name" directory-panel person-lock)
echo "$out"
echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d=={"format":1,"effect":"Lock alice: the person can no longer sign in."}, d'

docker stop -t 10 "$name" >/dev/null
[ "$(docker inspect -f '{{.State.ExitCode}}' "$name")" = 0 ] || fail "did not stop cleanly on SIGTERM"
echo "image smoke passed"

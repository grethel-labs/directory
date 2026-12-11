#!/bin/sh
# Run on a disposable recovery fixture with an exact snapshot ID and a fresh isolated guest.
set -eu
if [ "$#" -ne 2 ]; then
    printf '%s\n' 'Usage: verify-restore.sh RESTORE_CONFIG ISOLATED_FQDN' >&2
    exit 2
fi
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
"$root/bin/service" restore --config "$1" --confirm-restore "$2" --format json
"$root/bin/service" health --config "$1" --format json

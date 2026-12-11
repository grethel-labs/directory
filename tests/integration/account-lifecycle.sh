#!/bin/sh
set -eu
umask 077
stage=$1
server=$2
realm=$3
test "$(hostname -f)" = "$server"
uid=rc2-auth-$(openssl rand -hex 6)
group=$uid-policy
base=$(printf '%s' "$realm" | tr '[:upper:]' '[:lower:]' | sed 's/^/dc=/; s/\./,dc=/g')
dn=uid=$uid,cn=users,cn=accounts,$base
sync_dn=uid=authentik-sync,cn=sysaccounts,cn=etc,$base
user_created=false
group_created=false
policy_created=false
cleanup() {
    result=$?
    trap - EXIT
    if "$policy_created"; then ipa pwpolicy-del "$group" >/dev/null || result=1; fi
    if "$group_created"; then ipa group-del "$group" >/dev/null || result=1; fi
    if "$user_created"; then ipa user-del "$uid" >/dev/null || result=1; fi
    exit "$result"
}
trap cleanup EXIT

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}
bind_user() {
    ldapwhoami -x -H "ldaps://$server:636" -D "$dn" -y "$stage/$1"
}
require_bind() {
    result=$(bind_user "$1" 2>/dev/null) || fail "Verified LDAPS user bind failed at $2."
    test "$result" = "dn: $dn" || fail "Unexpected LDAPS identity at $2."
}
reject_bind() {
    if bind_user "$1" >/dev/null 2>&1; then
        fail "LDAPS user bind was unexpectedly accepted at $2."
    else
        test "$?" -eq "${3:-49}" || fail "Unexpected LDAP result at $2."
    fi
}
ticket() {
    KRB5CCNAME="FILE:$stage/user" kinit "$uid@$realm"
}
sync_user() {
    ldapsearch -LLL -x -H "ldaps://$server:636" -D "$sync_dn" -y "$stage/sync" \
        -b "cn=users,cn=accounts,$base" "(uid=$uid)" uid
}
password() {
    printf 'Aa9!%s' "$(openssl rand -hex 20)"
}

password > "$stage/initial"
password > "$stage/rotated"
password > "$stage/wrong"
ipa user-add "$uid" --first=Disposable --last=Lifecycle >/dev/null
user_created=true
initial=$(cat "$stage/initial")
printf '%s\n%s\n' "$initial" "$initial" | ipa passwd "$uid" >/dev/null 2>&1
reject_bind initial initial-password-expiry
printf '%s\n%s\n%s\n' "$initial" "$(cat "$stage/rotated")" "$(cat "$stage/rotated")" |
    ticket >/dev/null 2>&1 || fail 'The initial password could not be rotated through Kerberos.'
unset initial
require_bind rotated after-rotation
reject_bind initial old-password
require_bind rotated reset-failure-counter

ipa group-add "$group" --nonposix >/dev/null
group_created=true
ipa group-add-member "$group" --users="$uid" >/dev/null
# Reserve a fixture priority and fail safely if another policy already uses it.
ipa pwpolicy-add "$group" --priority=2147483647 --gracelimit=0 --maxfail=3 --failinterval=120 --lockouttime=600 >/dev/null
policy_created=true

openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=Directory-drill-untrusted \
    -addext basicConstraints=critical,CA:TRUE -keyout "$stage/untrusted.key" -out "$stage/untrusted.crt" >/dev/null 2>&1
if LDAPTLS_CACERT="$stage/untrusted.crt" bind_user rotated >/dev/null 2>&1; then
    fail 'LDAPS accepted the untrusted CA.'
else
    test "$?" -eq 255 || fail 'LDAPS did not fail during TLS connection with the untrusted CA.'
fi

for attempt in 1 2 3; do
    reject_bind wrong "failed-attempt-$attempt"
done
ipa user-status "$uid" --raw | grep -Eiq '^[[:space:]]*krbloginfailedcount: 3$' ||
    fail 'The account did not reach its fixture failure threshold.'
reject_bind rotated failure-counter-lockout 53
if printf '%s\n' "$(cat "$stage/rotated")" | ticket >/dev/null 2>&1; then
    fail 'Kerberos accepted the locked account.'
fi
ipa user-unlock "$uid" >/dev/null
require_bind rotated after-unlock
printf '%s\n' "$(cat "$stage/rotated")" | ticket >/dev/null 2>&1 ||
    fail 'Kerberos refused the unlocked account.'
ipa group-add-member directory-web --users="$uid" >/dev/null
visible=$(sync_user 2>/dev/null) || fail 'The sync bind could not search for the enabled account.'
printf '%s\n' "$visible" | grep -Fxq "uid: $uid" || fail 'The enabled web account was hidden from synchronization.'
ipa user-disable "$uid" >/dev/null
reject_bind rotated administrative-disablement 53
visible=$(sync_user 2>/dev/null) || fail 'The sync bind could not search for the disabled account.'
test -z "$visible" || fail 'The disabled web account was returned to synchronization.'
ipa user-enable "$uid" >/dev/null
require_bind rotated after-enable
printf '%s\n' 'Verified LDAPS expiry, rotation, old-password refusal, lockout, unlock, disablement, sync filtering, re-enable and untrusted-CA refusal.'

#!/bin/sh
# Run in a freshly bootstrapped disposable FreeIPA container with an admin TGT.
set -eu
test "$#" -eq 1
server=$1
case "$server" in ipa01.*.test) ;; *) exit 2 ;; esac
domain=${server#*.}
name=directory-smoke
group=directory-smoke-access
host="$name.$domain"
principal="HTTP/$host"
stage=$(mktemp -d)
serial=
host_added=false
user_added=false
group_added=false

cleanup() {
    set +e
    if test -n "$serial"; then ipa cert-revoke "$serial" --revocation-reason=5 >/dev/null 2>&1; fi
    if "$host_added"; then ipa host-del "$host" --updatedns >/dev/null 2>&1; fi
    if "$user_added"; then ipa user-del "$name" >/dev/null 2>&1; fi
    if "$group_added"; then ipa group-del "$group" >/dev/null 2>&1; fi
    rm -rf "$stage"
}
trap cleanup EXIT
umask 077
ipa user-add "$name" --first=Directory --last=Smoke >/dev/null
user_added=true
ipa group-add "$group" --nonposix >/dev/null
group_added=true
ipa group-add-member "$group" --users="$name" >/dev/null
ipa group-show "$group" --raw | grep -q "uid=$name,"
ipa user-disable "$name" >/dev/null
ipa user-show "$name" --raw | grep -qi 'nsaccountlock: true'
ipa user-enable "$name" >/dev/null
ipa user-show "$name" --raw | grep -qi 'nsaccountlock: false'
ipa host-add "$host" --force >/dev/null
host_added=true
ipa host-show "$host" --raw | grep -q "$host"
ipa dnsrecord-add "$domain" "$name" --txt-rec=directory-smoke >/dev/null
test "$(dig @127.0.0.1 +short TXT "$host")" = '"directory-smoke"'
ipa dnsrecord-del "$domain" "$name" --txt-rec=directory-smoke >/dev/null
test -z "$(dig @127.0.0.1 +short TXT "$host")"

ipa service-add "$principal" --force >/dev/null
openssl req -new -newkey rsa:2048 -nodes -subj "/CN=$host" \
    -addext "subjectAltName=DNS:$host" -keyout "$stage/service.key" -out "$stage/service.csr" \
    >/dev/null 2>&1
ipa cert-request "$stage/service.csr" --principal="$principal" \
    --certificate-out="$stage/service.crt" >/dev/null
openssl verify -CAfile /etc/ipa/ca.crt -verify_hostname "$host" "$stage/service.crt"
serial_hex=$(openssl x509 -in "$stage/service.crt" -noout -serial | cut -d= -f2)
serial=$(python3 -c 'import sys; print(int(sys.argv[1], 16))' "$serial_hex")
ipa cert-revoke "$serial" --revocation-reason=5 >/dev/null
ipa cert-show "$serial" --raw | grep -q 'revocation_reason: 5'
serial=
printf '%s\n' 'FreeIPA user, group, host, DNS and certificate lifecycle passed.'

#!/bin/sh
# Proves a restore onto a replacement host. Disposable realms only (ipa01.*.test).
# Run as root on the Directory host, from the checkout:
#   container-replacement.sh prepare STATE_DIR ADMIN_PASSWORD_FILE FQDN   before the backup
#   container-replacement.sh verify  STATE_DIR ADMIN_PASSWORD_FILE FQDN   after the restore
# STATE_DIR carries the CA and a client host keytab from the source to the replacement.
# It is secret: keep it mode 0700 and remove it afterwards.
set -eu
test "$#" -eq 4
phase=$1 state=$2 admin=$3 server=$4
case "$server" in ipa01.*.test) ;; *) exit 2 ;; esac
domain=${server#*.}
client="directory-replica-client.$domain"
here=$(dirname "$0")
in_ipa() { podman exec -i directory-ipa "$@"; }
pass() { printf 'ok: %s\n' "$*"; }
fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

in_ipa kinit admin <"$admin" >/dev/null
address=$(in_ipa dig +short @127.0.0.1 "$server" | head -1)
test -n "$address"
case "$phase" in
prepare)
    umask 077
    mkdir -p "$state"
    in_ipa cat /etc/ipa/ca.crt >"$state/ca.crt"
    in_ipa ipa user-add directory-replica --first=Directory --last=Replica >/dev/null
    in_ipa ipa group-add directory-replica-group >/dev/null
    in_ipa ipa group-add-member directory-replica-group --users=directory-replica >/dev/null
    in_ipa ipa host-add "$client" --force >/dev/null
    in_ipa ipa-getkeytab -s "$server" -p "host/$client" -k /tmp/client.keytab >/dev/null
    in_ipa cat /tmp/client.keytab >"$state/client.keytab"
    in_ipa rm /tmp/client.keytab
    in_ipa ipa dnsrecord-add "$domain" directory-replica --txt-rec=directory-replica >/dev/null
    pass "marker user, group, host, keytab and DNS record created"
    ;;
verify)
    in_ipa cat /etc/ipa/ca.crt | cmp - "$state/ca.crt" || fail "CA differs"
    pass "same CA, byte for byte"
    test "$(in_ipa dig +short @127.0.0.1 -x "$address")" = "$server." || fail "reverse DNS"
    test "$(in_ipa dig +short @127.0.0.1 TXT "directory-replica.$domain")" = '"directory-replica"' \
        || fail "DNS record"
    pass "forward and reverse DNS"
    test "$(curl -sS -o /dev/null -w '%{http_code}' --cacert "$state/ca.crt" \
        --resolve "$server:443:$address" "https://$server/ipa/ui/")" = 200 || fail "HTTPS"
    pass "HTTPS verified against the CA"
    in_ipa sh -c 'umask 077; cat >/tmp/client.keytab' <"$state/client.keytab"
    in_ipa env KRB5CCNAME=FILE:/tmp/client.ccache kinit -k -t /tmp/client.keytab "host/$client" \
        || fail "Kerberos with the enrolled host's keytab"
    in_ipa rm /tmp/client.keytab /tmp/client.ccache
    pass "Kerberos with the keytab issued before the backup"
    in_ipa ipa group-show directory-replica-group --raw | grep -q 'uid=directory-replica,' \
        || fail "user or group membership"
    pass "user and group membership"
    in_ipa ldapwhoami -Q -Y GSSAPI -H "ldaps://$server" | grep -q 'uid=admin,' || fail "LDAPS"
    pass "verified LDAPS"
    in_ipa sh -s "$server" <"$here/container-smoke.sh"
    ;;
*) exit 2 ;;
esac

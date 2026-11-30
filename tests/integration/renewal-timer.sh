#!/bin/sh
set -eu
umask 077
stage=$1
server=$2
test "$(hostname -f)" = "$server"
suffix=$(openssl rand -hex 6)
name=rc2-renew-$suffix
profile=Rc2Renew$suffix
service=$name/$server
key=/etc/pki/tls/private/$name.key
leaf=/etc/pki/tls/certs/$name.crt
profile_created=false
acl_created=false
service_created=false
tracking=false
original=
replacement=

cleanup() {
    result=$1
    trap - EXIT
    if "$tracking"; then
        getcert stop-tracking -i "$name" >/dev/null || result=1
        if serial=$(serial_of "$leaf" 2>/dev/null) && test "$serial" != "$original"; then
            replacement=$serial
        fi
    fi
    for serial in "$original" "$replacement"; do
        if test -n "$serial"; then ipa cert-revoke "$serial" --revocation-reason=5 >/dev/null || result=1; fi
    done
    if "$acl_created"; then ipa caacl-del "$name" >/dev/null || result=1; fi
    if "$service_created"; then ipa service-del "$service" >/dev/null || result=1; fi
    if "$profile_created"; then ipa certprofile-del "$profile" >/dev/null || result=1; fi
    rm -f "$key" "$leaf"
    exit "$result"
}

serial_of() {
    hex=$(openssl x509 -in "$1" -noout -serial)
    python3 -c 'import sys; print(int(sys.argv[1], 16))' "${hex#serial=}"
}

test ! -e "$key" && test ! -e "$leaf"
trap 'cleanup "$?"' EXIT
ipa certprofile-show caIPAserviceCert --out "$stage/base.cfg" >/dev/null
awk -v profile="$profile" '
    /^profileId=/ { print "profileId=" profile; next }
    /^policyset\.serverCertSet\.2\.default\.params\.range=/ {
        print "policyset.serverCertSet.2.default.params.range=1"; changed++
        next
    }
    /^policyset\.serverCertSet\.2\.default\.params\.startTime=/ {
        print "policyset.serverCertSet.2.default.params.startTime=-3600"; start++
        next
    }
    { print }
    END {
        if (changed != 1 || start > 1) exit 1
        if (start == 0) print "policyset.serverCertSet.2.default.params.startTime=-3600"
    }
' "$stage/base.cfg" > "$stage/short.cfg"
ipa certprofile-import "$profile" --file "$stage/short.cfg" --desc='Disposable one-day renewal test' --store=True >/dev/null
profile_created=true
ipa service-add "$service" >/dev/null
service_created=true
ipa caacl-add "$name" >/dev/null
acl_created=true
ipa caacl-add-ca "$name" --ca=ipa >/dev/null
ipa caacl-add-profile "$name" --certprofiles="$profile" >/dev/null
ipa caacl-add-service "$name" --services="$service" >/dev/null
openssl req -new -newkey rsa:2048 -nodes -keyout "$key" -out "$stage/service.csr" \
    -subj "/CN=$server" -addext "subjectAltName=DNS:$server" >/dev/null 2>&1
ipa cert-request "$stage/service.csr" --principal="$service" --profile-id="$profile" --certificate-out="$leaf" >/dev/null
original=$(serial_of "$leaf")
not_before=$(openssl x509 -in "$leaf" -noout -startdate)
test "$(( $(date +%s) - $(date -d "${not_before#notBefore=}" +%s) ))" -ge 1800 || {
    printf '%s\n' 'The seed certificate did not meet the certmonger minimum monitoring age.' >&2
    exit 1
}
openssl verify -CAfile /etc/ipa/ca.crt -verify_hostname "$server" "$leaf" >/dev/null
if openssl x509 -checkend 172800 -noout -in "$leaf" >/dev/null; then
    printf '%s\n' 'The seed certificate is outside the expected renewal window.' >&2
    exit 1
fi

getcert start-tracking -c IPA -I "$name" -k "$key" -f "$leaf" -K "$service" -D "$server" -T caIPAserviceCert -r >/dev/null
tracking=true
remaining=60
while test "$remaining" -gt 0; do
    if serial=$(serial_of "$leaf" 2>/dev/null) && test "$original" != "$serial"; then
        replacement=$serial
        if getcert list -i "$name" | grep -Fq 'status: MONITORING'; then
            openssl verify -CAfile /etc/ipa/ca.crt -verify_hostname "$server" "$leaf" >/dev/null
            openssl x509 -checkend 2592000 -noout -in "$leaf" >/dev/null
            test "$(stat -c %a "$key")" = 600
            printf '%s\n' 'Certmonger automatically renewed the tracked Dogtag certificate with a distinct serial and verified trust.'
            cleanup 0
        fi
    fi
    remaining=$((remaining - 1))
    sleep 5
done
getcert list -i "$name" | grep -E 'status:|ca-error:' >&2 || true
printf '%s\n' 'No replacement certificate was observed before the deadline.' >&2
cleanup 1

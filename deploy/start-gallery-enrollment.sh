#!/usr/bin/env bash
# Root-only. Pending enrollment by default; rotation requires --reset-wes.
set -euo pipefail
umask 077
mode=${1:-enroll}
if (( $# > 1 )) || [[ $mode != enroll && $mode != --reset-wes ]]; then
  printf 'Usage: %s [--reset-wes]\n' "$0" >&2
  exit 2
fi
[[ $EUID == 0 ]]
auth=/var/lib/partner-bot-gallery-auth/access.htpasswd
unit=partner-bot-gallery-setup.service
marker=/run/partner-bot-gallery-setup/available
exec 9>/run/partner-bot-gallery-operator.lock
flock -n 9
if [[ -e "$marker" ]] || systemctl is-active --quiet "$unit"; then
  printf 'A gallery link is already active; stop the setup unit explicitly to revoke it.\n' >&2
  exit 1
fi
expected=$(/usr/bin/python3 -c '
import hashlib, pathlib, re, sys
current = pathlib.Path(sys.argv[2]).read_bytes()
allowed = (current == b"# setup pending\n" if sys.argv[1] == "enroll"
           else re.fullmatch(rb"wes:\$2[aby]\$10\$[./A-Za-z0-9]{53}\n", current))
if not allowed:
    sys.exit("Gallery credential does not match the requested setup mode")
print(hashlib.sha256(current).hexdigest())
' "$mode" "$auth")
digest=$(mktemp /run/partner-bot-gallery-digest.XXXXXX)
trap 'rm -f -- "$digest"' EXIT
token=$(openssl rand -hex 24)
expires=$(( $(date +%s) + 3600 ))
{
  printf '%s' "$token" | sha256sum | cut -d ' ' -f 1
  printf '%s\n%s\n' "$expected" "$expires"
} > "$digest"
systemd-run --quiet --collect --unit="$unit" --property=User=www-data --property=Group=www-data \
  --property=RuntimeDirectory=partner-bot-gallery-setup --property=RuntimeMaxSec=1h \
  --property=NoNewPrivileges=yes --property=ProtectSystem=strict --property=ProtectHome=yes \
  --property=PrivateTmp=yes --property=RestrictAddressFamilies=AF_INET \
  --property=ReadWritePaths=/var/lib/partner-bot-gallery-auth \
  --property="LoadCredential=setup-digest:$digest" \
  /usr/bin/python3 /opt/partner-bot-gallery/password_setup.py
for attempt in {1..30}; do
  if [[ -f "$marker" ]]; then
    printf 'https://aipartner.co.za/bot/gallery-setup#%s\n' "$token"
    TZ=Africa/Johannesburg date -d "@$expires" '+Expires at %H:%M:%S SAST on %F'
    exit 0
  fi
  sleep .2
done
systemctl stop "$unit"
printf 'Gallery enrollment did not start\n' >&2
exit 1

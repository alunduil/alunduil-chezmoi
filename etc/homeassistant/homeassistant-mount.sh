#!/usr/bin/env bash
# afuse's mount command. `homeassistant-mount <name> <mountpoint>` mounts
# homeassistant:/<name>/ read-only at <mountpoint>. `homeassistant-mount --list`
# prints the directory names afuse shows in /mnt/homeassistant. Only these names
# mount, because homeassistant:/ also holds the Supervisor API token and the SSH
# app's host keys.

set -euo pipefail

names=(config backup addon_configs)

if [[ "${1:-}" == --list ]]; then
  printf '%s\n' "${names[@]}"
  exit
fi

name=$1 mountpoint=$2
if [[ " ${names[*]} " != *" $name "* ]]; then
  printf 'homeassistant-mount: %s is not a Home Assistant mount\n' "$name" >&2
  exit 1
fi

# homeassistant:/config is a symlink to homeassistant:/homeassistant; the
# trailing slash makes sshfs mount the symlink's target. Both the ro option here
# and sftp-server -R in the key's forced command on Home Assistant refuse writes.
# ConnectTimeout limits how long a first read blocks while Home Assistant is
# unreachable. uid and gid show the files as owned by the operator's account
# instead of the remote user's ids. The key comes from
# homeassistant-mounts.service's LoadCredential=. afuse passes
# $CREDENTIALS_DIRECTORY on to this command through the environment.
exec sshfs "hassio@homeassistant.tail3af06.ts.net:/$name/" "$mountpoint" \
  -o ro,uid=1000,gid=1000,reconnect,ServerAliveInterval=15,ServerAliveCountMax=3,ConnectTimeout=5,HostKeyAlias=homeassistant \
  -o "IdentityFile=$CREDENTIALS_DIRECTORY/homeassistant-key"

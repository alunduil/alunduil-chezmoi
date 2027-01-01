#!/usr/bin/env bats
bats_require_minimum_version 1.5.0
bats_load_library bats-support
bats_load_library bats-assert

setup() {
  SCRIPT="$BATS_TEST_DIRNAME/homeassistant-mount.sh"
  STUBS="$(mktemp -d)"
  printf '#!/usr/bin/env bash\nprintf "%%s\\n" "$@"\n' >"$STUBS/sshfs"
  chmod +x "$STUBS/sshfs"
  PATH="$STUBS:$PATH"
  export CREDENTIALS_DIRECTORY=/run/credentials/homeassistant-mounts.service
}

teardown() {
  rm -rf "$STUBS"
}

@test "lists the three mounts" {
  run "$SCRIPT" --list
  assert_success
  assert_output $'config\nbackup\naddon_configs'
}

@test "mounts an allowed directory read-only" {
  run "$SCRIPT" config /tmp/afuse-test/config
  assert_success
  assert_line --index 0 'hassio@homeassistant.tail3af06.ts.net:/config/'
  assert_line --index 1 /tmp/afuse-test/config
  assert_line --partial 'ro,'
  assert_line 'IdentityFile=/run/credentials/homeassistant-mounts.service/homeassistant-key'
}

@test "refuses any other directory" {
  run "$SCRIPT" ssl /tmp/afuse-test/ssl
  assert_failure
  assert_output --partial 'ssl is not a Home Assistant mount'
}

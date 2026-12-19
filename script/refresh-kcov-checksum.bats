#!/usr/bin/env bats
bats_require_minimum_version 1.5.0

# The curl stub writes the requested URL as the tarball's content, so the
# checksum matches only if the hook requests the pinned version.

setup() {
  bats_load_library bats-support
  bats_load_library bats-assert

  WORK="$(mktemp -d)"
  INSTALLER="$WORK/kcov"
  cp "$BATS_TEST_DIRNAME/install/kcov" "$INSTALLER"
  set_pin KCOV_VERSION v99
  V99_SHA256="$(printf '%s' https://github.com/SimonKagstrom/kcov/archive/refs/tags/v99.tar.gz |
    sha256sum | cut -d' ' -f1)"

  mkdir "$WORK/stub"
  stub_curl 0
  PATH="$WORK/stub:$PATH"
}

teardown() {
  rm -rf "$WORK"
}

stub_curl() {
  local status="$1"
  cat >"$WORK/stub/curl" <<EOF
#!/usr/bin/env bash
while [ \$# -gt 1 ]; do
  if [ "\$1" = -o ]; then out="\$2"; fi
  shift
done
printf '%s' "\$1" >"\$out"
exit $status
EOF
  chmod +x "$WORK/stub/curl"
}

set_pin() {
  local name="$1" value="$2"
  sed -i "s/^$name=\"[^\"]*\"/$name=\"$value\"/" "$INSTALLER"
}

save_expected() {
  cp "$INSTALLER" "$WORK/expected"
}

assert_installer_as_expected() {
  run diff "$WORK/expected" "$INSTALLER"
  assert_success
}

refresh() {
  run "$BATS_TEST_DIRNAME/refresh-kcov-checksum" "$INSTALLER"
}

@test "a stale checksum is replaced, and nothing else changes" {
  set_pin KCOV_SHA256 "$V99_SHA256"
  save_expected
  set_pin KCOV_SHA256 stale

  refresh
  assert_failure 1
  assert_output --partial 'updated KCOV_SHA256'
  assert_installer_as_expected
}

@test "a matching checksum passes and changes nothing" {
  set_pin KCOV_SHA256 "$V99_SHA256"
  save_expected

  refresh
  assert_success
  assert_installer_as_expected
}

@test "a failed download fails and changes nothing" {
  save_expected
  stub_curl 22

  refresh
  assert_failure 1
  assert_output --partial "can't download"
  assert_installer_as_expected
}

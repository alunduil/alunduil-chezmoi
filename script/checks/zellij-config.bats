#!/usr/bin/env bats
bats_require_minimum_version 1.5.0

# Each test points the zjstatus URL at a local server, so the check's failure
# paths run without the network. The Validate zellij config CI job runs the
# check against the real URL.

setup() {
  bats_load_library bats-support
  bats_load_library bats-assert

  WORK="$(mktemp -d)"
  mkdir -p "$WORK/dot_config" "$WORK/srv"
  cp -r "$BATS_TEST_DIRNAME/../../dot_config/zellij" "$WORK/dot_config/"

  python3 -c '
import functools, http.server, sys
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=sys.argv[1])
server = http.server.HTTPServer(("127.0.0.1", 0), handler)
with open(sys.argv[2], "w") as f:
    f.write(str(server.server_port))
server.serve_forever()
' "$WORK/srv" "$WORK/port" 2>/dev/null &
  SERVER_PID=$!
  for _ in $(seq 50); do
    [ -s "$WORK/port" ] && break
    sleep 0.1
  done

  sed -i "s#location=\"https://github.com/dj95/zjstatus/[^\"]*\"#location=\"http://127.0.0.1:$(cat "$WORK/port")/zjstatus.wasm\"#" \
    "$WORK/dot_config/zellij/config.kdl"
}

teardown() {
  kill "$SERVER_PID" 2>/dev/null || true
  cd "$BATS_TEST_DIRNAME"
  rm -rf "$WORK"
}

run_check() {
  cd "$WORK"
  run "$BATS_TEST_DIRNAME/zellij-config"
}

@test "fails when the release asset is missing" {
  run_check
  assert_failure
  assert_output --partial "zjstatus from its pinned URL didn't load or start"
  assert_output --partial "magic header not detected"
}

@test "fails when the plugin compiles but can't start" {
  printf '\0asm\1\0\0\0' >"$WORK/srv/zjstatus.wasm"
  run_check
  assert_failure
  assert_output --partial "zjstatus from its pinned URL didn't load or start"
  assert_output --partial "failed to load plugin"
}

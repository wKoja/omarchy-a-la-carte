#!/bin/bash
# Tests for host/shims. Fakes record their argv (one arg per line) to $LOG.
# shellcheck disable=SC2329 # the *_ok checks are passed to ok() by name
set -uo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
shims=$root/host/shims
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin"
export LOG=$tmp/log
for fake in systemd-run notify-send logger qs; do
  cat >"$tmp/bin/$fake" <<EOF
#!/bin/bash
{ echo "== $fake"; printf '%s\n' "\$@"; } >>"\$LOG"
EOF
  chmod +x "$tmp/bin/$fake"
done
export PATH=$tmp/bin:$shims:/usr/bin:/bin
export OALC_RUNTIME_DIR=$tmp/runtime OALC_STATE_DIR=$tmp/state OMARCHY_PATH=$tmp/host
mkdir -p "$tmp/host/shell" && : >"$tmp/host/shell/shell.qml"
unset TERMINAL VISUAL EDITOR
failures=0

# check <name> <expected log>: the fakes' log must equal the expected text.
check() {
  local got
  got=$(cat "$LOG" 2>/dev/null)
  if [[ $got == "$2" ]]; then
    echo "ok   $1"
  else
    echo "FAIL $1"
    diff <(echo "$2") <(echo "$got") | sed 's/^/     /'
    failures=$((failures + 1))
  fi
  : >"$LOG"
}

# ok <name> <command...>: the command must succeed.
ok() {
  local name=$1
  shift
  if "$@"; then
    echo "ok   $name"
  else
    echo "FAIL $name"
    cat "$LOG" 2>/dev/null
    failures=$((failures + 1))
  fi
  : >"$LOG"
}

RUN=$'== systemd-run\n--user\n--quiet\n--collect\n--'

OALC_TERMINAL=ghostty omarchy-launch-terminal
check "terminal without a command" "$RUN"$'\nghostty'

OALC_TERMINAL=ghostty omarchy-launch-terminal btop
check "terminal with a command" "$RUN"$'\nghostty\n-e\nbtop'

OALC_TERMINAL=xdg-terminal-exec omarchy-launch-terminal btop
check "xdg-terminal-exec takes the command bare" "$RUN"$'\nxdg-terminal-exec\nbtop'

presentation_ok() { [[ $(sed -n '7,9p' "$LOG") == $'-e\nbash\n-c' ]] && grep -q '^btop; code=' "$LOG"; }
OALC_TERMINAL=ghostty omarchy-launch-floating-terminal-with-presentation btop
ok "presentation terminal" presentation_ok

OALC_TERMINAL=ghostty EDITOR=nvim omarchy-launch-editor /tmp/x
check "editor in a terminal" "$RUN"$'\nghostty\n-e\nnvim\n/tmp/x'

omarchy-launch-browser https://example.com
check "browser with a url" "$RUN"$'\nxdg-open\nhttps://example.com'

omarchy-launch-webapp https://example.com
check "webapp" "$RUN"$'\nxdg-open\nhttps://example.com'

omarchy-notification-send -g X -u critical "Head" "Body"
check "notification" $'== notify-send\n-u\ncritical\n--\nX  Head\nBody'

ok "bar text color" test "$(omarchy-bar-text-color top 40 '#cacccc' '#101315')" = '#cacccc'

omarchy-shell shell ping >/dev/null
check "omarchy-shell calls the oalc host" $'== qs\nipc\n-n\n-p\n'"$tmp/host/shell"$'\ncall\n--\nshell\nping'

omarchy-weather-location --set Lisbon 38.7,-9.1
ok "weather location" test "$(jq -r .name "$tmp/state/settings/weather.json")" = Lisbon

stats_ok() { [[ $(omarchy-system-stats --bar-widget) == cpu* ]]; }
ok "system stats" stats_ok

cp "$shims/_fallback" "$tmp/_fallback"
ln -s _fallback "$tmp/omarchy-menu"
"$tmp/omarchy-menu" x 2>/dev/null
code=$?
"$tmp/omarchy-menu" x 2>/dev/null
fallback_ok() { [[ $code == 1 && $(grep -c '^== notify-send' "$LOG") == 1 && $(grep -c '^== logger' "$LOG") == 2 ]]; }
ok "fallback notifies once" fallback_ok

for probe in omarchy-hw-laptop omarchy-dns omarchy-theme-switcher; do ln -s _fallback "$tmp/$probe"; done
"$tmp/omarchy-hw-laptop" 2>/dev/null
code=$?
"$tmp/omarchy-dns" 2>/dev/null
"$tmp/omarchy-theme-switcher" --print-rows 2>/dev/null
probe_ok() { [[ $code == 1 && $(grep -c '^== logger' "$LOG") == 3 ]] && ! grep -q '^== notify-send' "$LOG"; }
ok "startup probes log without notifying" probe_ok

# The quiet calls above must not use up the once-per-session notification.
"$tmp/omarchy-dns" Cloudflare 2>/dev/null
"$tmp/omarchy-theme-switcher" 2>/dev/null
action_ok() { [[ $(grep -c '^== notify-send' "$LOG") == 2 ]]; }
ok "a probed command called as an action still notifies" action_ok

exit $((failures > 0))

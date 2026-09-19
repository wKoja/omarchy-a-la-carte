# shellcheck shell=bash
# Shared helpers for oalc's omarchy-* stand-ins. Sourced, not run.

# Launch a user-facing app outside the host's systemd unit, so it survives
# `oalc host restart` and doesn't inherit the host's shim PATH.
oalc_detach() {
  systemd-run --user --quiet --collect -- "$@" >/dev/null 2>&1 || setsid -f "$@" >/dev/null 2>&1
}

# Run "$@" in the user's terminal. xdg-terminal-exec takes the command bare;
# other terminals (ghostty, alacritty, foot, kitty) take it after -e.
oalc_in_terminal() {
  local term=${OALC_TERMINAL:-${TERMINAL:-xdg-terminal-exec}}
  if (($# == 0)); then
    oalc_detach "$term"
  elif [[ ${term##*/} == xdg-terminal-exec ]]; then
    oalc_detach "$term" "$@"
  else
    oalc_detach "$term" -e "$@"
  fi
}

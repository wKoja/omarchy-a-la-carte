# Omarchy a la Carte (oalc)

Run [Omarchy](https://omarchy.org) 4 shell plugins from
[plugins.omarchy.org](https://plugins.omarchy.org/) on a regular Arch + Hyprland + Waybar
system. Bar widgets show up as Waybar modules. Their panels, services and overlays run in
a hidden Quickshell host built from Omarchy's own shell.

## How it works

- **The host** is Omarchy's `shell/` at a pinned commit plus three small patches: it uses
  oalc's config dirs, runs a "ghost" bar that is mapped but invisible, and loads the oalc
  bridge. It runs as `oalc-host.service` next to your Waybar, mako and hypridle, with
  Omarchy's lock, idle, notifications, OSD and polkit turned off.
- **Waybar** gets each bar widget one of two ways:
  - **Text route:** a `custom/oalc-<name>` module fed by `oalc bridge watch`, in
    your fonts and CSS.
  - **Pixel route:** a `cffi/oalc-<name>` module (`oalc_waybar.so`) showing frames the
    host renders.
  Clicks go back to the widget, and its panel opens under the module you clicked.
- **Omarchy commands** that plugins call (`omarchy-notification-send`,
  `omarchy-launch-terminal`, …) are stand-in scripts on the host's `PATH`. Commands oalc
  doesn't provide notify you once and fail.

## Install

Needs: Hyprland, Waybar ≥ 0.15, `quickshell`, `python`, `git`, `jq`, `curl`, `libnotify`,
`gtk3`.

```sh
make install PREFIX=~/.local       # or: cd packaging && makepkg -si
oalc catalog update
```

## Use

```sh
oalc search weather
oalc inspect <id>                                  # fetch, grade, pick the Waybar route
oalc install <id> --after custom/weather          # or --before / --replace MODULE, --bar OUTPUT
oalc install <id> --newer                          # the newer commit the marketplace checked
oalc list
oalc update [<id>]                                 # shows the diff before updating
oalc remove <id>                                   # undoes the Waybar edits exactly
oalc open <id>                                     # summon a panel/overlay (for keybinds)
oalc host start|stop|restart|status
```

oalc edits your Waybar config with minimal text changes. Each edit gets a timestamped
backup next to the file (`config.oalc-YYYYmmdd-HHMMSS`) and prints a diff. If the config
has comments (JSONC), oalc prints what to add by hand instead. Settings live in
`~/.config/oalc/oalc.toml` (`[waybar] height`, `[bridge] frame-ms`,
`[terminal] command`).

oalc doesn't start the host at login. To do that, run
`systemctl --user enable oalc-host.service`.

## Safety

Plugins are unsandboxed code that runs with your permissions, as on Omarchy. oalc installs
exactly the commit the marketplace checked (or the one you name), shows the diff on
update, and never runs a plugin's install scripts.

## Development

`uv run pytest`, `make check`, `docs/manual-test.md`. The design is in
`docs/superpowers/specs/2026-09-18-oalc-v0.1-design.md`.

# Omarchy a la Carte (oalc)

Run [Omarchy](https://omarchy.org) 4 shell plugins from
[plugins.omarchy.org](https://plugins.omarchy.org/) on a regular Arch + Hyprland + Waybar
system. Bar widgets show up as Waybar modules. Their panels, services and overlays run in
a hidden Quickshell host built from Omarchy's own shell. It also runs on Arch + KDE Plasma
(Wayland), where bar widgets go in Plasma's own panel (see [KDE Plasma](#kde-plasma)).
oalc works out which desktop it's on by itself.

## How it works

- **The host** is Omarchy's `shell/` at a pinned commit plus four small patches: it uses
  oalc's config dirs, runs a "ghost" bar that is mapped but invisible, loads the oalc
  bridge, and fixes overlays and popups under KDE Plasma's KWin. It runs as `oalc-host.service` next to your Waybar, mako and hypridle, with
  Omarchy's lock, idle, notifications, OSD and polkit turned off.
- **Waybar** gets each bar widget one of two ways:
  - **Text route:** a `custom/oalc-<name>` module fed by `oalc bridge watch`, in
    your fonts and CSS.
  - **Pixel route:** a `cffi/oalc-<name>` module (`oalc_waybar.so`) showing frames the
    host renders.
  Clicks go back to the widget, and its panel opens under the module you clicked (or
  centered under the bar, for plugins whose panel asks for that).
- **Omarchy commands** that plugins call (`omarchy-notification-send`,
  `omarchy-launch-terminal`, …) are stand-in scripts on the host's `PATH`. Commands oalc
  doesn't provide notify you once and fail.

## Install

Needs: Hyprland, Waybar ≥ 0.15, `quickshell`, `python`, `git`, `jq`, `curl`, `libnotify`,
`gtk3`. Building also needs `gcc`, `make` and `pkgconf`.

oalc isn't on the AUR yet. Install it from this repo:

```sh
git clone https://github.com/wKoja/omarchy-a-la-carte
cd omarchy-a-la-carte
make install                       # into ~/.local; or, as a pacman package: cd packaging && makepkg -si
oalc catalog update
```

The build fetches Omarchy's shell at the commit pinned in `host/UPSTREAM`.

## Use

```sh
oalc search weather
oalc inspect <id>                                  # fetch, grade, pick the Waybar route
oalc install <id> --after custom/weather          # or --before / --replace MODULE, --bar OUTPUT
oalc install <id> --newer                          # the newer commit the marketplace checked
oalc list
oalc update [<id>]                                 # shows the diff before updating
oalc remove <id>                                   # undoes the Waybar edits exactly
oalc remove clock                                  # or search what's installed: asks first, -y skips
oalc open <id>                                     # summon a panel/overlay (for keybinds)
oalc host start|stop|restart|status|enable|disable
```

oalc edits your Waybar config with minimal text changes, and leaves comments and
formatting alone (JSONC is fine). It finds the config and style sheet the way Waybar does,
or uses the ones Waybar was started with (`-c`, `-s`). Each edit gets a timestamped
backup next to the file (`config.oalc-YYYYmmdd-HHMMSS`) and prints a diff. Without a flag,
a widget goes in its plugin's section on every bar; `--after`/`--before`/`--replace` edit
the first bar listing that module (also inside a `group/…`), and `--bar OUTPUT` picks the
bar Waybar shows on that output. If oalc can't place it, it says what to add by hand. The
hidden bar sits on the same edge as Waybar (top or bottom). Settings live in
`~/.config/oalc/oalc.toml` (`[waybar] height`, `[bridge] frame-ms`,
`[terminal] command`).

Installing a plugin enables `oalc-host.service`, so the host starts with your graphical
session and comes back if something stops the session's services. `oalc host disable`
turns that off.

## Safety

Plugins are unsandboxed code that runs with your permissions, as on Omarchy. oalc installs
exactly the commit the marketplace checked (or the one you name), shows the diff on
update, and never runs a plugin's install scripts.

## KDE Plasma

On a Plasma 6 Wayland session, oalc puts each bar widget in Plasma's panel, just left of
the system tray: an `oalc widget` applet that shows the widget's text in Plasma's font and
colours (text route) or the frames the host renders (pixel route). Clicking it opens the
plugin's panel above it. Overlays and services work as on Hyprland.

- **Install oalc as the pacman package** (`cd packaging && makepkg -si`): Plasma only loads
  the applet's compiled part from `/usr`. The package pulls in a Nerd Font for the icons.
- **Placement is fixed.** `--after`, `--before`, `--replace`, `--bar` and `--no-place` are
  Waybar-only. Drag a widget anywhere afterwards in Edit Mode; reinstalling or updating
  keeps it there, and `oalc remove` finds it wherever it is.
- oalc backs up `~/.config/plasma-org.kde.plasma.desktop-appletsrc` before each edit
  (`…appletsrc.oalc-YYYYmmdd-HHMMSS`).
- The hidden bar matches the tray panel's edge and thickness. After resizing the panel,
  run `oalc host restart`.
- Plugins that call Hyprland APIs are graded yellow: parts of them may not work.
- After upgrading the package, restart Plasma's shell to load the new applet:
  `systemctl --user restart plasma-plasmashell`.

oalc detects the desktop from the session (`HYPRLAND_INSTANCE_SIGNATURE`, or
`XDG_CURRENT_DESKTOP=KDE` on Wayland) and remembers it for sessions that can't tell, such as
SSH; `OALC_DESKTOP=hyprland|plasma` overrides it. Before every host start the unit runs
`oalc host sync`, which rewrites the host's environment and bar geometry for the session.

## Development

`uv run pytest`, `make check`, `make check-plasma` (the Plasma applet's QtTest suites;
needs `cmake`), `docs/manual-test.md`. The design is in
`docs/superpowers/specs/2026-09-18-oalc-v0.1-design.md`; Plasma support in
`docs/superpowers/specs/2026-12-05-kde-plasma-support-design.md`.

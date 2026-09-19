# Omarchy a la Carte (oalc)

Run Omarchy 4 ("Quattro") shell plugins from https://plugins.omarchy.org on a regular
Arch + Hyprland + Waybar system. Bar widgets show up as Waybar modules. Their panels,
services and overlays run in a hidden "ghost" Quickshell host built from Omarchy's own
shell (pinned commit + our patches).

## Status (2026-09-18)

- v0.1 is implemented per `docs/superpowers/plans/2026-09-18-oalc-v0.1.md` (spec:
  `docs/superpowers/specs/2026-09-18-oalc-v0.1-design.md`). `uv run pytest` and `make check` pass.
- Next: the manual acceptance test, `docs/manual-test.md`, with the user. It removes
  the prototype below.

## Read first

| doc | what |
|---|---|
| `docs/superpowers/specs/2026-09-18-oalc-v0.1-design.md` | the v0.1 design: install flow, host, bridge protocol, shims, errors, testing, packaging |
| `docs/analysis/omarchy-plugin-system.md` | how Omarchy plugins work; catalog stats; coupling |
| `docs/analysis/waybar-embedding.md` | ghost bar + text/pixel bridges; omacat and weather-radar installs; gotchas |
| `docs/ROADMAP.md` | earlier phase roadmap + spike results (partly superseded by the spec) |
| `prototypes/` | working prototype: `ghost/` (Bar.qml patch, run-ghost, shims), `waybar-cffi/` (C module) |

## Naming (decided)

CLI and Python package `oalc`; dirs `~/.config/oalc`, `~/.local/state/oalc`,
`~/.cache/oalc`, `~/.local/share/oalc`, `/run/user/$UID/oalc`; service `oalc-host.service`;
Waybar files `oalc.json` / `oalc.css`; modules `custom/oalc-<name>` / `cffi/oalc-<name>`;
IPC target `oalc.bridge`; env `OALC_*`; library `oalc_waybar.so`. The prototype still uses
the old names (`alc`, `alacarte`, `alacarte-proto`). Don't copy those names forward.

## Prototype still live on the user's machine

Remove it before the v0.1 manual test. Until then, leave it alone unless asked.

- `~/.local/share/alacarte-proto/`: patched Omarchy shell, isolated fake home with the omacat +
  weather-radar (0.2.2, commit `c6882ea`) plugins, shims, `alc_waybar.so`.
- Running: `qs -p /home/koja/.local/share/alacarte-proto/omarchy/shell` (started by hand
  with `ALC_BRIDGE_IDS=io.github.joejoeflyn.omacat ALC_BRIDGE_SCALE=2 ALC_TERMINAL=ghostty`).
  Frames go to `/run/user/1000/alc/`.
- `~/.config/waybar/config`: DP-2 bar has `cffi/omacat` in place of `custom/layout`, and
  `custom/radar` after `custom/weather`. Backup (pre-prototype): `config.bak-alc`.
- `~/.config/waybar/style.css`: `#custom-radar` added. Backup: `style.css.bak-alc`.
- Undo everything: restore both backups, `pkill -f '^qs -p /home/koja/.local/share/alacarte-proto'`,
  restart Waybar (`GTK_TOOLTIP_TIMEOUT=0 waybar`, as in `~/.config/hypr/autostart.conf`),
  `rm -rf ~/.local/share/alacarte-proto /run/user/1000/alc`.

## Working conventions

- **No persistence offers while experimenting.** Don't suggest autostart / exec-once /
  systemd enablement during prototypes or spikes unless the user brings it up.
- **Waybar config is not in git** (the user's dotfiles repo at `~` doesn't track it).
  Always make a timestamped backup before editing it, and show the diff.
- The user's shell exports `XDG_*_HOME`. **Overriding `HOME` alone doesn't isolate**
  test runs. Export all four XDG vars when testing against a throwaway home.
- `pkill -f` patterns: anchor them (`'^qs -p /path'`), or they match the shell running
  the command and kill it.
- Git: commit only when asked; author `wKoja <cfwilliam.ferreira@gmail.com>`; no `Co-Authored-By`
  or other AI-attribution trailers in commit messages.
- Python: stdlib only at runtime, pytest via `uv run pytest`, match the Phase 1 code style.
- User's environment: DP-2 1920×1080 at scale 1; Waybar 0.15.0 (40px tall, top); terminal
  Ghostty; mako; hypridle; Quickshell 0.3.1 from `extra`.

## Hard-won technical facts

- Plugins can't be "stripped" into standalone programs. They're QML pieces of
  `omarchy-shell` (`qs.Commons`, `qs.Ui`, host-injected `bar`/`shell`). We ship the host.
- An unmapped Quickshell window never renders (`grabToImage` fails). The ghost bar is
  mapped but invisible: transparent, `opacity 0` content, empty input mask,
  `ExclusionMode.Ignore`, background layer.
- The ghost bar height must match Waybar (`[bar] size-horizontal` in the host's
  `shell.toml`), or panels overlap Waybar.
- `rescanPlugins` is async. Poll `listPlugins` before enabling or clicking.
- Replacing a plugin's files in place keeps the **old QML cached**. Restart the host after installs/upgrades.
- Waybar CFFI ABI v2 passes config values via `toStyledString()`, **with a trailing
  newline**. Trim before unquoting. A reload (SIGUSR2) that loads a broken `.so` can kill
  Waybar, and a replaced `.so` needs a full restart.
- Waybar's `image` module aspect-fits into a `size`×`size` square. Use the CFFI module for pixels.
- Omacat's 32px art is drawn in a 16px box with `smooth: false`, so it loses pixels at 1×.
  Capturing at 2× plus center-crop fixes it. Its low fps is by design (`600 − 5·CPU%` ms per frame).
- Marketplace `listingValidatedCommit` can be broken on current Omarchy while
  `upstreamValidatedCommit` works (weather-radar: CARTO tiles now need an API key; panel
  couldn't close). Hence the `--newer` option in the design.
- Catalog: `https://raw.githubusercontent.com/omacom/omarchy-plugin-marketplace/main/site/catalog.json`.
  Omarchy pin: `omacom/omarchy` `quattro@8675600e9ea0c6b6011de378b0625172b9cfdd46`.

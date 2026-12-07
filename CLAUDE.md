# Omarchy a la Carte (oalc)

Runs Omarchy 4 ("Quattro") shell plugins (https://plugins.omarchy.org) on plain Arch with
Hyprland + Waybar or KDE Plasma. Bar widgets become Waybar modules or Plasma applets; panels,
services and overlays run in a hidden "ghost" Quickshell host built from Omarchy's shell
(pinned commit in `host/UPSTREAM` + `host/patches/`).

## Status

v0.1, Plasma support and Waybar generality are done; manual tests passed
(`docs/manual-test.md`). Specs and plans are in `docs/superpowers/`. Things to know:

- **Host unit**: `Restart=always`, and enabled on install (`oalc host enable/disable`). A daily
  04:15 `bing-wallpaper` → `hyprpaper` restart stops the graphical-session services cleanly;
  only the `WantedBy=graphical-session.target` symlink brings a disabled host back. While the
  host is down every oalc module goes dark.
- **Boot probes**: the vendored shell probes Omarchy commands at startup; `_fallback`'s
  `probe()` logs them without notifying. If "Not available outside Omarchy" notifications
  return after a pin bump, add the new names there.
- **Qt 6.12 `Color`**: QtQuick's own `Color` shadows `qs.Commons` `Color` (theme colors read
  `undefined`). The pin has upstream's fix; plugins get `strip.qualify_color` at install, so
  plugins installed before it need a reinstall/update.
- **Desktops**: `desktop.py` detects; `hyprland.py`/`waybar.py` = Waybar; `plasma.py` +
  `plasmashell.py` = Plasma (`oalc.widget` applets left of the tray, backed by the C++
  `plasma/` module: `make plasma check-plasma install-plasma`; `04-plasma.patch` for KWin).
- **Waybar**: oalc reads configs as Waybar 0.16 does (JSONC, `isValidOutput` for `--bar`,
  `group/*` anchors, config/style lookup order, `position`). Multi-bar
  `--after/--before/--replace` stay first-bar-only (the user's call).
- **CLI emoji** are TTY-gated (`style.py`); piped output is unchanged.
- Later polish: pixel-route jitter (fix: event-driven frame push). Omacat is janky on native
  Omarchy too; not an oalc bug.

## Read first

| doc | what |
|---|---|
| `docs/superpowers/specs/2026-09-18-oalc-v0.1-design.md` | install flow, host, bridge protocol, shims, errors, testing, packaging |
| `docs/analysis/omarchy-plugin-system.md` | how Omarchy plugins work; catalog; coupling |
| `docs/analysis/waybar-embedding.md` | ghost bar, text/pixel bridges, gotchas |
| `docs/ROADMAP.md` | old roadmap + spike results (partly superseded) |
| `prototypes/` | the original prototype; uses old names (`alc`, `alacarte`): don't copy them |

## Naming

CLI/package `oalc`; dirs `~/.config/oalc`, `~/.local/state/oalc`, `~/.cache/oalc`,
`~/.local/share/oalc`, `/run/user/$UID/oalc`; unit `oalc-host.service`; Waybar files
`oalc.json`/`oalc.css`; modules `custom/oalc-<name>`/`cffi/oalc-<name>`; IPC target
`oalc.bridge`; env `OALC_*`; library `oalc_waybar.so`.

## Conventions

- Don't suggest autostart/exec-once/systemd enablement during prototypes or spikes.
- The user's Waybar config isn't in git: back it up (timestamped) before editing, show the diff.
- The user's shell exports `XDG_*_HOME`: to isolate a test run, override all four, not just `HOME`.
- Anchor `pkill -f` patterns (`'^qs -p /path'`) or they kill the calling shell.
- Git: commit only when asked; author `wKoja <ferreira.william@proton.me>` (git config
  default); no `Co-Authored-By` or other AI trailers.
- Python: stdlib only at runtime; `uv run pytest`; match the existing style.
- User's setup: DP-2 1920×1080 @1; Waybar 0.15.0 (40px, top); Ghostty; mako; hypridle;
  Quickshell 0.3.1 (`extra`).

## Hard-won facts

- Plugins can't be made standalone: they're QML pieces of `omarchy-shell` (`qs.Commons`,
  `qs.Ui`, injected `bar`/`shell`). Hence we ship the host.
- An unmapped Quickshell window never renders (`grabToImage` fails). The ghost bar is mapped
  but invisible: transparent, `opacity 0`, empty input mask, `ExclusionMode.Ignore`,
  background layer. Its height must match Waybar (`[bar] size-horizontal` in `shell.toml`).
- `rescanPlugins` is async: poll `listPlugins` before enabling or clicking.
- Replaced plugin files keep the old QML cached: restart the host after installs/upgrades.
- Waybar CFFI ABI v2 passes config values via `toStyledString()` with a trailing newline:
  trim before unquoting. A SIGUSR2 reload loading a broken `.so` can kill Waybar; a replaced
  `.so` needs a full restart.
- Waybar's `image` module aspect-fits into a square: use the CFFI module for pixels.
- Omacat draws 32px art in a 16px box (`smooth: false`): capture at 2× and center-crop. Its
  low fps is by design (`600 − 5·CPU%` ms per frame).
- `listingValidatedCommit` can be broken while `upstreamValidatedCommit` works
  (weather-radar), hence `--newer`.
- oalc's CSS `@import` must be absolute: a relative one makes Waybar exit when the style
  sheet isn't next to `oalc.css`, or when it has a `#rrggbbaa` colour (Waybar then loads it
  as data). To test Waybar off-screen, run a throwaway `waybar -c … -s …` whose only bar has
  `"output": "NO-SUCH-OUTPUT-1"`.
- `/proc` lists every user's processes: filter by owner before trusting one (`Waybar.pids()`).
- **Plasma**:
  - No compositor sends frame callbacks while the display is off (DPMS), so frames stop.
  - `busctl --user --json=short call org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell
    evaluateScript s …` adds, configures, reorders (`w.index = tray.index`) and removes
    applets live; `readConfig` returns strings.
  - Applet content must be in `fullRepresentation` (`preferredRepresentation:
    fullRepresentation`); Plasma 6.8 never built our `compactRepresentation`.
  - A replaced QML file or `.so` needs a plasmashell restart. Floating panels sit 8 px off
    the edge.
  - Needs `ttf-nerd-fonts-symbols` (Omarchy's glyphs) and `inotify-tools` (plugin registry).
  - Test laptop: login shell is zsh, so wrap remote scripts in `bash -s`; `ydotool
    --absolute` only reaches (1,1), so move relatively from there.
- Catalog: `https://raw.githubusercontent.com/omacom/omarchy-plugin-marketplace/main/site/catalog.json`.

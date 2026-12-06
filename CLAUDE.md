# Omarchy a la Carte (oalc)

Run Omarchy 4 ("Quattro") shell plugins from https://plugins.omarchy.org on a regular
Arch + Hyprland + Waybar system. Bar widgets show up as Waybar modules. Their panels,
services and overlays run in a hidden "ghost" Quickshell host built from Omarchy's own
shell (pinned commit + our patches).

## Status (2026-09-19)

- **v0.1 done — manual acceptance test passed on 2026-09-19** (`docs/manual-test.md`,
  Results section). Implemented per `docs/superpowers/plans/2026-09-18-oalc-v0.1.md`
  (spec: `docs/superpowers/specs/2026-09-18-oalc-v0.1-design.md`); `uv run pytest` and
  `make check` pass; branch `oalc-v0.1`.
- Two fixes came out of the manual test: `Restart=always` on the host unit (a
  `systemctl kill` sends SIGTERM, which `Restart=on-failure` treats as clean → host
  didn't come back); and a stable `oalc` CSS class + small default padding on oalc's
  Waybar modules (they were cramped against the user's own pill widgets by default).
- The prototype was removed during the test (it's gone). The boot burst of ~22 "Not
  available outside Omarchy" notifications is fixed (2026-11-18): the vendored shell
  probes those commands at startup (menu `when:`/`checked:` guards, a few services), and
  `_fallback`'s `probe()` now logs them without notifying. A pin bump can add new probes;
  if notifications come back at boot, add the new names there. Polish item for later:
  the pixel route's inherent delivery jitter vs a native render (event-driven
  frame push is the design's post-v0.1 fix — but note omacat looks janky on native
  Omarchy too, so it isn't an oalc regression).
- CLI output now carries TTY-gated emoji on its glanceable signals (grade, command
  support, verified, warnings, install/remove results, host state, errors) via
  `src/oalc/style.py`'s `Style`; emoji only when stdout is a TTY and `NO_COLOR` is
  unset, so piped/redirected output stays byte-identical to before. Spec
  `docs/superpowers/specs/2026-09-25-emoji-output-design.md`, plan
  `docs/superpowers/plans/2026-09-26-emoji-output.md`.
- The host is now **enabled** on install (`_activate` calls `Host.enable()`), and
  `oalc host enable`/`disable` expose it. Reason: a session-wide service sweep (the
  user hit a daily `bing-wallpaper` → `hyprpaper` restart at 04:15 that stops the
  batch of graphical-session services, oalc-host included) leaves a `disabled` host
  down for hours — `Restart=always` never fires on a clean stop, so only the
  `WantedBy=graphical-session.target` symlink pulls it back. While down, every oalc
  Waybar module goes dark (text modules vanish, pixel modules freeze on last frame).
- **Qt 6.12 `Color` collision** (2026-10-11): Qt 6.12's QtQuick exports its own `Color`
  singleton, which shadows `qs.Commons` `Color` in any file importing QtQuick — every
  theme color reads `undefined` (black text, white panels). Host fixed by bumping the
  pin to upstream's fix (omacom/omarchy#14553, `Commons.Color` qualification); plugins
  fixed at install by `strip.qualify_color` (adds `import qs.Commons as Commons`,
  rewrites bare `Color.`), since upstream left third-party plugins to fix themselves.
  Plugins installed before this need re-stripping (reinstall/update).

- **KDE Plasma support** (2026-12-05, branch `oalc-plasma`): oalc detects Hyprland or
  Plasma (`src/oalc/desktop.py`; `hyprland.py` = the Waybar code, `plasma.py` +
  `plasmashell.py` = Plasma). On Plasma, bar widgets are `oalc.widget` applets placed just
  left of the tray via plasmashell scripting over D-Bus, backed by the `oalc.plasma` QML
  module (`plasma/`, C++/CMake; `make plasma check-plasma install-plasma`); host patch
  `04-plasma.patch` fixes overlays/popups/focused screen under KWin. Manual test passed on
  the Plasma test laptop (`docs/manual-test.md`, KDE Plasma section). Spec
  `docs/superpowers/specs/2026-12-05-kde-plasma-support-design.md`, plan
  `docs/superpowers/plans/2026-12-05-oalc-plasma.md`.

- **Waybar generality** (2026-12-06, branch `waybar-generic`): checked against Waybar
  0.16's source and a config corpus (Waybar's default, Omarchy 3's, multi-monitor,
  groups, JSONC). `jsonspan` now reads what Waybar's jsoncpp reads (comments, trailing
  commas, BOM), so JSONC configs are edited in place. `--bar` follows Waybar's
  `isValidOutput` (no `output` = every monitor, `!X`, `*`, `$VAR`); anchors are found
  inside the `group/*` lists a bar shows; a default placement that finds no list is an
  error, not a silent success. Config/style lookup follows Waybar (`config` before
  `config.jsonc`; `$WAYBAR_CONFIG_DIR`, `~/waybar/`; `style-dark/light.css`). The hidden
  bar follows Waybar's `position` (bottom supported; vertical warns). Multi-bar
  `--after/--before/--replace` stay first-bar-only (the user's call).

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
- **Plasma facts** (spec Spikes S1–S4): KWin renders the ghost bar on the Background
  layer, but no compositor sends frame callbacks while the display is off (DPMS), so frames
  stop then. plasmashell scripting (`busctl --user --json=short call org.kde.plasmashell
  /PlasmaShell org.kde.PlasmaShell evaluateScript s …`) adds, configures, reorders
  (`w.index = tray.index`) and removes applets live; `readConfig` returns strings. A panel
  applet must put its content in `fullRepresentation` (`preferredRepresentation:
  fullRepresentation`): Plasma 6.8 never built our `compactRepresentation`. A replaced QML
  file or `.so` needs a plasmashell restart. Plasma 6 floating panels sit 8 px off the edge.
  Omarchy's widgets/panels need a Nerd Font (`ttf-nerd-fonts-symbols`); its plugin registry
  needs `inotifywait` (`inotify-tools`). The test laptop's login shell is zsh: wrap remote scripts in
  `bash -s`. `ydotool --absolute` only reaches (1,1); move relatively from there.
- **oalc's CSS import must be absolute.** A relative `@import "oalc.css"` breaks Waybar
  (it exits: "Can't open style file") when the style sheet isn't next to `oalc.css`
  (`-s` elsewhere), or when the CSS has any `#rrggbbaa` colour: Waybar then rewrites it
  to `rgba()` and loads it as data, with no folder to resolve a relative import against.
  Old relative imports are migrated on the next install. To test Waybar without touching
  the user's screen, run a throwaway `waybar -c … -s …` whose only bar has
  `"output": "NO-SUCH-OUTPUT-1"`: it still loads the config and CSS.
- Catalog: `https://raw.githubusercontent.com/omacom/omarchy-plugin-marketplace/main/site/catalog.json`.
  Omarchy pin: `omacom/omarchy` `quattro@b83d3df0840504299d3099ebf391eb8110527edd` (bumped from
  `8675600` on 2026-10-11 for the Qt 6.12 `Color` fix; our 3 patches applied unchanged).

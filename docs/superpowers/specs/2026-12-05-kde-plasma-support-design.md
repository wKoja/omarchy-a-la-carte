# oalc on KDE Plasma — design

Date: 2026-12-05. Status: agreed in brainstorming, pending the user's review.

## Intent

oalc runs Omarchy 4 shell plugins on Arch + Hyprland + Waybar. This work makes it run on
**Arch + KDE Plasma** too, and sets oalc up to add more desktops later. oalc works out
which desktop it is running on and does the right thing without being told. The first
real Plasma user is a family member's laptop, which is where the manual test happens.

On Plasma, bar widgets appear **in Plasma's own panel, just left of the system tray**
(bottom right on a default Plasma layout). Clicking one opens its Omarchy panel next to
it, upward from a bottom panel. Overlays, panels and services work as they do on
Hyprland.

## Goals

- `oalc` detects the desktop (Hyprland or Plasma) and adapts install, remove, host
  start and clicks to it. The user doesn't pass a flag.
- On Plasma, `oalc install <id>` for a bar widget puts a Plasma panel widget just left
  of the system tray. `oalc remove <id>` takes it out again, wherever the user has
  dragged it since.
- Text widgets look native: Plasma's font and theme colours, plus icon glyphs. Pixel
  widgets stay crisp and smooth, as they are on Waybar.
- Panels, popups and overlays open in the right place and close properly under KWin.
- The code has a per-desktop seam, so a third desktop (Sway, niri, GNOME, …) can be
  added without touching the other two.

## Non-goals

- Distros other than Arch.
- Plasma on X11. Quickshell's layer-shell windows need Wayland.
- Choosing a position on Plasma. `--after`, `--before`, `--replace`, `--bar` and
  `--no-place` are Waybar-only. Plasma placement is fixed (see Placement).
- Vertical (left or right) Plasma panels in this version.
- Fractional display scaling (125%, 150%) in this version. The test laptop runs at
  100%. Pixel widgets keep today's fixed 1× or 2× capture.
- Waybar on Plasma, or Plasma's panel on Hyprland. Each desktop has one bar.
- System tray (StatusNotifierItem) icons. They're a possible later fallback for other
  desktops (see Approaches).
- Restyling Omarchy's panels to look like Breeze. Panels keep Omarchy's theme.
- Installing into `~/.local` on Plasma. Plasma only loads compiled QML modules from
  system paths, so on Plasma oalc is installed as the pacman package.

## Anti-goals

- **Any change to the Hyprland experience.** Hyprland + Waybar must keep working exactly
  as today: same commands, flags, output and files. Today's tests must pass unchanged,
  apart from imports that move.
- Fighting the user's Plasma layout. oalc places a widget once. If she moves it, oalc
  leaves it there on reinstall or update and still finds it on remove.
- Blocking or wedging plasmashell. The Plasma widget never does blocking I/O on the GUI
  thread, and a missing or hung host only dims the widget.

## Constraints

- Arch only, Plasma 6 Wayland (current Arch). Quickshell 0.3.1 from `extra`.
- Python stays stdlib-only at runtime. pytest via `uv run pytest`. Match the existing
  code style (`dataclass` services with injectable `run`/`sleep`, `*Error` exceptions).
- The host stays Omarchy's shell at the pinned commit plus oalc's patches, applied by
  `scripts/build-host`. KWin fixes are new patches, not edits to vendored files. Any
  Plasma-only behaviour in a patch is gated, so Hyprland runs the same QML path as today.
- The bridge protocol (`host/qml/OalcBridge.qml`: `watch`, `click`, `scroll`, `tooltip`,
  plus PNG frames at `$OALC_RUNTIME_DIR/<id>.png`) is the contract for the Plasma widget
  too. Extend it only if something can't be done otherwise.
- Naming follows CLAUDE.md (`oalc`, `OALC_*`, `oalc-host.service`). New names: desktop
  ids `hyprland` and `plasma`; the Plasma widget's package id `oalc.widget`; the compiled
  QML module `oalc.plasma`. The builder may rename these before the first install, never
  after.

## Approaches

Two choices were made in brainstorming.

**Where widgets show on Plasma.**
- **A. Widgets inside Plasma's panel.** One oalc Plasma widget instance per plugin, as
  wide as the widget is on Waybar, placed left of the tray. Plasma only.
- **B. System tray icons (StatusNotifierItem).** Works on any desktop with a tray, but
  every widget becomes a small square icon and text such as "23° ☁" doesn't fit.

**Picked A.** Most bar widgets are wide or text-based, and the tray would cramp them. B
stays a candidate fallback for desktops added later.

**How the Plasma widget talks to the host.**
- **1. Plasma widget plus a small compiled QML module (C++).** Event-driven like the
  Waybar CFFI module: text arrives over the bridge socket as it changes, and a frame
  loads only when the host writes a new one. Clicks carry the widget's exact position.
  Needs a CMake/Qt build and a system-wide install.
- **2. Pure-QML Plasma widget that polls.** No compiling, installs anywhere, but text
  comes from running a command about twice a second and frames are re-read on every
  tick. It also relies on Plasma's legacy command-running module.

**Picked 1.** It works the same way as the Waybar side and keeps pixel widgets smooth.
On Arch the pacman package is the normal way to install anyway.

## Design

### 1. Desktop detection and the per-desktop seam

A new module (proposed `src/oalc/desktop.py`) detects the desktop once per CLI run:

| detected | when |
|---|---|
| `hyprland` | `HYPRLAND_INSTANCE_SIGNATURE` is set |
| `plasma` | `XDG_CURRENT_DESKTOP` contains `KDE` and the session is Wayland (`WAYLAND_DISPLAY` set or `XDG_SESSION_TYPE=wayland`) |
| error | anything else: name what was detected and say oalc supports Hyprland and Plasma (Wayland) |

`OALC_DESKTOP=hyprland|plasma` overrides detection, for tests and odd sessions such as
running oalc over SSH. *(builder's call: whether to also expose it as a setting)*

Each desktop provides the same set of operations. The Hyprland one wraps today's code
(`Waybar`, `hyprctl` lookups) without changing what it does:

- **bar integration:** add or keep a bar widget for a plugin, remove it, reload. Waybar
  module edits on Hyprland; Plasma panel applets on Plasma.
- **ghost bar geometry:** the screen edge and thickness the host's hidden bar must
  match. Hyprland: top, Waybar's height (today's `[waybar] height` / `detect_height`).
  Plasma: the tray panel's edge and thickness (section 4).
- **install options:** which placement flags are allowed. Plasma refuses `--after`,
  `--before`, `--replace`, `--bar` and `--no-place` with one clear error line.
- **host environment:** extra `host.env` values, at least `OALC_DESKTOP`, so the host's
  patches and shims know where they run. *(design call)* `host.env` lives in
  `/run/user/$UID` and is gone after a reboot, so the enabled unit can't rely on an
  earlier `oalc host start` having written it. The unit gains
  `ExecStartPre=<bindir>/oalc host sync`. That command detects the desktop from the
  systemd user environment, writes `host.env`, and writes that desktop's ghost
  geometry (section 4) from saved values. On Hyprland the user environment already
  carries `HYPRLAND_INSTANCE_SIGNATURE` and `XDG_CURRENT_DESKTOP` (checked on the
  maintainer's machine). Spike S1 checks the same on Plasma. If detection fails there,
  `sync` uses the desktop recorded by the last successful run.
- **default terminal**, for the terminal shim when `[terminal] command` and `$TERMINAL`
  are both unset: Hyprland keeps `xdg-terminal-exec`; Plasma uses `konsole`.

`Installer` and `cli.App` talk to the detected desktop instead of to `Waybar` directly.
`installed.json` records which desktop placed each plugin (`"desktop": "plasma"`).
Records without the field are Hyprland's. `remove` and `update` use the recorded desktop,
and refuse with a clear message when it differs from the current session ("installed
under Hyprland; run oalc remove there").

`oalc bridge click` (the Waybar text route) keeps using `hyprctl` cursor lookup. Only
Hyprland uses it.

### 2. The Plasma widget

Two installed parts, both shipped by the pacman package:

- **Plasma widget package** `oalc.widget` in `/usr/share/plasma/plasmoids/oalc.widget/`
  (`metadata.json`, `contents/ui/main.qml`, `contents/config/main.xml`). It is a panel
  applet with no configuration UI. Its content lives in `fullRepresentation`, shown inline
  in the panel (`preferredRepresentation: fullRepresentation`; see Spike S4). Its config keys are written by oalc: `pluginId`,
  `route` (`text`|`pixel`) and `scale`. The widget derives the pixel crop from its own
  height at run time, the way `pixel_module` derives it from the bar height: height
  minus 4. `scale` > 1 also crops the width to the same value, keeping the centre of
  2× icon art square.
- **Compiled QML module** `oalc.plasma` in `/usr/lib/qt6/qml/oalc/plasma/`, built with
  CMake (`qt_add_qml_module`). It provides one object (proposed `OalcWidget`) that the
  QML binds to:
  - in: `pluginId`, `route`, crop size, frame interval, runtime dir (default
    `$XDG_RUNTIME_DIR/oalc`).
  - out: `text`, `tooltip`, `cssClass` (`active`|`dimmed`|``), `down`, and the current
    frame for the pixel route, painted by a `QQuickPaintedItem` or served by an image
    provider *(builder's call)*.
  - methods: `click(button, screenX, screenName)`, `scroll(delta)`.

Behaviour mirrors the Waybar side:

- **Text route.** Hold a `QLocalSocket` to `bridge.sock`, send
  `{"op":"watch","id":…}` and update properties on each state line. Reconnect with
  backoff while the host is down, as `bridge.watch` does. Show `text` in a Plasma label
  in the panel's font and colours. `active` uses the highlight colour, `dimmed` lowers
  opacity, and the tooltip comes from the state line.
- **Pixel route.** Poll the PNG's mtime every frame interval and decode only when it
  changes. Keep the last good frame if a read catches a half-written file. Center-crop,
  never scale, to the crop size so 2× art stays crisp. A frame older than 3 s marks the
  widget down. Tooltips use the `tooltip` op on hover, cached for 1 s, as the CFFI
  module does.
- **Clicks and scrolls** go out on a short-lived connection without blocking the GUI
  thread. The click carries `x` (the pointer's x relative to its screen) and `monitor`
  (the screen's connector name, e.g. `eDP-1`). The host's existing `anchorAt` then opens
  the panel at that spot. Wheel steps use the Qt `angleDelta` units the bridge already
  expects.
- **Host down.** The widget keeps a small, dimmed placeholder with a tooltip saying the
  oalc host isn't running, so the panel doesn't reflow and the problem is visible.
  *(builder's call: exact look)*
- **Fonts.** Omarchy widgets and panels use Nerd Font glyphs, and Plasma's default fonts
  don't have them. The package depends on `ttf-nerd-fonts-symbols` (2.4 MiB, symbols
  only), so fontconfig fallback finds the glyphs both in the Plasma label and in the
  host's panels. *(design call: chosen over Omarchy's own `ttf-jetbrains-mono-nerd`,
  which is 232 MiB and would be forced on Hyprland users who already have a Nerd
  Font.)*

### 3. Placement on Plasma

oalc drives plasmashell through its scripting interface (`org.kde.PlasmaShell`
`evaluateScript` on the session bus, called from Python with `busctl --user` or `gdbus`;
both ship on Arch Plasma systems). Every scripted call is built by one module and goes
through an injectable `run`, so it can be unit-tested with a fake.

- **Install (no existing widget for this plugin):** find the horizontal panel that
  contains `org.kde.plasma.systemtray`. If several do, use the first one on the primary
  screen. Add an `oalc.widget` applet, write its config keys, and order it immediately
  before the tray. If no panel has a tray, fail with "add a System Tray to a panel, then
  retry". If the tray is in a vertical panel, fail too (non-goal).
- **Reinstall / update (a widget for this plugin exists anywhere):** update its config
  keys (route, crop) in place and don't move it.
- **Remove:** delete every `oalc.widget` applet whose `pluginId` matches, in any panel.
  The same sweep is the safety net for orphans, like `Waybar.drop_modules_for`.
- **Backup.** Before oalc's first edit in a run, copy
  `~/.config/plasma-org.kde.plasma.desktop-appletsrc` to a timestamped sibling
  (`…appletsrc.oalc-YYYYmmdd-HHMMSS`), matching the Waybar backups. No diff is printed:
  the file is Plasma's, and its diffs are noise.
- `installed.json` records the applet id and containment id for display in
  `oalc list`. Remove matches on config, not on the recorded ids, since ids can change
  when the user moves the widget between panels.

The exact scripting calls for "insert before the tray" are unverified. See Spike S2.
On the test laptop the read-only part already works: `panels()` and `p.widgets()` list
each widget's `id`, `type` and `index`, and the containment's `[General]` group holds an
`AppletOrder` key (`3;4;25;5;6;7;18;19;29`).

**Verified scripting calls (Spike S2, 2026-12-05, Plasma 6.8.3).** All run through
`busctl --user --json=short call org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell
evaluateScript s '<js>'`. The reply is `{"type":"s","data":["<everything print()ed>"]}`.
Everything below takes effect live, with no plasmashell restart:

- (a) add: `var p = panelById(2); var w = p.addWidget("org.kde.plasma.icon"); print(w.id)`
  returns the new id (32). Its `index` is `-1` until the layout places it at the end.
- (b) config: `w.currentConfigGroup = ["General"]; w.writeConfig("pluginId", "x");
  w.readConfig("pluginId")`. `readConfig` returns **strings** (`writeConfig("scale", 2)`
  reads back as `"2"`).
- (c) order: `w.index = tray.index` (the tray's index read first) puts the widget
  immediately before the tray **live**. The tray shifts right by one, and Plasma saves
  `AppletOrder` within seconds (`3;4;25;5;6;33;7;18;19;29`). `w.index` is writable; no
  `AppletOrder` editing or restart is needed.
- (d) find: loop `panels()` → `p.widgets()`, set `w.currentConfigGroup = ["General"]`,
  compare `w.readConfig("pluginId")`.
- (e) remove: `w.remove()`. The widget stays in `p.widgets()` until the script returns,
  then disappears from the panel and from `appletsrc` (no undo notification shows).
- (f) errors: a JS exception makes `busctl` exit 1 with
  `Call failed: Error: ReferenceError: nonexistent is not defined at line 1` on its output,
  followed by a backtrace.

So the restart fallback below is never needed for placement or removal on Plasma 6.8.
It stays as the documented fallback only if a later Plasma breaks live reordering.

**If Plasma can't reorder or remove a widget while running** (decided by the user):
oalc writes the order (`AppletOrder`) or removal, then restarts the desktop shell
(`systemctl --user restart plasma-plasmashell`). The panel and desktop blank for a
second or two. oalc says it is doing this before it does it. Placement stays fixed; the
user is never asked to drag the widget into place.

### 4. Ghost bar geometry on Plasma

The host's hidden bar must sit on the same edge as the tray panel, with the same depth,
so Omarchy panels open flush against Plasma's panel and don't cover it.

- At install and at `oalc host start|restart`, read the tray panel's `location` and
  thickness through the same scripting interface. Write `bar.position` into the host's
  `shell.json` (`top`|`bottom`) and the size into `shell.toml` (`size-horizontal`),
  which `layout.write_shell_toml` already does for Hyprland.
- Plasma 6 panels float by default, leaving an **8 px** gap at the screen edge
  (`FLOATING_GAP = 8`; Spike S3). When the panel's config says `floating`, the ghost
  bar's size is the panel's thickness plus 8, so panels open past it. Plasma docks a
  floating panel while a window touches it (e.g. a maximized browser); panels then
  open 8 px higher than strictly needed, which is acceptable.
- No setting stores the Plasma height. It is re-read at install and at
  `oalc host start|restart`, so resizing the panel and running `oalc host restart`
  fixes things. The last values read are cached in oalc's state dir. `oalc host sync`
  (the unit's `ExecStartPre`) uses that cache, because plasmashell may not be up yet
  when the host starts at login.
- *(design call)* **Geometry follows the session.** `sync` writes `bar.position` and
  `size-horizontal` for whichever desktop is starting: `top` and `[waybar] height` on
  Hyprland, the cached panel values on Plasma. An account that logs into both
  therefore never starts Hyprland with Plasma's geometry. Running both desktops on one
  account isn't a goal beyond that: a plugin installed under one desktop has no bar
  widget on the other.

### 5. Host changes for KWin

A new patch (proposed `host/patches/04-plasma.patch`), gated on
`Quickshell.env("OALC_DESKTOP") === "plasma"` so Hyprland runs today's code:

- **Overlays** (`Ui/OverlayWindow.qml`). `contentReady` waits for a Hyprland monitor
  that never appears on KWin, so overlays never show. On Plasma, judge readiness from
  the Qt screen (geometry and `devicePixelRatio`) instead. `focusedScreen()` falls back
  to the screen of the most recently clicked oalc widget, then the primary screen.
- **Popups** (`Ui/PopupCard.qml`). Outside-click dismissal uses `HyprlandFocusGrab`,
  which does nothing on KWin. On Plasma, dismiss with a transparent click-catcher
  surface, the pattern `Ui/KeyboardPanel.qml` already uses for panels.
- **Keyboard-summoned panels** (`Bar.qml`'s focused-monitor lookup). Same fallback as
  overlays.
- **Ghost bar layer.** On Hyprland the ghost bar is on the Background layer. If KWin
  stops sending frame callbacks to it there (Spike S1), Plasma puts it on a layer KWin
  keeps painting. It stays transparent with an empty input mask.

Omarchy's panels (`Ui/KeyboardPanel.qml`) already dismiss through layer-shell
surfaces, not a Hyprland API. They are expected to work as-is, and the manual test
confirms it.

Shims: `omarchy-launch-terminal` uses the per-desktop default terminal from `host.env`.
`omarchy-notification-send` already goes through `notify-send`, which Plasma's
notification server handles.

### 6. Grading on Plasma

The analyzer already sets `uses_hyprland` (`Quickshell.Hyprland` or `hyprctl` in the
plugin). On Plasma, a plugin that uses them is graded at least **yellow**, with the line
"uses Hyprland APIs; parts may not work on Plasma". On Hyprland, grading doesn't change.
The report's `waybar:` line reads `panel:` on Plasma.

### 7. Packaging and docs

- `PKGBUILD`: build and install the QML module and the Plasma widget package.
  `makedepends` gains `cmake` and `qt6-declarative`. `depends` gains
  `ttf-nerd-fonts-symbols`. `pkgdesc` mentions Plasma.
- `Makefile` *(design call)*: `make`, `make install`, `make uninstall` and `make check`
  stay exactly as they are, so a Hyprland source build needs no cmake and installs no
  Plasma files. New targets `plasma`, `install-plasma`, `uninstall-plasma` and
  `check-plasma` build, install, remove and test the Plasma parts. The PKGBUILD calls
  them too.
  On Plasma, `oalc install` checks that the QML module is installed under
  `/usr/lib/qt6/qml` and otherwise stops with "on KDE Plasma, install oalc as a pacman
  package (cd packaging && makepkg -si)".
- After installing or upgrading the package, plasmashell must be restarted to load a
  replaced `.so` (`systemctl --user restart plasma-plasmashell`). oalc prints this the
  first time it places a widget after an upgrade *(builder's call: how it detects that;
  mtime comparison as `module_is_stale` does is fine)*.
- README: per-desktop requirements and a short Plasma section. CLAUDE.md status gets a
  line.

## Test machine

The user chose to develop and test the Plasma side on the laptop itself, over SSH on
the home network. The address and credentials come from the user and are never stored
in the repo. Read on 2026-12-05:

- Arch, kernel 7.3, **Plasma 6.8.3** (KWin Wayland), **Qt 6.12.1**, the same Qt as the
  maintainer's machine. `plasma-plasmashell.service` runs under systemd.
- One screen, `eDP-1`, 1920×1080 at **scale 1** (ThinkPad T480, FHD).
- One panel: **bottom, 44 px, floating, fill width**. Order: kickoff, pager, an icon,
  task manager, margins separator, **system tray (index 5)**, digital clock, show
  desktop, panel spacer.
- The systemd user environment has `XDG_CURRENT_DESKTOP=KDE`,
  `XDG_SESSION_TYPE=wayland`, `WAYLAND_DISPLAY`, `KDE_SESSION_VERSION=6`, so detection
  works for the host unit (section 1).
- Already installed: `qt6-base`, `qt6-declarative`, `qt6-tools`, `gcc`, `make`,
  `pkgconf`, `git`, `curl`, `libnotify`, `gtk3`, `python`, `konsole`, `spectacle`.
  **Missing:** `quickshell`, `cmake`, `jq`, `ttf-nerd-fonts-symbols`. Installing them
  needs `sudo` on her machine.
- The user is usually logged in and using it. Steps she would see, such as placing
  widgets, restarting plasmashell or opening panels, need a heads-up to the user first.
  Visual checks use `spectacle -b -n -f -o <file>` over SSH, and the screenshot is
  copied back.

## Spikes before building

These were stated from memory and documentation, not verified. **None has been run
yet, so the plan starts with them.** Each one is a short throwaway check on a real
Plasma 6 Wayland session. Its result goes back into this design before later tasks
depend on it.

- **S1. Ghost host on KWin.** With the host running, does the hidden bar keep rendering
  and `grabToImage` keep producing frames? KWin may stop frame callbacks for a surface
  it doesn't paint, and Qt then stops rendering. Try the Background layer, then others.
  **Result (2026-12-05): works on the Background layer; no layer change needed.** Frames
  (`omarchy.audio.png`) and text (`omarchy.clock` → `"Saturday 12:03"`) flow. Frames
  stop while the display is powered off (DPMS off): no compositor sends frame callbacks
  then, so this matches Hyprland and needs no fix; the pixel widget dims after 3 s and
  recovers when the screen wakes. Other findings:
  - `inotifywait` (package `inotify-tools`) is missing on a stock Plasma system. Omarchy's
    `PluginRegistry` runs it to watch the plugins folder and restarts it every second
    when it's absent, so the package must depend on `inotify-tools` (pre-existing gap,
    also true for Hyprland users who lack it).
  - Expected, harmless warnings: `hyprland_global_shortcuts_v1` unsupported
    (Omarchy's global shortcuts are Hyprland-only; `oalc open` uses IPC and still
    works), `hyprctl` not found (`Style` keeps its defaults).
  - An overlay (`shell summon omarchy.emojis`) never appears: `Hyprland.monitors` is
    empty (`quickshell.hyprland.ipc: ServerNotFoundError "j/monitors"`), confirming the
    section 5 `OverlayWindow` patch is needed. The PopupCard check couldn't run: the
    host's `omarchy.tray` has no items while Plasma owns the tray, so no PopupCard opens.
  - Arch's `quickshell` 0.3.2 warns that it was built against Qt 6.12.0 while 6.12.1 is
    installed. Same on the maintainer's machine; rendering works on both.
- **S2. Plasma scripting.** Add an applet, write its config, put it immediately before
  the tray, find applets by config, remove them. Confirm each step works at runtime
  without restarting plasmashell.
  **Result (2026-12-05): every step works live; see "Verified scripting calls" in
  section 3.** Her panel was restored to its original `AppletOrder` afterwards.
- **S3. Floating panel.** Measure the gap and confirm Omarchy panels open flush above a
  floating bottom panel, and above a non-floating one.
  **Result (2026-12-05):** with `size-horizontal = 44` and the panel docked (a
  maximized window touching it), the clock panel's bottom edge sits about 6 px above
  Plasma's panel (Omarchy's own panel margin): no overlap. The floating margin is 8 px:
  Plasma's `Panel.qml` uses the theme's `floating` SVG margins, else 8, and Breeze
  gives 8. So `FLOATING_GAP = 8`.
- **S4. Module loading.** plasmashell imports `oalc.plasma` from `/usr/lib/qt6/qml`, and
  a panel widget can hold a `QLocalSocket` connection without warnings.
  **Result (2026-12-05), with a throwaway `oalc.spike` module and applet:**
  - A `qt_add_qml_module(... PLUGIN_TARGET <same>)` build gives one `lib<name>.so` plus
    `qmldir` (and `.qmltypes`). Installed to `/usr/lib/qt6/qml/oalc/spike/`, it imports in
    plasmashell and in a plain `qml` engine, and its `QLocalSocket` connects from inside
    a panel applet.
  - **The panel shows a `PlasmoidItem`'s `fullRepresentation` inline, not its
    `compactRepresentation`.** With `preferredRepresentation: compactRepresentation`,
    Plasma 6.8 never built the compact item (`compactRepresentationItem` stayed null) and
    showed an empty 28×28 default instead. With `preferredRepresentation:
    fullRepresentation` and the content in `fullRepresentation` (`Layout.minimum/
    preferred/maximumWidth` = the content's implicit width), the label drew just left
    of the tray. The oalc widget uses this pattern.
  - A user-installed package (`kpackagetool6 -i`) can be added live with no plasmashell
    restart. Replacing its QML or `.so` needs a restart (cached QML; mapped library).
  - `mapToGlobal(width / 2, 0).x - Screen.virtualX` = 1544 matched the label's centre in
    a screenshot, and `Screen.name` = `eDP-1`. Panel widgets sit at global y = 1044
    (panel top 1036 + 8 px margin), 28 px tall in the 44 px panel.
  - Replacing the `.so` by rename (as pacman does) shows the old copy as
    `/usr/lib/qt6/qml/oalc/spike/liboalcspike.so (deleted)` in plasmashell's
    `/proc/<pid>/maps`, so the staleness check in section 7 works.

## Testing

- **Python (pytest):** detection (env combinations, the override, the error); the Plasma
  bar integration with a fake `run` (the script text sent for install, reinstall and
  remove, no panel with a tray, vertical panel, the backup); refusing Waybar-only flags
  on Plasma; the desktop recorded in `installed.json` and the cross-desktop refusal;
  Plasma grading; ghost geometry written to `shell.json`/`shell.toml`. Hyprland tests
  stay green.
- **C++:** a small QtTest for state-line parsing, crop math and the stale-frame rule,
  run by `make check`.
- **Patch check:** `scripts/build-host --check` covers the new patch.
- **Manual:** a Plasma section in `docs/manual-test.md`, run on the laptop: install a
  text widget and a pixel widget, check they sit left of the tray, click through to a
  panel and close it by clicking outside, open an overlay, drag a widget then remove
  it, kill the host and watch the widgets dim and recover, and run the Hyprland
  section again on the maintainer's machine.

## Left to the builder

Module and class names beyond those fixed above; how the Python side splits into files;
the QML layout of the Plasma widget and its down-state look; `QQuickPaintedItem` versus
image provider; `busctl` versus `gdbus`; how upgrade staleness is detected; and wording
of new CLI messages, following the existing `Style` helpers.

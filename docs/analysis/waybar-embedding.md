# Embedding Omarchy bar widgets in Waybar

Research + prototype, 2026-09-18. Waybar 0.15.0, Quickshell 0.3.1, Hyprland 0.56.2,
Omarchy `quattro@8675600`.

**Answer: yes.** Omarchy bar widgets can appear as ordinary Waybar modules while
Quickshell runs hidden. The prototype showed an unmodified Omarchy clock, an Omarchy
workspaces widget and the community plugin `io.github.dpulpeiro.collie` inside a Waybar
instance. Clicking the Waybar clock opened Omarchy's calendar panel right above it.

## Waybar's ways in

| mechanism | what it gives a third party | fit |
|---|---|---|
| `custom/<name>` | script output as text/Pango markup; JSON `{text, tooltip, class, alt, percentage}`; polled (`interval`), signalled (`signal`), or **continuous** (script keeps printing lines); `on-click[-right/-middle]`, `on-scroll-up/down` | **text bridge** |
| `image#<name>` | a PNG path, re-read on `interval`/`signal`, plus clicks/scroll | pixel stopgap. It scales with `Pixbuf::create_from_file(path, size, size)` (aspect-fit into a square), so it's exact only for square icons or when `size` equals the image width |
| `cffi/<name>` | a `.so` gets the module's `GtkContainer` and does anything GTK3 can (`wbcffi_init/deinit/update/refresh/doaction`, ABI v2) | **proper pixel bridge**: exact size, hover, tooltips, pointer coordinates |

Other routes don't work: a Wayland surface can't be embedded in another client (there's
no XEmbed equivalent), and Waybar has no plugin API besides CFFI.

## The hidden host: a ghost bar

- An **unmapped** Quickshell window never renders: `grabToImage` fails with
  "item is not attached to a window". So "hidden" can't mean `visible: false`.
- A **ghost** window works: mapped, `color: transparent`, content at `opacity: 0`,
  `mask: Region {}` (click-through), `ExclusionMode.Ignore` (reserves no space), and
  `WlrLayer.Background`. It's invisible and takes no input, yet it still renders, so
  `grabToImage` gives live pixels.
- The best thing to ghost is **Omarchy's real bar** (`plugins/bar/Bar.qml`). Widgets
  depend heavily on the `bar` object (`bar.run`, `bar.shell`, tooltips, click
  registration, `moduleWidgets`), and faking that would be fragile. Omarchy itself
  already grabs widget items to images, for its drag ghost (`captureBarDragGhost`).
- Popups work unchanged. `KeyboardPanel` is a full-screen layer surface that places its
  card relative to the anchor item in the bar window. With the ghost bar on the same
  edge and at the same height as Waybar, the panel lands where the user expects.

The prototype patch is `prototypes/ghost-bridge-Bar.qml.patch` (~90 lines added to `Bar.qml`):
`ALC_GHOST=1` turns on ghost mode; an `alc.bridge` IPC target has
`text(id)`, `click(id, button)` and `snap(id, path)`; and with `ALC_BRIDGE_DIR` set, a
timer writes a PNG of each widget every second. The Waybar side is
`prototypes/waybar-test-config.jsonc`.

## Which widgets fit which bridge (100 random catalog bar widgets)

| bar-visible part | share | bridge |
|---|---|---|
| only `WidgetButton` / `BarIconButton` / `BarIndicator` (text or one glyph) | 39% | text |
| same, plus a plain `Rectangle` (pill/background) | 7% | text (drop the pill; Waybar CSS styles it) |
| button plus `Image` / `Repeater` / `MultiEffect` | 14% | pixel |
| custom-drawn (own components, `Canvas`, images, graphs) | 40% | pixel |
| has a popup panel | 79% | both (panel opens from the ghost bar) |

### Text bridge (about 46% of widgets): looks native in Waybar

The host finds the widget's `WidgetButton` (it has `text`, `tooltipText` and
`triggerPress()`) and emits `{"text", "tooltip", "class"}`. The prototype returned
`{"text":"Friday 19:19","tooltip":"Right-click to toggle format"}` for the clock and
the Nerd Font glyph `󰩃` plus a live status tooltip for collie. Waybar renders it with the
user's own fonts and CSS. Clicks call `triggerPress(Qt.LeftButton|RightButton|MiddleButton)`,
which runs the widget's own handler, and that opens the panel. Scrolling maps to `wheelMoved(delta)`.

Production shape: a push stream, not polling. The prototype polls with a `qs ipc`
process per module per second, which is too heavy. `Quickshell.Io` has
`SocketServer`, so the host can push a JSON line whenever a bridged button's
`text`/`tooltipText`/`active` changes. Waybar then runs one continuous
`alc bridge watch <id>` per module (no `interval`), which relays lines from the socket.

Limit: multi-button widgets (e.g. workspaces) return only their first button. Those go
to the pixel bridge.

### Pixel bridge (the other ~54%): exact look

- **Stopgap:** the `image` module plus periodic snapshots. It worked for the square collie
  icon and for workspaces (`size` = 105, the image width). Wide widgets whose width changes
  get scaled. Polling a PNG every second is fine for a clock-rate widget and bad for animated ones.
- **Proper:** a CFFI module `alc-waybar.so` (C, GTK3, a few hundred lines):
  - a `GtkDrawingArea` sized to each frame, with frames pushed over the host's
    `SocketServer` (PNG first; shared memory if needed),
  - pointer events (enter/leave/motion/press/scroll with local x/y) sent back,
  - tooltip text set with `gtk_widget_set_tooltip_text`.
- **Hard part: input into custom-drawn widgets.** QML can call `triggerPress` or a
  widget's `toggle()`, but it can't inject a real pointer event at (x, y) into a
  window. For widgets that use their own `MouseArea`s, options are:
  (a) find the `MouseArea` under (x, y) with `childAt`/`mapFromItem` and call its
  handlers with a synthetic event object (works for handlers that only read
  `mouse.button`/`x`/`y`), or
  (b) a tiny C++ QML plugin that calls `QCoreApplication::sendEvent` on the ghost
  window. Prototype (a) first, and measure how many widgets it handles.

## First real install: Omacat in the user's Waybar (2026-09-18)

`io.github.joejoeflyn.omacat` is a 5-frame running cat whose speed follows CPU load. It
now runs in the real Waybar in place of `custom/layout`, using the CFFI pixel bridge:

- `prototypes/waybar-cffi/alc_waybar.c` (~150 lines, GTK3): it polls the frame PNG's
  mtime every 50 ms, keeps the last good frame when a read catches a half-written
  file, sends clicks to `alc.bridge click`, and fetches tooltips on hover from
  `alc.bridge tooltip`, at most once a second.
- `prototypes/ghost/run-ghost` plus `shims/`: `omarchy-system-stats` is copied verbatim
  (it only reads `/proc`), and `omarchy-launch-floating-terminal-with-presentation` runs
  `$ALC_TERMINAL -e …` after restoring the real `HOME`/`XDG_*`.
- Runtime copy: `~/.local/share/alacarte-proto/`. Frames go to `/run/user/$UID/alc/`, and
  the host snapshots only the ids listed in `ALC_BRIDGE_IDS`.
- **ABI gotcha:** in CFFI ABI v2, config values come from `Json::Value::toStyledString()`,
  **with a trailing newline**. Trim before unquoting, or every string arrives still quoted.
- Waybar exited after a `SIGUSR2` reload that loaded the broken first build. A fixed
  `.so` needs a full Waybar restart, not a reload.

## Second install: Weather Radar (text bridge and a big panel), 2026-09-18

`eduardodallecort.weather-radar` has a service, a bar icon, and a ~560px map panel.

- **Bar icon via the text bridge:** a Waybar `custom/radar` module polls
  `alc.bridge text` every 2 s and wraps the glyph in the user's own `[ {} ]` format and
  CSS. Clicks go to `alc.bridge click` (left toggles the panel, middle checks now).
  This was the first text-bridge module in the user's real Waybar.
- **Ghost bar height must match Waybar:** a `[bar] size-horizontal = 40` override in
  the ghost home's `~/.config/omarchy/shell.toml` put panels flush under the 40px Waybar.
- **Panel x-position:** this panel sets `centerOnBar: true`, so it opens centred on
  Omarchy too. That's correct. The anchor-to-cursor work is still needed for panels
  that follow their icon.
- **The marketplace-pinned commit was broken on current Omarchy:** CARTO base-map tiles
  now return an "API KEY REQUIRED" image to keyless requests, and the panel couldn't close
  (it writes a bar property the host made read-only). The marketplace had already
  compatibility-checked a newer commit (`upstreamValidatedCommit` `c6882ea`, 0.2.2)
  that fixes both. It bundles an offline Natural Earth base map. **So alc should let the
  user choose between `listingValidatedCommit` and `upstreamValidatedCommit`, showing both statuses.**
- **Stand-in scripts added:** `omarchy-weather-location` (Omarchy's own script with the
  state path moved to `~/.local/state/alacarte`) and `omarchy-notification-send`
  (mapped onto `notify-send`, so mako and friends display it; `-g` glyph is put in front of the headline).
- **QML cache gotcha:** swapping a plugin's files in place (rm + copy) plus
  `rescanPlugins` kept serving the **old** QML from the engine's component cache.
  Upgrades need a host restart (or a new install path) until the host handles it.

## Known gaps and decisions

- **Panel x-position:** the ghost widget sits where Omarchy's layout puts it, which may
  differ from where the user put the Waybar module. Centre modules happened to line up
  in the prototype. Fix: on click, move the ghost slot to the pointer's x (`hyprctl cursorpos`) before triggering.
- **Theme:** text-bridged widgets use Waybar's CSS. Pixel-bridged ones use Omarchy's
  `Color`, so the Phase 3 theme generator should derive `colors.toml` from the user's Waybar palette.
- **Fonts:** glyph widgets need a Nerd Font in the Waybar CSS (Omarchy uses JetBrainsMono Nerd Font).
- **Multi-monitor:** Omarchy builds one bar per screen. The ghost only needs one.
- **Config generation:** `alc waybar add <id>` should print (or merge) the module JSON
  for the right bridge, based on the analyzer's classification.
- **Plugin-owned surfaces:** plugins that add their own layer surfaces
  (e.g. `expose.window-overview`'s 48×48 hot corner) still do so. That's expected, but it should be listed in the compat report.

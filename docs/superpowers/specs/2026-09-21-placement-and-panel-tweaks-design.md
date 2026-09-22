# oalc placement & panel tweaks — design

> **Feature 2 (panels open under the widget) was DROPPED on 2026-09-22.** Clearing a
> plugin's `centerOnBar` made a real panel (weather-radar's full-screen keyboard panel)
> open mispositioned and undismissable, freezing input. Overriding the plugin author's
> centering is too risky per-plugin; only Feature 1 (placement) shipped.

Date: 2026-09-21. Status: approved in brainstorming, pending spec review.

Two small follow-ups from using the new default placement live: the default append landed
widgets past `clock`/`tray` at the monitor edge, and a panel that sets `centerOnBar`
opened centred rather than under its widget.

## Feature 1 — default append lands before the last item

The default placement (`oalc install` with no `--after/--before/--replace`) appends to the
end of the plugin's declared section. On a bar whose section ends with `clock`, `tray`, the
widget lands at the far right edge. Change the default so it inserts **before the last item
of the section** instead of at the very end, so it is never the rightmost widget.

Only `oalc.waybar.append_to_section` changes (the sole caller is the default-append path via
`Waybar.add`'s `append` mode); explicit `--after/--before/--replace` are untouched, and it
is still evaluated per bar.

Position, per bar's target list (the declared section, with the existing right/center/left
fallback):

| list | insert | result |
|---|---|---|
| ≥ 2 items | `, module` after the second-to-last item's end | `[…, a, module, last]` |
| 1 item | `module, ` before the only item's start | `[module, only]` |
| empty | `module` inside the brackets | `[module]` |
| already contains the module | no-op (idempotent) | unchanged |

**Byte-exactness is preserved.** Every insert uses a separator on the side that
`remove_everywhere` already strips: the ≥2 case inserts a left separator (`, module`) and
the module lands at a non-zero index, so removal deletes `, module`; the 1-item case inserts
a right separator (`module, `) at index 0, which `remove_everywhere`'s index-0 branch
removes. `remove_everywhere`, `Waybar.add`/`remove`, the installer and `installed.json` are
unchanged. The function keeps its name (`append_to_section`) with an updated docstring.

## Feature 2 — panels open under the widget

A plugin panel that sets `centerOnBar: true` (e.g. `eduardodallecort.weather-radar`'s
`Panel.qml`) centres on the bar regardless of its icon's position, so the bridge's
anchor-to-cursor has no effect. The host bridge will clear `centerOnBar` so the panel
anchors under the widget instead.

In `host/qml/OalcBridge.qml`, `anchorAt(item, x)` already runs on a click that carries a
cursor x and calls `retarget(...)` to walk the widget's `children`/`data`/loader `item` and
re-point each `anchorItem` that points into the widget at a proxy placed at x. In that same
`retarget` walk, when an object exposes a `centerOnBar` property that is `true`, set it
`false`. The panel then positions off the anchor (cursor x) rather than centring.

Scope and effects:
- Only clicks routed through the bridge with a cursor x are affected (the CFFI module sends
  `x`; `oalc bridge click` resolves and sends `x`). Keyboard/IPC opens without an x don't
  call `anchorAt`, so they keep the plugin's default.
- It overrides the plugin author's centring uniformly for bridged clicks. A wide panel
  (weather-radar's is ~560px) anchored under a right-edge widget extends leftward, and
  Omarchy's `KeyboardPanel`/`PopupCard` already clamp the card to the screen.
- Host QML change → needs `scripts/build-host` rebuild + `make install` to take effect.

## Units and interfaces

| unit | change |
|---|---|
| `src/oalc/waybar.py` | `append_to_section` inserts before the last item (three cases above); docstring |
| `host/qml/OalcBridge.qml` | `retarget` clears a truthy `centerOnBar` alongside re-pointing `anchorItem` |

## Testing

- `tests/test_waybar.py`: `append_to_section` lands before the last item for object and
  array configs, the 1-item and empty cases, idempotency, multi-bar; `append_to_section`
  then `remove_everywhere` round-trips byte-exact on single-line and multiline configs and
  across separator styles (compact `["a","b"]`, own-line arrays). Existing append tests are
  updated to the new position.
- `host/qml/OalcBridge.qml`: covered by the live host check (build clean via
  `scripts/build-host --check`; a manual click on a `centerOnBar` panel opens it under the
  widget). The QML has no unit harness.
- Live: `make install`, install a green panel plugin, click its icon → panel opens under it,
  not centred; a `centerOnBar` plugin's panel likewise anchors under the icon.

## Out of scope (YAGNI)

Name-based end-cap detection (clock/tray), a per-plugin "keep centred" opt-out, and making
`centerOnBar` override configurable — the uniform clear-on-bridged-click is enough for now.

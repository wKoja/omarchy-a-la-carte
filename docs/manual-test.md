# oalc v0.1 manual test

The acceptance test from the v0.1 spec, run on the author's desktop (Hyprland, Waybar
0.15 at 40px on DP-2, Ghostty, mako). Each step says what to expect. Note anything else
under "Results" at the end.

## 0. Remove the prototype

```bash
cp ~/.config/waybar/config.bak-alc ~/.config/waybar/config
cp ~/.config/waybar/style.css.bak-alc ~/.config/waybar/style.css
pkill -f '^qs -p /home/koja/.local/share/alacarte-proto'
rm -rf ~/.local/share/alacarte-proto /run/user/1000/alc
pkill -x waybar; (GTK_TOOLTIP_TIMEOUT=0 setsid -f waybar >/dev/null 2>&1)
cp ~/.config/waybar/config /tmp/oalc-mt-config.before
cp ~/.config/waybar/style.css /tmp/oalc-mt-style.before
```

Expected: Waybar shows the pre-prototype layout (`custom/layout` on DP-2, no radar).

## 1. Install oalc

```bash
make install PREFIX=~/.local
oalc catalog update
```

Expected: `oalc --help` works. `systemctl --user cat oalc-host` shows
`ExecStart=/home/koja/.local/lib/oalc/oalc-host`.

## 2. Omacat: pixel route

```bash
oalc install io.github.joejoeflyn.omacat --replace custom/layout
```

Expected:
- The summary says `waybar: pixel route at 2x`, `omarchy-system-stats (shimmed)`.
- The config diff adds an `include` line to both bars and turns `custom/layout` into
  `cffi/oalc-omacat`. `style.css` gets `@import "oalc.css";`.
- `reloaded Waybar`.
- The cat runs where the layout indicator was: crisp pixel art, faster under load.
- Hovering shows `CPU N%`. A left click opens btop in a Ghostty window.

## 3. Weather radar: text route, centred panel, `--newer`

```bash
oalc install eduardodallecort.weather-radar --newer --after custom/weather
```

Expected:
- Commit `c6882ea…` (upstream), `waybar: text route`.
- The radar glyph appears after `custom/weather` in Waybar's own font.
- A left click opens the ~560px map panel centred on the screen, flush under Waybar, with
  the offline base map. A second click or Esc closes it.
- A middle click runs a check, with no error.

## 4. Anchor to cursor: collie

```bash
oalc install io.github.dpulpeiro.collie --before clock
```

Expected: a left click on the collie glyph opens its small panel centred under the glyph.
Move the module to the far left of `modules-left`, run `pkill -USR2 waybar`, and click
again: the panel follows.

## 5. Hover, scroll, right click

Hover over each module, and scroll and right-click over radar and collie. Expected: tooltips
match the widgets. `journalctl --user -u oalc-host -b | grep -iE 'error|TypeError'` shows
nothing from the bridge.

## 6. Host restart

```bash
oalc host restart
systemctl --user kill oalc-host.service
```

Expected: after each command, the text modules vanish briefly (`oalc-down`) and come back
within ~5 s, and the cat dims to 40% and then resumes. After the kill, systemd restarts
the host within ~2 s.

## 7. List and status

`oalc list` shows three rows (commit, listing/upstream source, grade, route, module).
`oalc host status` shows `running` and the three ids.

## 8. Remove everything and compare

```bash
oalc remove io.github.dpulpeiro.collie
oalc remove eduardodallecort.weather-radar
oalc remove io.github.joejoeflyn.omacat
diff /tmp/oalc-mt-config.before <(grep -v '"include": \["/home/koja/.config/waybar/oalc.json"\],' ~/.config/waybar/config)
diff /tmp/oalc-mt-style.before <(grep -v '^@import "oalc.css";$' ~/.config/waybar/style.css)
oalc list
```

Expected: each remove prints a diff taking its module out. Both `diff`s print nothing:
the config is identical apart from the one-time include and import lines. `oalc list`
says `no plugins installed`.

## 9. Stop

`oalc host stop`. Nothing is enabled at login: oalc never runs
`systemctl --user enable`.

## Results

**2026-09-19 — PASS** (author's desktop: single DP-2 1920×1080 bar at 40px, Ghostty, mako;
host built offline from the pinned Omarchy commit).

Sections 0–9 all passed:
- **0** prototype removed, bar back to the pre-prototype layout.
- **1** `make install PREFIX=~/.local`; `oalc --help` works; unit `ExecStart` correct; catalog updated.
- **2** omacat: pixel route at 2×, `omarchy-system-stats`/presentation-terminal shimmed; `custom/layout` → `cffi/oalc-omacat`, `include` added to both bars, `@import "oalc.css"` added; cat renders and animates; left-click opens btop.
- **3** weather-radar `--newer` → upstream commit `c6882ea`, text route, placed after `custom/weather`; left-click opened the map panel centred and flush under the bar with the offline Natural Earth base map (no CARTO key error); middle-click checks.
- **4** collie `--before clock`, text route; panel opens under the glyph (anchor-to-cursor).
- **5** tooltips match; no bridge errors in the journal (only benign `PeerClosedError` per client disconnect).
- **6** `oalc host restart` and `systemctl kill` both recover; text modules go `oalc-down` then return. **Bug found + fixed:** `systemctl kill` (SIGTERM) left the host down under `Restart=on-failure` → changed the unit to `Restart=always` (commit `0116a1c`).
- **7** `oalc list` shows the three rows (commit, source, grade, route, module); `host status` running.
- **8** all three removed; `config` and `style.css` **byte-identical** to the baseline apart from the one-time include/import lines; `oalc list` empty.
- **9** `oalc host stop`; unit `disabled` (never auto-enabled).

Other findings:
- **Styling (addressed):** oalc's text modules were cramped against the user's own pill widgets by default. Added a stable `oalc` CSS class on all oalc modules + a small default padding in `oalc.css`, overridable via `.oalc` / `#custom-oalc-*` (commit `5312338`).
- **omacat jitter (not an oalc bug):** the pixel cat looks janky at rest; confirmed it looks the same on a native Omarchy install. It's the plugin's CPU-throttled 5-frame animation plus the inherent delivery jitter of the file-based pixel bridge. Event-driven frame push (design's post-v0.1 item) is the way to make the pixel route strictly cleaner; not pursued for v0.1.
- **Startup notifications (polish):** the vendored shell probes ~18 `omarchy-*` commands at boot that oalc doesn't shim, so `_fallback` fires once per command → a burst of "Not available outside Omarchy" notifications on first host start. Cosmetic; candidate for quiet-listing those probes.

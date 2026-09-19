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

(date, what passed, what didn't)

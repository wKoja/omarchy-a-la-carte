# Omarchy a la Carte: roadmap

> Superseded for v0.1 by `docs/superpowers/specs/2026-09-18-oalc-v0.1-design.md` and its plan.
> Kept for the spike results and later-phase ideas.

Goal: a regular Arch user (Hyprland, maybe Waybar/mako/hyprlock, no Omarchy) can
browse plugins.omarchy.org, pick a plugin, and run it, with a single CLI (`alc`)
doing the fetching, stripping, and installing.

Read [analysis/omarchy-plugin-system.md](analysis/omarchy-plugin-system.md) first. The key
finding: plugins are QML components that only run inside Omarchy's Quickshell host, so
alc has to **ship a host** and **strip + shim** each plugin. Stripping alone isn't enough.

```
plugins.omarchy.org catalog.json
          │  alc catalog update
          ▼
   alc inspect / prepare ──► fetch verified commit ─► validate ─► analyze (grade) ─► strip paths
          │  alc install (Phase 4)
          ▼
 ~/.config/alacarte/plugins/<id>/  ◄── loaded by ──  alc host (vendored omarchy shell, Phase 2)
                                                        │ PATH=shims/bin (Phase 3)
                                                        ▼
                                              omarchy-* shims → notify-send, xdg-terminal-exec, ...
```

Each phase gets its own detailed plan in `docs/superpowers/plans/` when it starts.

## Phase 1: CLI core (no host needed)

Plan: [2026-09-18-phase-1-cli-core.md](superpowers/plans/2026-09-18-phase-1-cli-core.md)

`alc catalog update | search | info | inspect | prepare`. Downloads the marketplace
catalog, fetches a plugin **pinned to its marketplace-verified commit**, validates the
manifest with Omarchy's rules, grades compatibility (green/yellow/red), rewrites
Omarchy paths, and stages the stripped copy. Python 3.12+, stdlib only, pytest via uv.

On the 60-plugin sample, the first 8 shims already put 32 plugins at green or yellow.

## Phase 2: the host

Start with a **half-day spike** (manual, no code in the repo). It answers the biggest
open question: does Omarchy's shell run cleanly on a non-Omarchy Hyprland session?

1. `sudo pacman -S quickshell`
2. Sparse-clone `omacom/omarchy@quattro` (`shell/`, `bin/`, `config/`) into a temp dir.
3. `OMARCHY_PATH=<tmp> qs -p <tmp>/shell` inside the running Hyprland session, next to Waybar.
4. Note what breaks or conflicts: lock, idle, notifications (vs mako), polkit agent, OSD,
   the built-in bar vs Waybar, and missing theme files.
5. Copy a Phase 1-staged green plugin (e.g. `io.github.dpulpeiro.collie`) into the plugins dir and enable it over IPC.

**Spike results (2026-09-18, quickshell 0.3.1, Hyprland 0.56.2, next to Waybar + mako + hypridle):**
- Omarchy's shell (`quattro@8675600`) **runs unmodified** on plain Arch. It started
  cleanly, and the log showed no errors.
- A `shell.json` with `disabledPlugins` kept lock, idle, notifications, polkit, OSD,
  nightlight, battery and background from loading, with no conflict with mako, hypridle or Waybar.
- `bar.position: "bottom"` puts the Omarchy bar below Waybar with no fight over space.
  A bar with only the chosen widgets works well as the "widget strip" from Phase 5.
- Community plugins ran **unmodified**: `io.github.dpulpeiro.collie` (bar widget + panel,
  opened over IPC) and `expose.window-overview` (full-screen overlay using Hyprland APIs).
- With no theme files, the shell falls back to built-in colors. Theming is polish, not a blocker.
- `rescanPlugins` is async. `setPluginEnabled` right after it returns `unknown`, so
  `alc install` must poll `listPlugins` first, as `omarchy-plugin-add` does.
- The spike isolated the shell by overriding `HOME`/`XDG_*`. That's **not** an option
  for real use, because every process a plugin launches would inherit the fake home.
  So the path patches below are still needed.

Then build it properly:
- `scripts/vendor-host`: copy `shell/` at a pinned commit into `host/omarchy-shell/`
  and record the sha and MIT notice in `host/VENDORED.md`.
- `host/patches/*.patch`, applied by the vendor script:
  plugins dir and `shell.json` move to `~/.config/alacarte/`, the theme path moves to
  `~/.local/state/alacarte/theme`, and a default `shell.json` keeps conflicting
  first-party plugins disabled (lock, idle, notifications, polkit, osd, nightlight).
- `alc host install | start | stop | status`, plus a systemd user unit
  `alacarte-shell.service` (bound to `graphical-session.target`) and an
  `exec-once` snippet for people who don't use systemd for their session.
- Risk: the host API changes often (Quattro is `4.0.0.alpha`). Pin it, and update on purpose.

## Phase 3: shims and theme

- `shims/bin/omarchy-*`: small bash scripts on a PATH only the host process sees.
  The first set matches `SHIMMED_COMMANDS` in `analyze.py`: `omarchy-shell` (IPC
  to the alc host), `omarchy-restart-shell`, `omarchy-notification-send` (`notify-send`),
  `omarchy-launch-{terminal,editor,browser,webapp,floating-terminal-with-presentation}`
  (`xdg-terminal-exec` / `$TERMINAL` / `$EDITOR` / `xdg-open`).
- Make `shims/bin/` the single source of truth: `SHIMMED_COMMANDS` is read from
  that dir, with a test that fails if they drift.
- Theme: `alc theme` writes `colors.toml` (+ `shell.toml`) from
  `~/.config/alacarte/theme.toml`, with sensible defaults. Optionally import from pywal
  (`~/.cache/wal/colors.json`).
- Next shims, chosen by data: add `alc stats`, which grades every catalog plugin
  and tallies unsupported commands. In the sample, the top ones were `omarchy-menu`,
  `omarchy-toggle-bar`, `omarchy-bar`, `omarchy-update-available`,
  `omarchy-capture-screenrecording` and `omarchy-brightness-display`. Some commands
  can never be shimmed because they drive Omarchy's own theme/update system
  (`omarchy-theme-set`, `omarchy-update`, `omarchy-font-set`). Mark those as
  "unsupported by design" so the report can say so.

## Phase 4: install lifecycle

- `alc install <id>`: prepare, refuse red grades unless `--force`, show the
  unsandboxed-code warning with verification status, move staged → plugins dir,
  `rescanPlugins`, then enable (bar widgets go into the chosen section).
- `alc list`, `alc remove`, `alc enable/disable`.
- `alc update [<id>]`: refresh the catalog, and if `listingValidatedCommit` moved,
  fetch it, **show the diff** against the installed commit (from `.alacarte.json`),
  re-strip and swap.
- Native or manual-setup plugins: never run install scripts. Print the README's
  install section and the detected native files.

## Phase 5: the bar question

**Update: bar widgets can live inside Waybar.** See
[analysis/waybar-embedding.md](analysis/waybar-embedding.md). Omarchy's bar runs as an
invisible, click-through "ghost" that still renders. A bridge sends each widget's text
to a Waybar `custom` module (about 46% of widgets) or its pixels to a Waybar `cffi`
module (the rest). Clicks go back to the widget, and its panel opens from the ghost bar.
The prototype worked with the Omarchy clock (calendar panel included), workspaces, and collie.
Planned work: a push-based text bridge (`SocketServer` + `alc bridge watch`), then
`alc waybar add <id>`, then the CFFI pixel module.

Earlier options, now fallbacks:
- **Host bar as a Waybar replacement** (`alc bar on`), using Omarchy's own bar. Most compatible.
- **Widget strip**: a small alc-owned layer surface that hosts only the chosen widgets
  and sits next to Waybar. Less intrusive, but more code.
Full-bar plugins (`kind: bar`) only make sense with the first option.

## Phase 6: packaging

- AUR `PKGBUILD` (`omarchy-a-la-carte`; depends `quickshell git python`).
- GitHub Actions: pytest, shellcheck on `shims/`, and a weekly job that runs
  `scripts/update-omarchy-commands` and opens a PR when the list changes.

## Stretch

Sway/niri: shim `Quickshell.Hyprland` usage, or grade Hyprland-only plugins
separately (about half of the sample uses Hyprland APIs).

## Open decisions

| decision | default in this plan | why |
|---|---|---|
| License | MIT | matches Omarchy; required notice kept for vendored code |
| CLI / dir name | `alc` / `alacarte` | short; can't be confused with a real `~/.config/omarchy` |
| Unverified plugins | allowed, with a warning | the marketplace's "verified" is only a static scan anyway |
| Bar approach | widgets inside Waybar via a ghost bar and bridge; a visible host bar is the fallback | prototype worked; see analysis/waybar-embedding.md |

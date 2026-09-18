# Omarchy's plugin system: analysis

Research date: 2026-09-18.
Sources:
- Marketplace repo `omacom/omarchy-plugin-marketplace` @ `433aeac`
- Omarchy repo `omacom/omarchy`, branch `quattro` @ `8675600` (version `4.0.0.alpha`)
- 60 community plugin repos, shallow-cloned and statically scanned (30 bar widgets, 10 overlays, 10 services, 6 panels, 4 full bars; half chosen by stars, half at random)

## 1. What an "Omarchy plugin" actually is

Omarchy 4 ("Quattro") replaced Waybar, Walker menus, mako, hyprlock and friends with one
long-running [Quickshell](https://quickshell.org/) process, `omarchy-shell`
(`$OMARCHY_PATH/shell/shell.qml`, started by Hyprland autostart). Everything visible,
including the built-in bar, lock screen, notifications, OSD, polkit agent and menu, is a
plugin loaded into that process.

A plugin is a git repo with a `manifest.json` at its root plus QML/JS files:

```json
{
  "schemaVersion": 1,
  "id": "io.github.you.custom-clock",
  "name": "Custom Clock",
  "version": "1.0.0",
  "kinds": ["bar-widget"],
  "entryPoints": { "barWidget": "BarWidget.qml" },
  "barWidget": { "displayName": "Custom Clock", "defaultSection": "center",
                 "allowMultiple": false, "defaults": {}, "schema": [] },
  "keepLoaded": false
}
```

| kind | entryPoints key | loaded | purpose |
|---|---|---|---|
| `bar-widget` | `barWidget` | when placed in bar layout | item inside the active bar |
| `panel` | `panel` | on summon | floating surface |
| `overlay` | `overlay` | on summon | fullscreen surface |
| `menu` | `menu` | on summon | summoned menu |
| `service` | `service` | at start | headless singleton |
| `bar` | `bar` | when `bar.id` selects it | replaces the whole bar |

Validation rules (`bin/omarchy-plugin-validate`, mirroring `shell/services/PluginRegistry.qml`):
`schemaVersion` must be the number 1; `id`, `name`, `version`, `kinds`, `entryPoints`
are required; `id` matches `^[A-Za-z0-9][A-Za-z0-9._-]*$`, has no `..`, and is not
`omarchy.*`; `kinds` is a non-empty array; each entry point is a relative path without
`..` that exists; each kind has its entry point; `barWidget.defaultSection` is
left/center/right; no symlinks anywhere outside `.git`.

### Install and runtime flow on Omarchy

1. `omarchy plugin add <git-url>` checks the URL, clones into a staging dir, validates,
   and moves it to `~/.config/omarchy/plugins/<id>/`. It never runs plugin code, hooks or sudo.
2. `omarchy-shell shell rescanPlugins` (IPC via `qs ipc -p $OMARCHY_PATH/shell call ...`).
3. `omarchy plugin enable <id>` writes the id into `~/.config/omarchy/shell.json`
   (bar widgets go into `bar.layout.<section>`, everything else into `plugins[]`).
   "Enabled" means "present in shell.json".
4. Saving any file under `~/.config/omarchy/plugins/` hot-reloads it.
5. `omarchy plugin update` does a fast-forward pull of **mutable upstream HEAD**. The
   marketplace verifies a specific commit (`listingValidatedCommit`) but the installer
   does not pin to it.

### Host contract: what plugins get from the shell

- QML modules `qs.Commons` (singletons `Style`, `Color`, `Util`, `Border`) and `qs.Ui`
  (~35 components: `BarWidget`, `WidgetButton`, `Panel`, `KeyboardPanel`,
  `PanelKeyCatcher`, `BarIconButton`, `BorderSurface`, `PanelSectionHeader`, ...).
- Injected properties on entry points: `omarchyPath`, `shell`, `manifest`,
  `pluginRegistry`, `barWidgetRegistry`. Third-party plugins get capability-scoped facades.
- Theme: `Color` reads `~/.local/state/omarchy/current/theme/colors.toml` and
  `theme/shell.toml`, plus user overrides in `~/.config/omarchy/shell.toml`.
- IPC: a single `shell` target (`ping`, `summon`, `hide`, `toggle`, `call`,
  `rescanPlugins`, `reloadConfig`, `setPluginEnabled`, `listPlugins`), plus any
  `IpcHandler` targets that plugins register.
- A shared Quickshell scene: no sandbox. Plugins run with full user permissions.

## 2. The marketplace (plugins.omarchy.org)

A static GitHub Pages site. Its data lives in the repo:

- `registry.json`: submitted source repos, retired ids, migrations, built-in sources
  (the `shell/plugins` dir of `omacom/omarchy@quattro`).
- `site/catalog.json`: the generated catalog, ~470 KB. This is the file we consume:
  `https://raw.githubusercontent.com/omacom/omarchy-plugin-marketplace/main/site/catalog.json`

Catalog numbers on 2026-09-18: **3,541 entries** (3,505 community, 36 built-in).

| field | distribution |
|---|---|
| `kind` | Bar widget 3022, Overlay 215, Service 184, Panel 84, Bar 23, Plugin 9, Suite 2, mixed 2 |
| `status` | Available 2998, Manual setup 480, Built in 36, Status unknown 21, Compatibility failed 6 |
| `installAvailable` | true 3017, false 488 |
| `verificationStatus` | verified 2511, unverified 994 |
| `repositoryLayout` | root-plugin 3500, monorepo 3, suite 2 |
| top tags | bar 2578, quickshell 2467, system 913, hyprland 688, media 430 |

Useful per-entry fields: `id`, `name`, `description`, `kind`, `status`, `repo`,
`installAvailable`, `installCommand`, `installNote`, `listingValidatedCommit`,
`upstreamObservedCommit`, `verificationStatus`, `tags`, `category`, `stars`, `license`.

"Verified" means the marketplace's automated static baseline passed on that exact
commit. It is not a security audit.

## 3. How coupled are plugins to Omarchy? (60-plugin sample)

| signal | plugins (of 60) |
|---|---|
| import `qs.Commons` and/or `qs.Ui` | **55** |
| call at least one `omarchy-*` command | **50** |
| read Omarchy paths (`~/.config/omarchy`, `current/theme`, `OMARCHY_PATH`) | 33 |
| use `Quickshell.Hyprland` or `hyprctl` | 32 |
| ship native code (Rust/Python/C/C++/TS) next to the QML | 22 |
| pure Quickshell, no Omarchy imports, commands or paths | **1** |

Most-called commands (by number of plugins): `omarchy-shell` 32, `omarchy-menu` 11,
`omarchy-launch-floating-terminal-with-presentation` 7, `omarchy-notification-send` 6,
`omarchy-theme-bg-set`, `omarchy-font-set`, `omarchy-toggle-bar`, `omarchy-bar` 4 each,
followed by a long tail (`omarchy-launch-editor`, `-webapp`, `-terminal`,
`omarchy-restart-shell`, `omarchy-update`, `omarchy-theme-set`, ...).

Graded with the Phase 1 analyzer (matching against Omarchy's real `bin/` list of 458
commands, with the first 8 shims planned): **22 green, 10 yellow, 28 red**. The
most common unsupported commands were `omarchy-theme-set` (5 plugins), then
`omarchy-theme-bg-set`, `omarchy-bar`, `omarchy-font-set`, `omarchy-menu`,
`omarchy-toggle-bar`, `omarchy-update` and `omarchy-update-available` (4 each).

Most-used host components: `BarWidget` 24, `BorderSurface` 26, `BarIconButton` 23,
`KeyboardPanel` 22, `Panel` 19, `PanelKeyCatcher` 19, `PanelSeparator` 19,
`PanelSectionHeader` 16, `PanelActionButton` 14, `WidgetButton` 13.

## 4. What this means for Omarchy a la Carte

**You can't strip the Omarchy parts out of a plugin and get a standalone program.**
The QML is written against components (`BarWidget`, `Panel`, `Style`) that only exist
inside `omarchy-shell`, and it assumes a running host that loads, places and summons it.
Removing those leaves close to nothing.

So the project has to do two jobs:

1. **Provide the host.** Ship a trimmed copy of Omarchy's `shell/` directory (MIT
   licensed, so redistribution with the copyright notice is fine) that runs as its own
   Quickshell instance on a plain Arch + Hyprland system. This is the `alc` host.
   - It uses its own dirs (`~/.config/alacarte/`, `~/.local/state/alacarte/`), so it
     never collides with a real Omarchy install.
   - First-party desktop plugins that duplicate what the user already runs (lock,
     idle, notifications, polkit, OSD, the bar) are **off by default**, so the host
     can sit next to Waybar/mako/hyprlock.
   - It gets a theme file generated from a small user palette instead of Omarchy's
     theme system.
2. **Strip and shim each plugin.** At install time, `alc`:
   - fetches the repo **pinned to the marketplace-verified commit** (safer than Omarchy's HEAD clone),
   - validates the manifest with Omarchy's rules,
   - rewrites Omarchy paths to `alc` paths (`~/.config/omarchy/...`,
     `~/.local/state/omarchy/current/theme`, `$OMARCHY_PATH`),
   - drops Omarchy-only manifest keys (`omarchy.clonedFrom`),
   - produces a **compatibility report**: which `omarchy-*` commands it calls and
     whether `alc` ships a shim for each, whether it needs Hyprland, whether it has
     native parts or manual setup.
   - `omarchy-*` commands are satisfied by shim scripts on a PATH that only the host
     process sees (for example `omarchy-notification-send` calls `notify-send`,
     `omarchy-launch-terminal` calls `xdg-terminal-exec` or `$TERMINAL`, and
     `omarchy-shell` routes IPC to the `alc` host). Rewriting command strings inside
     QML is fragile because many are built dynamically, so a shim PATH is the
     reliable approach. Commands with no shim are listed in the report as unsupported.

### Constraints and risks

- **Bar widgets need a bar** (85% of the catalog). Users either run the host's bar
  (ported `omarchy.bar`) instead of or next to Waybar, or they're limited to
  overlays, panels and services. Putting QML widgets inside Waybar isn't feasible.
  A later phase could add a small "widget strip" layer surface.
- **Hyprland.** The host's `Style`, `PopupCard` and bar use Hyprland APIs, as do about
  half of the plugins. Target Hyprland first. Sway and niri support would be a stretch
  goal and would need shims for `Quickshell.Hyprland`.
- **Upstream churn.** Quattro is at `4.0.0.alpha` and the host API is still moving.
  The vendored shell must be pinned to a commit and updated on purpose, and the
  compatibility checks must record which host version a plugin was tested against.
- **Native parts and manual setup** (480 catalog entries marked "Manual setup").
  `alc` does not run install scripts automatically. It surfaces the README's install
  section and asks the user to do it, as Omarchy does.
- **Security.** Same trust model as Omarchy: unsandboxed code. `alc` improves on it by
  pinning to the verified commit, showing verification status, and showing a diff on update.
- **Quickshell** is in `extra` (0.3.1), so the only system dependency is `pacman -S quickshell`.

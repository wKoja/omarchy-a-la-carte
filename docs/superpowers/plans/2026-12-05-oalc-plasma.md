# oalc on KDE Plasma Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** oalc detects whether it runs on Hyprland or KDE Plasma and, on Plasma, shows bar widgets as Plasma panel widgets just left of the system tray, with panels, popups and overlays working under KWin.

**Architecture:** A per-desktop seam (`Desktop` protocol) sits between `Installer`/CLI and the bar. `HyprlandDesktop` is today's Waybar code, moved and otherwise unchanged. `PlasmaDesktop` drives plasmashell's scripting API over D-Bus. On Plasma, the widget is a Plasma applet package (`oalc.widget`) backed by a compiled QML module (`oalc.plasma`). That module talks to the existing bridge socket and reads the existing PNG frames, the way the Waybar CFFI module does. A fourth host patch makes Omarchy's overlays, popups and focused-screen lookup work under KWin.

**Tech Stack:** Python 3 stdlib + pytest (`uv run pytest`); C++17 / Qt 6.12 (QtQuick, QtNetwork, QtTest) with CMake `qt_add_qml_module`; Plasma 6 applet QML; Quickshell QML patches; bash; PKGBUILD.

**Spec:** `docs/superpowers/specs/2026-12-05-kde-plasma-support-design.md`

## Global Constraints

- **Arch only, Plasma 6 Wayland.** Test laptop: Plasma 6.8.3, Qt 6.12.1, `eDP-1` 1920×1080 at scale 1, one bottom floating 44 px panel.
- **No change to the Hyprland experience.** Same commands, flags, output and files. Existing tests stay green; only their fixture construction and imports may change.
- **Python is stdlib-only at runtime.** Match existing style: `@dataclass` services with an injectable `run`/`sleep`/`now`, one `*Error` per module, CLI errors caught in `cli.ERRORS`.
- **Names:** desktop ids `hyprland`, `plasma`; Plasma applet package id `oalc.widget`; QML module URI `oalc.plasma`, installed at `/usr/lib/qt6/qml/oalc/plasma/` as the single library `liboalcplasma.so`; applet package at `/usr/share/plasma/plasmoids/oalc.widget/`; env `OALC_DESKTOP`. Never the prototype's `alc`/`alacarte` names.
- **On Plasma, placement is fixed:** just left of `org.kde.plasma.systemtray`, in the horizontal panel that holds it. `--after`, `--before`, `--replace`, `--bar` and `--no-place` are refused.
- **Patches, not edits:** host changes go in `host/patches/04-plasma.patch`. Plasma-only QML is gated on `Quickshell.env("OALC_DESKTOP") === "plasma"`.
- **`make`, `make install`, `make uninstall` and `make check` are unchanged.** The Plasma parts use the new `plasma`, `install-plasma`, `uninstall-plasma` and `check-plasma` targets.
- **The test laptop** is reached as `$LAPTOP`, an SSH command kept in the maintainer's local notes and never written into the repo. Its `sudo` password comes from the user in chat and is passed only on stdin (`sudo -S`), never written to a file. Before any step she would see on her screen (placing or removing widgets, restarting plasmashell, opening panels or overlays), tell the user and wait for a go-ahead.
- **Commits:** CLAUDE.md says to commit only when asked. At the start of execution, ask the user once whether to commit per task on branch `oalc-plasma`. If the answer is no, skip every Commit step. Author `wKoja`; no AI-attribution trailers.

## Review Focus

1. **plasmashell not running or unreachable** (logged in on a TTY, or plasmashell crashed). `oalc install` and `oalc remove` must fail with one clear line, not a traceback, and change nothing. Pinned in Task 7 (`test_evaluate_unreachable_is_plasma_error`) and Task 8 (`test_place_with_plasmashell_down_changes_nothing`).
2. **The user dragged the widget into another panel, or added a second one by hand.** `remove` must take out every `oalc.widget` whose `pluginId` matches, in every panel. Reinstall must not move any of them. Pinned in Task 8 (`test_remove_sweeps_every_panel`, `test_reinstall_keeps_position`).
3. **Reboot with the host enabled.** `host.env` is gone, so `ExecStartPre` must rebuild it with the right `OALC_DESKTOP`. If the unit's environment lacks the desktop variables, it must fall back to the last desktop recorded. Pinned in Task 9 (`test_sync_falls_back_to_remembered_desktop`), checked on Hyprland in Task 9 Step 6, and checked on Plasma in Task 14 (check 8).
4. **A plugin installed under one desktop, removed under the other.** `remove` must refuse with a message naming the right desktop, and `update` must skip that plugin. It must never edit the wrong bar's config. Pinned in Task 6 (`test_remove_refuses_other_desktop`, `test_update_skips_other_desktop`).
5. **Host down or restarting while the Plasma widget is on the panel.** The widget must dim, never block plasmashell, and come back once the host is up. Pinned in Task 11 (`tst_bridge::reconnectsAfterServerRestart`) and checked on the laptop in Task 14 (check 7).

---

## Phase A — Spikes on the laptop

These tasks are throwaway checks. They produce no product code. Each one writes its findings into the spec section it names, and later tasks read those findings. Work in `~/oalc-spike/` on the laptop, and remove whatever you added to her panel before the task ends.

### Task 1: Prepare the laptop, then run S1 (ghost host on KWin) and S3 (floating panel)

**Files:**
- Modify: `docs/superpowers/specs/2026-12-05-kde-plasma-support-design.md` (record results under "Spikes before building" S1 and S3; set the floating gap in section 4)

- [ ] **Step 1: Install the missing packages** (ask the user for the sudo password first)

Run: `$LAPTOP 'sudo -S pacman -S --needed --noconfirm quickshell cmake jq ttf-nerd-fonts-symbols' <<<"$PW"`
Expected: exits 0. `$LAPTOP 'qs --version; cmake --version | head -1'` prints both versions.

- [ ] **Step 2: Copy the repo over and build the host there**

Run: `rsync -a --delete --exclude build --exclude .venv --exclude '__pycache__' ./ <laptop>:oalc-src/` then `$LAPTOP 'cd oalc-src && scripts/build-host ~/oalc-spike/host'`
Expected: `build-host: built /home/<user>/oalc-spike/host`.

- [ ] **Step 3: Run the ghost host with one pixel and one text built-in widget**

Write `~/oalc-spike/config/shell.json`: the host defaults with `"bar": {"position": "bottom", "transparent": true, "layout": {"right": [{"id": "omarchy.clock", "oalcRender": "text", "oalcScale": 1}, {"id": "omarchy.audio", "oalcRender": "pixel", "oalcScale": 1}, {"id": "omarchy.tray", "oalcRender": "pixel", "oalcScale": 1}]}}`. These are built-ins at the pin: `omarchy.clock` has a panel, and `omarchy.tray`'s item menus are PopupCards. Write `~/oalc-spike/config/shell.toml` with `[bar]\nsize-horizontal = 44`. Start the host in her session:
`$LAPTOP 'systemd-run --user --unit oalc-spike -E OALC_GHOST=1 -E OALC_DESKTOP=plasma -E OALC_CONFIG_DIR=$HOME/oalc-spike/config -E OALC_STATE_DIR=$HOME/oalc-spike/state -E OALC_RUNTIME_DIR=$XDG_RUNTIME_DIR/oalc-spike -E PATH=$HOME/oalc-src/host/shims:/usr/bin qs -p $HOME/oalc-spike/host/shell'`

- [ ] **Step 4: Check that frames and text keep flowing (S1)**

Run, twice 5 s apart: `$LAPTOP 'stat -c %Y $XDG_RUNTIME_DIR/oalc-spike/*.png; printf "%s\n" "{\"op\":\"watch\",\"id\":\"omarchy.clock\"}" | timeout 2 socat - UNIX-CONNECT:$XDG_RUNTIME_DIR/oalc-spike/bridge.sock'`
Expected: the PNG mtime advances and the watch prints a state line with non-empty `text`. (Use `python3 -c` with `socket` if `socat` is absent; don't install it.)
If the mtime stops advancing, put `WlrLayershell.layer` on `WlrLayer.Bottom` in the built `Bar.qml` (then `Top`), restart the unit, and re-check. Record the first layer that keeps frames flowing, and whether `journalctl --user -u oalc-spike` shows Hyprland-module warnings.

- [ ] **Step 5: Check where a panel opens over the floating panel (S3)** (heads-up: a panel opens on her screen)

Run `$LAPTOP 'qs ipc -p $HOME/oalc-spike/host/shell call oalc.bridge click omarchy.clock left'`. Then take a screenshot with `$LAPTOP 'spectacle -b -n -f -o /tmp/oalc-s3.png'`, copy it back with `scp`, and Read it.
Expected: the panel's bottom edge sits at or above the floating panel's top edge. Change `size-horizontal` until it sits flush, restart the unit, and repeat. Record `size − 44` as `FLOATING_GAP`, and the exact pixel row of the panel's top edge from the screenshot. Repeat once with the panel set to not float (Edit Mode → Floating off). Expected then: `size-horizontal = 44` is flush. Set floating back on afterwards.

- [ ] **Step 6: Check that popups and overlays fail as the spec predicts**

Open an `omarchy.tray` item's menu (a PopupCard) with a bridge click on `omarchy.tray`, then click elsewhere on the desktop. Summon a built-in overlay with `qs ipc … call shell summon <overlay-id> '{}'`. Record whether the popup stays open and whether the overlay never appears. Task 12 fixes both.

- [ ] **Step 7: Clean up and record the results**

Run: `$LAPTOP 'systemctl --user stop oalc-spike; rm -rf $XDG_RUNTIME_DIR/oalc-spike'`. Then, in the spec:
- Under S1, write the working layer and any warnings.
- Under S3, write `FLOATING_GAP`, and whether non-floating panels need no gap.
- In section 4, replace "plus that gap" with the measured number.

- [ ] **Step 8: Commit**

```bash
git add docs/superpowers/specs/2026-12-05-kde-plasma-support-design.md
git commit -m "docs: record S1/S3 spike results for Plasma"
```

### Task 2: S2 — plasmashell scripting (heads-up: changes her panel)

**Files:**
- Modify: the spec, section 3, under a new heading "Verified scripting calls"

- [ ] **Step 1: Back up her panel layout**

Run: `$LAPTOP 'cp ~/.config/plasma-org.kde.plasma.desktop-appletsrc ~/oalc-spike/appletsrc.before'`

- [ ] **Step 2: Find the calls that add, configure, reorder and remove an applet live**

Use a stock applet as the stand-in, `org.kde.plasma.icon`, because `oalc.widget` doesn't exist yet. Every call goes through `busctl --user --json=short call org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell evaluateScript s '<js>'`. Find working JS for each of these:
- (a) Add the stand-in to the tray panel and print its `id`. Try `panelById(id).addWidget("org.kde.plasma.icon")`.
- (b) Write and read back config keys: `w.currentConfigGroup = ["General"]; w.writeConfig("pluginId", "spike.test"); w.readConfig("pluginId")`.
- (c) Put it immediately before the tray without a restart. Try in order: set `w.index`; rewrite the panel's `General/AppletOrder` and call `p.reloadConfig()`. If neither shows on screen, rewrite `AppletOrder` and run `systemctl --user restart plasma-plasmashell`. That is the fallback the user approved.
- (d) Find applets by `readConfig("pluginId")` across all `panels()`.
- (e) Remove it with `w.remove()`, and check it is gone both on screen and from `appletsrc`.
- (f) Find out what an `evaluateScript` JS error looks like through `busctl`: exit code, plus whether the message is on stderr or in the reply.

Check each change with a screenshot (`spectacle -b -n -f`, copied back and Read).

- [ ] **Step 3: Restore**

Remove anything left behind. If the panel order differs from `AppletOrder=3;4;25;5;6;7;18;19;29`, restore `appletsrc.before` and restart plasmashell (heads-up).

- [ ] **Step 4: Record the verified calls in the spec**

Write the exact JS for (a)–(f) into section 3. For (c), state whether the move takes effect live, or only after the plasmashell restart. Task 7 copies these strings.

- [ ] **Step 5: Commit**

```bash
git add docs/superpowers/specs/2026-12-05-kde-plasma-support-design.md
git commit -m "docs: record verified plasmashell scripting calls (S2)"
```

### Task 3: S4 — a compiled QML module loads in a Plasma applet

**Files:**
- Create: `~/oalc-spike/s4/` on the laptop only (throwaway: a minimal `qt_add_qml_module` with one `QObject` that opens a `QLocalSocket`, plus a minimal applet package)
- Modify: the spec, under S4

- [ ] **Step 1: Build and install the module, then check plasmashell loads it** (sudo, then a heads-up because a widget appears)

Build the minimal module with URI `oalc.spike` and install it to `/usr/lib/qt6/qml/oalc/spike/`. Install the applet package `oalc.spike` to `~/.local/share/plasma/plasmoids/` with `kpackagetool6 -t Plasma/Applet -i`. Add it to the panel with the call verified in Task 2 (a). The applet's QML shows: the module's `hello()` string; its `QLocalSocket` state after connecting to a throwaway `socat UNIX-LISTEN:` socket; `Screen.name`; and `mapToGlobal(width/2, 0).x - Screen.virtualX`.
Expected: the label shows the hello string, `ConnectedState`, `eDP-1`, and an x that matches the applet's on-screen centre in a screenshot (within ±2 px). `journalctl --user -u plasma-plasmashell` shows no warnings for `oalc.spike`.

- [ ] **Step 2: Check that a replaced `.so` shows as `(deleted)` in plasmashell's maps**

Reinstall the module with one byte changed, then run `$LAPTOP 'grep "oalc/spike" /proc/$(pidof plasmashell)/maps'`.
Expected: the path is followed by `(deleted)`. Task 8's staleness check relies on this.

- [ ] **Step 3: Remove everything and record the results**

Remove the applet, the applet package and `/usr/lib/qt6/qml/oalc/spike`. Write the results into S4, including whether `mapToGlobal` was accurate.

- [ ] **Step 4: Commit**

```bash
git add docs/superpowers/specs/2026-12-05-kde-plasma-support-design.md
git commit -m "docs: record S4 spike results (QML module in a Plasma applet)"
```

---

## Phase B — Python: the desktop seam

### Task 4: Desktop detection, `Geometry`, and new paths

**Files:**
- Create: `src/oalc/desktop.py`
- Modify: `src/oalc/paths.py` (three properties)
- Test: `tests/test_desktop.py`, `tests/test_paths.py`

**Interfaces:**
- Produces:
  - `DESKTOPS = ("hyprland", "plasma")`
  - `LABELS = {"hyprland": "Hyprland", "plasma": "KDE Plasma"}`
  - `class DesktopError(Exception)`
  - `detect(env: Mapping[str, str]) -> str`
  - `remember(paths: Paths, name: str) -> None`
  - `remembered(paths: Paths) -> str | None`
  - `@dataclass(frozen=True) class Geometry: position: str; size: int`
  - `class Desktop(Protocol)` with:
    - `name: str`
    - `default_terminal: str`
    - `check_options(opts) -> None`
    - `preflight() -> None`
    - `geometry(live: bool) -> Geometry | None`
    - `place(plugin_id: str, route: str, scale: int, section: str, opts, record: dict) -> None`
    - `unplace(plugin_id: str, record: dict) -> None`

    Annotate `opts` as `"InstallOptions"`, imported under `TYPE_CHECKING`.
  - `Paths` gains:
    - `desktop_file` → `state/"desktop"`
    - `plasma_geometry_file` → `state/"plasma-panel.json"`
    - `plasma_appletsrc` → `config.parent/"plasma-org.kde.plasma.desktop-appletsrc"`

- [ ] **Step 1: Write the failing tests**

```python
def test_override_wins():
    assert detect({"OALC_DESKTOP": "plasma", "HYPRLAND_INSTANCE_SIGNATURE": "x"}) == "plasma"

def test_bad_override_is_an_error():
    with pytest.raises(DesktopError, match="OALC_DESKTOP"):
        detect({"OALC_DESKTOP": "gnome"})

def test_hyprland():
    assert detect({"HYPRLAND_INSTANCE_SIGNATURE": "abc", "XDG_CURRENT_DESKTOP": "Hyprland"}) == "hyprland"

@pytest.mark.parametrize("env", [
    {"XDG_CURRENT_DESKTOP": "KDE", "WAYLAND_DISPLAY": "wayland-1"},
    {"XDG_CURRENT_DESKTOP": "KDE", "XDG_SESSION_TYPE": "wayland"},
])
def test_plasma_wayland(env):
    assert detect(env) == "plasma"

def test_plasma_x11_is_unsupported():
    with pytest.raises(DesktopError, match="Wayland"):
        detect({"XDG_CURRENT_DESKTOP": "KDE", "XDG_SESSION_TYPE": "x11"})

def test_unknown_names_what_it_saw():
    with pytest.raises(DesktopError, match="GNOME"):
        detect({"XDG_CURRENT_DESKTOP": "GNOME", "WAYLAND_DISPLAY": "wayland-0"})

def test_remember_roundtrip(tmp_path):
    paths = Paths.from_env({"HOME": str(tmp_path)})
    assert remembered(paths) is None
    remember(paths, "plasma")
    assert remembered(paths) == "plasma"
    paths.desktop_file.write_text("bogus\n")
    assert remembered(paths) is None
```
In `tests/test_paths.py`, assert the three new paths for `HOME=/h`:
- `/h/.local/state/oalc/desktop`
- `/h/.local/state/oalc/plasma-panel.json`
- `/h/.config/plasma-org.kde.plasma.desktop-appletsrc`

- [ ] **Step 2: Run them and watch them fail**

Run: `uv run pytest tests/test_desktop.py tests/test_paths.py -q`
Expected: FAIL (`ModuleNotFoundError: oalc.desktop`, `AttributeError: desktop_file`).

- [ ] **Step 3: Implement `src/oalc/desktop.py` and the `Paths` properties**

- Detection order: `OALC_DESKTOP`, which must be in `DESKTOPS`; then `HYPRLAND_INSTANCE_SIGNATURE`; then `KDE` in `XDG_CURRENT_DESKTOP` split on `:`. The Plasma case also needs `WAYLAND_DISPLAY` set, or `XDG_SESSION_TYPE == "wayland"`.
- The X11 error says "KDE Plasma on X11 isn't supported; log in to a Plasma (Wayland) session".
- The unknown-desktop error reads `f"oalc supports Hyprland and KDE Plasma (Wayland); this session is {seen}. Set OALC_DESKTOP=hyprland or plasma to override"`. `seen` is `XDG_CURRENT_DESKTOP`, or `"unknown"` when it is unset.
- `remembered` returns the file's stripped text only when it is in `DESKTOPS`.
- Add `DesktopError` to `cli.ERRORS`.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/oalc/desktop.py src/oalc/paths.py src/oalc/cli.py tests/test_desktop.py tests/test_paths.py
git commit -m "feat: detect the desktop (Hyprland or KDE Plasma)"
```

### Task 5: `HyprlandDesktop` — move the Waybar code behind the seam

**Files:**
- Create: `src/oalc/hyprland.py`
- Modify: `src/oalc/installer.py` (`Installer.waybar` → `Installer.desktop`; drop `_bar_height`, `_add_to_waybar` and `_remove_from_waybar`, which move)
- Modify: `src/oalc/layout.py` (add `set_position`)
- Test: `tests/test_installer.py` (fixture only), `tests/test_layout.py`, `tests/test_hyprland.py`

**Interfaces:**
- Consumes: `Desktop`, `Geometry` (Task 4).
- Produces:
  - `HyprlandDesktop(paths: Paths, install: Install, settings: Settings, waybar: Waybar, out: TextIO)`, with `name = "hyprland"` and `default_terminal = "xdg-terminal-exec"`.
  - `layout.set_position(config: dict, position: str) -> None`.
  - `Installer(paths, install, settings, host, desktop, out=…, confirm=…, diff=…, schemes=…)`. The 5th field is now `desktop: Desktop`.

- [ ] **Step 1: Write the failing tests**

`tests/test_layout.py`:
```python
def test_set_position():
    config = {"bar": {"position": "top"}}
    layout.set_position(config, "bottom")
    assert config["bar"]["position"] == "bottom"
```
`tests/test_hyprland.py`:
```python
def test_geometry_saved_height(tmp_path):
    d = make(tmp_path, Settings(waybar_height=40))
    assert d.geometry(live=False) == Geometry("top", 40)

def test_geometry_unsaved_not_live_is_none(tmp_path):
    assert make(tmp_path, Settings()).geometry(live=False) is None

def test_check_options_allows_everything(tmp_path):
    make(tmp_path, Settings()).check_options(InstallOptions(placement=Placement("after", "clock"), bar="DP-2", no_place=True))
```
`make(tmp_path, settings)` builds `HyprlandDesktop` with a `Waybar` on `tmp_path`, as the installer fixture does. In `tests/test_installer.py`, change only the `world` fixture to pass `HyprlandDesktop(paths, install, settings, waybar, out)` where it passed `waybar`. Keep `settings = Settings(waybar_height=40)` as one object shared by both.

- [ ] **Step 2: Run them and watch them fail**

Run: `uv run pytest tests/test_layout.py tests/test_hyprland.py tests/test_installer.py -q`
Expected: FAIL (`ModuleNotFoundError: oalc.hyprland`).

- [ ] **Step 3: Move the code**

`HyprlandDesktop` gets:
- `geometry(live)`: `Installer._bar_height`'s detect-save-say logic, verbatim and with the same message, when `live` and no height is saved. Return `Geometry("top", height)`, or `None` when nothing is saved and `live` is false.
- `place`: today's `_add_to_waybar`, verbatim.
- `unplace(plugin_id, record)`: `_remove_from_waybar` when `record.get("module")`, then the `drop_modules_for` safety net and reload from `remove_plugin`.
- `check_options` and `preflight`: no-ops.

In `Installer._activate`:
- `geometry = self.desktop.geometry(live=True)`. If it is `None`, raise `InstallError("can't tell the bar's height")`.
- Call `layout.set_position(config, geometry.position)` before adding the widget.
- Call `write_shell_toml(..., geometry.size)`.
- Call `self.desktop.place(...)` where `_add_to_waybar` was.

In `remove_plugin`, `self.desktop.unplace(plugin_id, record or {})` replaces the two Waybar blocks. In `cli.App`, `installer` passes `HyprlandDesktop(self.paths, self.install, self.settings, self.waybar, self.out)` for now; Task 9 replaces that.

- [ ] **Step 4: Run the whole suite**

Run: `uv run pytest -q`
Expected: all pass, with no test edits other than the fixture line and imports.

- [ ] **Step 5: Commit**

```bash
git add src/oalc/hyprland.py src/oalc/installer.py src/oalc/layout.py src/oalc/cli.py tests/
git commit -m "refactor: move Waybar placement behind a per-desktop seam"
```

### Task 6: The installer records the desktop and refuses cross-desktop removes and updates

**Files:**
- Modify: `src/oalc/installer.py`
- Test: `tests/test_installer.py`

**Interfaces:**
- Consumes: `LABELS` (Task 4), `Installer.desktop` (Task 5).
- Produces: `installed.json` records carry `"desktop": "<name>"` only when the name isn't `"hyprland"`.

- [ ] **Step 1: Write the failing tests**

Use a `FakeDesktop` with `name="plasma"`, `geometry → Geometry("bottom", 52)`, and `place` that sets `record["module"] = "plasma/2/31"`; its other methods record calls.
```python
def test_plasma_install_records_desktop_and_bottom_bar(world_plasma):
    install_text_widget(world_plasma)
    p = world_plasma.paths
    assert read(p.installed_file)["acme.weather"]["desktop"] == "plasma"
    assert read(p.shell_json)["bar"]["position"] == "bottom"
    assert "size-horizontal = 52" in p.shell_toml.read_text()

def test_hyprland_record_has_no_desktop_key(world):   # anti-goal: same files
    install_text_widget(world)
    assert "desktop" not in read(world.paths.installed_file)["acme.weather"]

def test_remove_refuses_other_desktop(world_plasma):
    write_record(world_plasma, "acme.weather", {"commit": "a" * 40, "module": "custom/oalc-weather", "placement": None})
    with pytest.raises(InstallError, match="installed under Hyprland; run oalc remove there"):
        world_plasma.installer.remove_plugin("acme.weather")
    assert world_plasma.desktop.calls == []

def test_update_skips_other_desktop(world_plasma, catalog_with_newer):
    write_record(...)  # a Hyprland record
    world_plasma.installer.update(catalog_with_newer, ["acme.weather"], yes=True)
    assert "installed under Hyprland; skipped" in world_plasma.out.getvalue()

def test_check_options_runs_first(world_plasma):
    world_plasma.desktop.refuse = InstallError("nope")
    with pytest.raises(InstallError, match="nope"):
        world_plasma.installer.install_plugin(entry(...), InstallOptions(yes=True, bar="DP-2"))
    assert not world_plasma.paths.plugins_dir.exists()
```

- [ ] **Step 2: Run them and watch them fail**

Run: `uv run pytest tests/test_installer.py -q`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement**

- `install_plugin` calls `self.desktop.check_options(opts)` and `self.desktop.preflight()` before `choose_commit`.
- `_activate` writes `record["desktop"]` for non-Hyprland desktops.
- `remove_plugin` and `update` compare `record.get("desktop", "hyprland")` with `self.desktop.name`.
  - Remove raises `InstallError(f"{plugin_id} was installed under {LABELS[recorded]}; run oalc remove there")`.
  - Update prints `f"{plugin_id}: installed under {LABELS[recorded]}; skipped"` and continues.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git commit -am "feat: record each plugin's desktop; refuse cross-desktop remove/update"
```

### Task 7: `PlasmaShell`, the plasmashell scripting client

**Files:**
- Create: `src/oalc/plasmashell.py`
- Test: `tests/test_plasmashell.py`

**Interfaces:**
- Consumes: the verified JS from the spec's section 3 (Task 2).
- Produces:
  - `APPLET = "oalc.widget"`, `TRAY = "org.kde.plasma.systemtray"`, `class PlasmaError(Exception)`
  - `@dataclass(frozen=True) class Applet: id: int; type: str; index: int; plugin_id: str`. `plugin_id` is `""` unless `type == APPLET`.
  - `@dataclass(frozen=True) class Panel: id: int; screen: int; location: str; height: int; floating: bool; applets: tuple[Applet, ...]`
  - `@dataclass class PlasmaShell: run: Callable[..., subprocess.CompletedProcess] = subprocess.run`, with:
    - `evaluate(script: str) -> str`
    - `panels() -> list[Panel]`
    - `add_applet(panel_id: int, plugin_id: str, route: str, scale: int) -> int`
    - `configure(applet_id: int, route: str, scale: int) -> None`
    - `move_before(panel_id: int, applet_id: int, anchor_id: int) -> bool`
    - `remove_applets(applet_ids: list[int]) -> bool`
    - `restart() -> None`

    `move_before` and `remove_applets` return `True` when the change took effect live, and `False` when it needs `restart()`. Which one applies is S2's finding.

- [ ] **Step 1: Write the failing tests**

Use a `FakeRun` like the one in `tests/test_host.py`; it returns `--json=short` replies of the form `{"type":"s","data":["<script output>"]}`.
```python
def test_evaluate_calls_busctl():
    run = FakeRun([(0, json.dumps({"type": "s", "data": ["ok"]}))])
    assert PlasmaShell(run).evaluate("print('ok')") == "ok"
    assert run.calls[0] == ["busctl", "--user", "--json=short", "call", "org.kde.plasmashell", "/PlasmaShell",
                            "org.kde.PlasmaShell", "evaluateScript", "s", "print('ok')"]

def test_evaluate_unreachable_is_plasma_error():
    with pytest.raises(PlasmaError, match="Plasma's desktop shell"):
        PlasmaShell(FakeRun([(1, "")])).evaluate("x")
    with pytest.raises(PlasmaError, match="busctl"):
        PlasmaShell(FakeRun([(0, FileNotFoundError())])).evaluate("x")

def test_panels_parses_laptop_layout():
    # Mirrors the test laptop's layout (spec "Test machine"), plus one oalc applet.
    panels = PlasmaShell(FakeRun([(0, reply(LAPTOP_PANELS_JSON))])).panels()
    assert panels[0].location == "bottom" and panels[0].height == 44 and panels[0].floating
    assert [a.type for a in panels[0].applets][5] == TRAY
    assert [a.plugin_id for a in panels[0].applets if a.type == APPLET] == ["acme.weather"]

def test_add_applet_quotes_values():
    run = FakeRun([(0, reply("31"))])
    assert PlasmaShell(run).add_applet(2, 'evil"id', "text", 1) == 31
    assert json.dumps('evil"id') in run.calls[0][-1]

def test_garbage_reply_is_plasma_error():
    with pytest.raises(PlasmaError, match="unexpected reply"):
        PlasmaShell(FakeRun([(0, reply("not json"))])).panels()

def test_restart():
    run = FakeRun()
    PlasmaShell(run).restart()
    assert run.calls == [["systemctl", "--user", "restart", "plasma-plasmashell"]]
```
Add one test each for `configure`, `move_before` and `remove_applets`, asserting the script carries the ids and the bool matches S2's finding.

- [ ] **Step 2: Run them and watch them fail**

Run: `uv run pytest tests/test_plasmashell.py -q`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement `src/oalc/plasmashell.py`**

- Each script prints exactly one `JSON.stringify(...)` line, and Python parses it with `json.loads`.
- Interpolate every value into the JS through `json.dumps`, never f-string quoting.
- Error handling:
  - A non-zero exit raises `PlasmaError(f"can't reach Plasma's desktop shell (plasmashell): {stderr}")`.
  - A missing `busctl` raises `PlasmaError("busctl not found (systemd)")`.
  - Parse failures raise `PlasmaError(f"unexpected reply from plasmashell: {text!r}")`.
- `evaluate` times out at 10 s.
- Add `PlasmaError` to `cli.ERRORS`.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Check against the real plasmashell (read-only)**

Run on the laptop, from the rsynced checkout: `$LAPTOP 'cd oalc-src && python3 -c "from oalc.plasmashell import PlasmaShell; print(PlasmaShell().panels())"'` with `PYTHONPATH=src`.
Expected: one bottom panel of height 44 with the tray at index 5.

- [ ] **Step 6: Commit**

```bash
git add src/oalc/plasmashell.py src/oalc/cli.py tests/test_plasmashell.py
git commit -m "feat: plasmashell scripting client"
```

### Task 8: `PlasmaDesktop`

**Files:**
- Create: `src/oalc/plasma.py`
- Test: `tests/test_plasma.py`

**Interfaces:**
- Consumes: `PlasmaShell`, `Panel`, `Applet`, `PlasmaError`, `APPLET`, `TRAY` (Task 7); `Geometry`, `Desktop` (Task 4); `InstallError`, `InstallOptions` (installer).
- Produces:
  - `@dataclass class PlasmaDesktop: paths: Paths; out: TextIO; shell: PlasmaShell = field(default_factory=PlasmaShell); root: Path = Path("/"); proc: Path = Path("/proc"); now: Callable[[], datetime] = datetime.now`
  - `name = "plasma"`, `default_terminal = "konsole"`
  - `FLOATING_GAP: int` (from S3)
  - Message constants `PLACEMENT_REFUSAL`, `PACKAGE_HINT`, `NO_TRAY`, `VERTICAL`, `RESTART_NOTE`, `STALE_NOTE`, with exactly this text:
    - `PLACEMENT_REFUSAL = "on KDE Plasma oalc always places widgets just left of the system tray; --after, --before, --replace, --bar and --no-place are for Waybar"`
    - `PACKAGE_HINT = "on KDE Plasma, install oalc as a pacman package (cd packaging && makepkg -si)"`
    - `NO_TRAY = "no Plasma panel has a System Tray; add one to a panel, then retry"`
    - `VERTICAL = "the System Tray is in a vertical panel; oalc supports horizontal panels only for now"`
    - `RESTART_NOTE = "restarting Plasma's desktop shell to put the widget in place"`
    - `STALE_NOTE = "oalc's Plasma widget was upgraded; restart Plasma's desktop shell to load it: systemctl --user restart plasma-plasmashell"`
  - `record["module"]` is `f"plasma/{panel_id}/{applet_id}"`.

- [ ] **Step 1: Write the failing tests**

Use a `FakeShell` holding a list of `Panel`s, which records add, configure, move, remove and restart calls.
```python
def test_check_options_refuses_waybar_flags(d):
    for opts in (InstallOptions(placement=Placement("after", "clock")), InstallOptions(bar="eDP-1"), InstallOptions(no_place=True)):
        with pytest.raises(InstallError, match="just left of the system tray"):
            d.check_options(opts)
    d.check_options(InstallOptions())

def test_preflight_needs_the_package(d):
    with pytest.raises(InstallError, match="makepkg -si"):
        d.preflight()
    touch(d.root / "usr/lib/qt6/qml/oalc/plasma/qmldir"); touch(d.root / "usr/share/plasma/plasmoids/oalc.widget/metadata.json")
    d.preflight()

def test_place_before_tray(d):
    d.place("acme.weather", "text", 1, "right", InstallOptions(), record := {})
    assert d.shell.added == [(2, "acme.weather", "text", 1)]
    assert d.shell.moved == [(2, 31, 7)]      # 7 = tray applet id on the laptop layout
    assert record["module"] == "plasma/2/31"

def test_place_restarts_when_move_needs_it(d):
    d.shell.live = False
    d.place("acme.weather", "text", 1, "right", InstallOptions(), {})
    assert RESTART_NOTE in d.out.getvalue() and d.shell.restarts == 1

def test_reinstall_keeps_position(d):
    d.shell.panels_ = laptop_panels(extra=[Applet(40, APPLET, 1, "acme.weather")])
    d.place("acme.weather", "pixel", 2, "right", InstallOptions(), record := {})
    assert d.shell.added == [] and d.shell.moved == [] and d.shell.configured == [(40, "pixel", 2)]
    assert record["module"] == "plasma/2/40"

def test_remove_sweeps_every_panel(d):
    d.shell.panels_ = laptop_panels(extra=[Applet(40, APPLET, 1, "acme.weather")]) + [top_panel(applets=[Applet(50, APPLET, 0, "acme.weather"), Applet(51, APPLET, 1, "other")])]
    d.unplace("acme.weather", {})
    assert d.shell.removed == [[40, 50]]

def test_no_tray_and_vertical(d):
    d.shell.panels_ = [panel_without_tray()]
    with pytest.raises(InstallError, match="add one to a panel"):
        d.place("acme.weather", "text", 1, "right", InstallOptions(), {})
    d.shell.panels_ = [laptop_panel(location="left")]
    with pytest.raises(InstallError, match="vertical panel"):
        d.place("acme.weather", "text", 1, "right", InstallOptions(), {})

def test_geometry_live_caches_and_adds_floating_gap(d):
    assert d.geometry(live=True) == Geometry("bottom", 44 + FLOATING_GAP)
    d.shell.panels_ = []   # plasmashell gone
    assert d.geometry(live=False) == Geometry("bottom", 44 + FLOATING_GAP)

def test_geometry_not_floating(d):
    d.shell.panels_ = [laptop_panel(floating=False)]
    assert d.geometry(live=True) == Geometry("bottom", 44)

def test_backup_once_per_run(d):
    d.paths.plasma_appletsrc.parent.mkdir(parents=True); d.paths.plasma_appletsrc.write_text("[x]\n")
    d.place("a.one", "text", 1, "right", InstallOptions(), {}); d.unplace("a.one", {})
    backups = list(d.paths.plasma_appletsrc.parent.glob("plasma-org.kde.plasma.desktop-appletsrc.oalc-*"))
    assert len(backups) == 1

def test_place_with_plasmashell_down_changes_nothing(d):
    d.shell.fail = PlasmaError("can't reach Plasma's desktop shell (plasmashell): x")
    with pytest.raises(PlasmaError):
        d.place("acme.weather", "text", 1, "right", InstallOptions(), record := {})
    assert record == {} and not list(d.paths.plasma_appletsrc.parent.glob("*.oalc-*"))

def test_stale_module_note(d):
    write_proc(d.proc, pid=900, comm="plasmashell", maps="/usr/lib/qt6/qml/oalc/plasma/liboalcplasma.so (deleted)\n")
    d.place("acme.weather", "text", 1, "right", InstallOptions(), {})
    assert STALE_NOTE in d.out.getvalue()
```

- [ ] **Step 2: Run them and watch them fail**

Run: `uv run pytest tests/test_plasma.py -q`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement `src/oalc/plasma.py`**

- **Tray panel:** among panels with a `TRAY` applet, take the lowest `(screen, id)`. `left`/`right` panels raise `VERTICAL`; no panel with a tray raises `NO_TRAY`.
- **Order of work in `place`:**
  1. Read `panels()`. Errors here propagate before any change.
  2. Back up once per instance, named like `Waybar.edit` names its backups.
  3. Add or configure the applet.
  4. Move it before the tray.
  5. If the move didn't take effect live, say `RESTART_NOTE` and call `restart()`.
  6. Check staleness.
- **`unplace`:** removes every applet matching the `pluginId` across all panels, in one `remove_applets` call. It restarts when the removal doesn't take effect live, and does nothing when there are no matches.
- **`geometry(live)`:**
  - With `live`, read the tray panel and write `{"position", "size"}` to `paths.plasma_geometry_file`.
  - Without `live`, read that file, returning `None` if it is missing or unreadable.
  - `size = height + FLOATING_GAP if floating else height`.
- **Staleness:** scan `proc` for `comm == "plasmashell"` whose `maps` contains `"oalc/plasma/liboalcplasma.so (deleted)"`.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/oalc/plasma.py tests/test_plasma.py
git commit -m "feat: KDE Plasma desktop (placement left of the tray, geometry, backup)"
```

### Task 9: Host environment, `oalc host sync`, and `App.desktop`

**Files:**
- Modify: `src/oalc/host.py`, `src/oalc/settings.py`, `src/oalc/cli.py`, `src/oalc/layout.py`, `host/oalc-host.service.in`, `Makefile` (the `@BINDIR@` substitution only)
- Test: `tests/test_host.py`, `tests/test_settings.py`, `tests/test_cli.py`, `tests/test_layout.py`, `tests/test_packaging.py`

**Interfaces:**
- Consumes: `detect`, `remember`, `remembered`, `DesktopError`, `Geometry` (Task 4); `HyprlandDesktop` (Task 5); `PlasmaDesktop`, `PlasmaError` (Tasks 7–8).
- Produces:
  - `Settings.terminal_command(env=None, fallback: str = "xdg-terminal-exec") -> str`
  - `Host.desktop: Callable[[], Desktop] | None = None`. `write_env` adds `OALC_DESKTOP` and uses the desktop's `default_terminal` as the terminal fallback, only when this is set.
  - `layout.apply_geometry(shell_json: Path, defaults: Path, shell_toml: Path, geometry: Geometry) -> None`
  - `App.env: Mapping[str, str] = field(default_factory=lambda: os.environ)` (a new last field), `App.desktop` (cached), `App.sync_host(live: bool) -> None`
  - The CLI's `oalc host` accepts `sync`.

- [ ] **Step 1: Write the failing tests**

```python
# test_settings.py
def test_terminal_fallback():
    assert Settings().terminal_command(env={}, fallback="konsole") == "konsole"
    assert Settings(terminal="foot").terminal_command(env={}, fallback="konsole") == "foot"

# test_host.py
def test_env_carries_desktop(paths):
    host = make_host(paths, FakeRun()); host.settings.terminal = ""
    host.desktop = lambda: SimpleNamespace(name="plasma", default_terminal="konsole")
    host.write_env()
    env = paths.host_env.read_text()
    assert 'OALC_DESKTOP="plasma"' in env and 'OALC_TERMINAL="konsole"' in env

def test_env_without_desktop_is_unchanged(paths):    # Hyprland tests keep passing as-is
    make_host(paths, FakeRun()).write_env()
    assert "OALC_DESKTOP" not in paths.host_env.read_text()

# test_layout.py
def test_apply_geometry(tmp_path):
    layout.apply_geometry(tmp_path / "shell.json", DEFAULTS, tmp_path / "shell.toml", Geometry("bottom", 52))
    assert json.loads((tmp_path / "shell.json").read_text())["bar"]["position"] == "bottom"
    assert "size-horizontal = 52" in (tmp_path / "shell.toml").read_text()

# test_cli.py
def test_sync_writes_env_and_geometry(app, plasma_fake):     # app.desktop = fake with geometry(live=False) -> Geometry("bottom", 52)
    app.paths.shell_json.parent.mkdir(parents=True); app.paths.shell_json.write_text('{"version": 1, "bar": {"position": "top"}}')
    assert main(["host", "sync"], app) == 0
    assert json.loads(app.paths.shell_json.read_text())["bar"]["position"] == "bottom"
    assert 'OALC_DESKTOP="plasma"' in app.paths.host_env.read_text()

def test_sync_before_any_install_skips_geometry(app, plasma_fake):
    assert main(["host", "sync"], app) == 0
    assert not app.paths.shell_json.exists()

def test_sync_falls_back_to_remembered_desktop(tmp_path):
    paths = Paths.from_env({"HOME": str(tmp_path)}); remember(paths, "plasma")
    app = App(paths, Install(tmp_path / "prefix"), env={"HOME": str(tmp_path)})   # a systemd env without desktop vars
    assert app.desktop.name == "plasma"

def test_detection_error_without_memory(tmp_path):
    app = App(Paths.from_env({"HOME": str(tmp_path)}), Install(tmp_path / "prefix"), env={})
    with pytest.raises(DesktopError):
        app.desktop

def test_start_falls_back_to_cache_when_plasmashell_down(app, plasma_fake):
    # plasma_fake.geometry(live=True) raises PlasmaError("x"); geometry(live=False) returns Geometry("bottom", 52)
    app.paths.shell_json.parent.mkdir(parents=True); app.paths.shell_json.write_text('{"version": 1, "bar": {}}')
    app.host = RecordingHost()        # start() appends "start"; write_env() is a no-op
    assert main(["host", "start"], app) == 0
    assert "size-horizontal = 52" in app.paths.shell_toml.read_text()
    assert "using the last known panel size" in app.out.getvalue()

# test_packaging.py
def test_unit_rebuilds_env_before_start():
    unit = (ROOT / "host/oalc-host.service.in").read_text()
    assert "ExecStartPre=-@BINDIR@/oalc host sync" in unit
```

- [ ] **Step 2: Run them and watch them fail**

Run: `uv run pytest -q`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement**

- **`App.desktop`:** `detect(self.env)`, then `remember(paths, name)` on success. On `DesktopError`, use `remembered(paths)` if set, else re-raise. Then build `HyprlandDesktop(...)` or `PlasmaDesktop(self.paths, self.out)`.
- **`App.host`:** passes `desktop=lambda: self.desktop`, so `oalc list` and `oalc host status` never trigger detection.
- **`App.installer`:** uses `self.desktop`.
- **`App.sync_host(live)`:**
  1. If `paths.shell_json` exists, get `desktop.geometry(live)`. If that raises `PlasmaError` while `live`, say "plasmashell isn't reachable; using the last known panel size" and use `geometry(live=False)`.
  2. If a geometry came back, call `layout.apply_geometry(...)`.
  3. Then `host.write_env()`.
- **`cmd_host`:** `sync` calls `sync_host(live=False)`. `start` and `restart` call `sync_host(live=True)` before `host.start()`/`host.restart()`.
- **Unit file:** add the `ExecStartPre=-` line before `ExecStart`. The `Makefile` substitutes `@BINDIR@` with `$(PREFIX)/bin` in the same `sed` that sets `@LIBDIR@`.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest -q && make check`
Expected: all pass.

- [ ] **Step 5: Check on Hyprland (maintainer machine)**

Run: `make install && oalc host restart && cat $XDG_RUNTIME_DIR/oalc/host.env && oalc list`
Expected: `OALC_DESKTOP="hyprland"` is present, `shell.toml` still says `size-horizontal = 40`, and the Waybar widgets behave as before.

- [ ] **Step 6: Check the reboot path on Hyprland**

Run: `rm $XDG_RUNTIME_DIR/oalc/host.env && systemctl --user restart oalc-host && tr '\0' '\n' </proc/$(pgrep -f '^qs -p .*/oalc/host/shell')/environ | grep OALC_DESKTOP`
Expected: `OALC_DESKTOP=hyprland`. This proves `EnvironmentFile=` is read after `ExecStartPre`.

- [ ] **Step 7: Commit**

```bash
git add -A src/oalc tests host/oalc-host.service.in Makefile
git commit -m "feat: oalc host sync; host env carries the desktop; App picks the desktop"
```

### Task 10: Grading and report wording on Plasma

**Files:**
- Modify: `src/oalc/analyze.py`, `src/oalc/pipeline.py`, `src/oalc/installer.py` (`report_lines`), `src/oalc/cli.py` (`cmd_inspect`, `cmd_prepare`)
- Test: `tests/test_analyze.py`, `tests/test_installer.py`

**Interfaces:**
- Produces:
  - `Report.desktop: str = "hyprland"`
  - `analyze(..., desktop: str = "hyprland")`, `inspect(..., desktop: str = "hyprland")`, `prepare(..., desktop: str = "hyprland")`
  - `PLASMA_HYPRLAND_TEXT = "uses Hyprland APIs; parts may not work on Plasma"`

- [ ] **Step 1: Write the failing tests**

```python
def test_plasma_grades_hyprland_use_yellow():
    r = Report("p", ("bar-widget",), uses_hyprland=True, desktop="plasma")
    assert r.grade == "yellow"
    assert Report("p", ("bar-widget",), uses_hyprland=True).grade == "green"     # Hyprland unchanged

def test_report_lines_on_plasma():
    lines = report_lines(Report("p", ("bar-widget",), uses_hyprland=True, desktop="plasma", route="text"), Style(False))
    assert lines[0] == f"compatibility: yellow: {PLASMA_HYPRLAND_TEXT}"
    assert "  panel:    text route" in lines and not any(l.startswith("  waybar:") for l in lines)

def test_red_still_wins_on_plasma():
    r = Report("p", ("bar-widget",), commands={"omarchy-x": False}, uses_hyprland=True, desktop="plasma")
    assert r.grade == "red"
```

- [ ] **Step 2: Run them and watch them fail**

Run: `uv run pytest tests/test_analyze.py tests/test_installer.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement**

- **Grade order:** red (unsupported commands), then yellow (native files, install scripts, or `desktop == "plasma" and uses_hyprland`), then green.
- **Yellow description in `report_lines`:** `GRADE_TEXT["yellow"]` when there are native files or install scripts, otherwise `PLASMA_HYPRLAND_TEXT`.
- **Route label:** `"panel:"` on Plasma, `"waybar:"` elsewhere, with the same padding.
- **Passing the desktop through:** `Installer` passes `self.desktop.name` to `prepare`, and `cmd_inspect`/`cmd_prepare` pass `app.desktop.name`.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git commit -am "feat: grade Hyprland-API plugins yellow on Plasma"
```

---

## Phase C — The Plasma widget (C++ and QML)

### Task 11: The `oalc.plasma` QML module

**Files:**
- Create: `plasma/CMakeLists.txt`, `plasma/src/logic.h`, `plasma/src/logic.cpp`, `plasma/src/oalcbridge.h`, `plasma/src/oalcbridge.cpp`, `plasma/src/oalcframe.h`, `plasma/src/oalcframe.cpp`
- Test: `plasma/tests/tst_logic.cpp`, `plasma/tests/tst_bridge.cpp`, `plasma/tests/tst_frame.cpp`
- Modify: `Makefile` (targets `plasma`, `check-plasma`), `.gitignore` if needed

**Interfaces:**
- Consumes: the bridge protocol in `host/qml/OalcBridge.qml` (header comment); frames at `<runtimeDir>/<pluginId>.png`.
- Produces (QML URI `oalc.plasma` 1.0):
  - **`OalcBridge`** (`QObject`, `QML_ELEMENT`):
    - read/write: `pluginId: QString`, `runtimeDir: QString` (default `$XDG_RUNTIME_DIR/oalc`), `watch: bool`
    - read-only: `text`, `tooltip`, `cssClass: QString`, `connected: bool`
    - `Q_INVOKABLE void click(QString button, int screenX, QString screenName)`
    - `Q_INVOKABLE void scroll(int delta)`
    - `Q_INVOKABLE void fetchTooltip()`: async; updates `tooltip`; repeat calls within 1 s return the cached value
  - **`OalcFrame`** (`QQuickPaintedItem`, `QML_ELEMENT`):
    - `pluginId`, `runtimeDir`, `intervalMs` (default 33), `cropWidth`, `cropHeight` (0 = keep)
    - read-only `stale: bool`
    - `implicitWidth`/`implicitHeight` are the cropped frame size divided by `devicePixelRatio`
    - paints 1:1, never scaled
  - **`logic.h`, namespace `oalc`:**
    - `struct WidgetState { QString text, tooltip, cssClass; }`
    - `std::optional<WidgetState> parseStateLine(QByteArrayView)`
    - `QRect centerCrop(QSize image, int width, int height)`
    - `constexpr qint64 StaleMs = 3000`, `bool isStale(qint64 mtimeMs, qint64 nowMs)`
    - `QByteArray watchRequest(QString id)`, `clickRequest(QString id, QString button, int x, QString monitor)`, `scrollRequest(QString id, int delta)`, `tooltipRequest(QString id)`
    - `std::optional<QString> parseTooltipReply(QByteArrayView)`
    - `int nextBackoffMs(int currentMs)`
    - `constexpr int WheelStep = 120`
  - **Build:** `qt_add_qml_module(oalcplasma URI oalc.plasma VERSION 1.0 PLUGIN_TARGET oalcplasma ...)` produces one `liboalcplasma.so`, installed to `${CMAKE_INSTALL_PREFIX}/lib/qt6/qml/oalc/plasma` with its `qmldir` and `.qmltypes`.

- [ ] **Step 1: Write the failing logic tests (`tst_logic.cpp`, QtTest)**

- `parseStateLine(R"({"id":"a","text":"23°","tooltip":"t","class":"active"})")` → `text == "23°"`, `tooltip == "t"`, `cssClass == "active"`.
- `parseStateLine("nope")` → `nullopt`, and `parseStateLine("[1]")` → `nullopt`.
- `centerCrop`:
  - `centerCrop({72,72}, 36, 36) == QRect(18,18,36,36)`
  - `centerCrop({80,40}, 0, 36) == QRect(0,2,80,36)`
  - `centerCrop({20,20}, 36, 36) == QRect(0,0,20,20)`
- `isStale(1000, 4001)` is true and `isStale(1000, 4000)` is false, the same strict `>` as `oalc_waybar.c`.
- `clickRequest("x","left",120,"eDP-1")` ends in `\n` and parses to exactly `{"op":"click","id":"x","button":"left","x":120,"monitor":"eDP-1"}`.
- `scrollRequest("x", -120)` parses to `{"op":"scroll","id":"x","delta":-120}`.
- Backoff from 500 runs 1000, 2000, 4000, 5000, 5000, matching `bridge.py`'s `BACKOFF_START = 0.5` and `BACKOFF_MAX = 5.0`.

- [ ] **Step 2: Write the failing type tests**

`tst_bridge.cpp` runs a `QLocalServer` in a `QTemporaryDir` used as `runtimeDir`:
- `watchUpdatesText`: on connect the server receives the watch line, sends a state line, and `QTRY_COMPARE(bridge.text(), "23°")`.
- `reconnectsAfterServerRestart`: close the server; `QTRY_VERIFY(!bridge.connected())`; listen again; `QTRY_VERIFY_WITH_TIMEOUT(bridge.connected(), 3000)`.
- `clickSendsPosition`: `bridge.click("left", 120, "eDP-1")` makes the server receive exactly `clickRequest(...)`.
- `noWatchWhenDisabled`: with `watch = false`, nothing connects.

`tst_frame.cpp`:
- `loadsAndCrops`: write a 72×72 PNG, set `cropWidth`/`cropHeight` to 36, and `QTRY_COMPARE(frame.implicitWidth(), 36.0)`.
- `staleWhenOld`: set the file's mtime 4 s in the past, and `QTRY_VERIFY(frame.stale())`.
- `keepsLastFrameOnTruncatedPng`: overwrite the file with half a PNG, and the implicit size stays.

- [ ] **Step 3: Build and watch the tests fail**

Run: `make plasma check-plasma`
Expected: compile errors for the missing symbols, or failing tests.

- [ ] **Step 4: Implement**

- `logic.cpp` uses `QJsonDocument`.
- **`OalcBridge`:**
  - Holds one `QLocalSocket` for `watch`, reads with `readyRead` + `canReadLine`, and reconnects on a `QTimer` with `nextBackoffMs`.
  - `click`/`scroll`/`fetchTooltip` each open a short-lived `QLocalSocket`, write, and read the one reply asynchronously. Use 1 s timeouts via `QTimer`. Never call `waitFor*` on the GUI thread.
- **`OalcFrame`:**
  - On a `QTimer` at `intervalMs`, `QFileInfo::lastModified` decides whether to decode.
  - A `QImage::load` failure keeps the current frame.
  - `stale` comes from `isStale(mtime, now)`, or is true when the file is missing.
- **Makefile targets:**
  - `plasma`: `cmake -S plasma -B build/plasma -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=$(PLASMA_PREFIX)` (`PLASMA_PREFIX ?= /usr`), then `cmake --build build/plasma`.
  - `check-plasma`: `ctest --test-dir build/plasma --output-on-failure`, with `QT_QPA_PLATFORM=offscreen`.

- [ ] **Step 5: Run the tests**

Run: `make plasma check-plasma`
Expected: `100% tests passed`.

- [ ] **Step 6: Commit**

```bash
git add plasma Makefile
git commit -m "feat: oalc.plasma QML module (bridge client and frame item)"
```

### Task 12: Host patch `04-plasma.patch`

**Files:**
- Create: `host/patches/04-plasma.patch`
- Modify: `host/qml/OalcBridge.qml` (set `Util.oalcLastScreen` on click)
- Test: `tests/test_build_host.py`

**Interfaces:**
- Consumes: S1's working ghost layer (spec, S1).
- Produces:
  - `Util.oalcLastScreen: string` (the `qs.Commons` singleton), set by the bridge on each click that carries a monitor.
  - Plasma-gated behaviour in `Ui/OverlayWindow.qml`, `Ui/PopupCard.qml` and `plugins/bar/Bar.qml`.

- [ ] **Step 1: Write the failing test**

```python
def test_build_host_applies_plasma_patch(tmp_path):
    proc, out = build(tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "property string oalcLastScreen" in (out / "shell/Commons/Util.qml").read_text()
    overlay = (out / "shell/Ui/OverlayWindow.qml").read_text()
    assert 'Quickshell.env("OALC_DESKTOP") === "plasma"' in overlay
    assert "oalc-popup-dismiss" in (out / "shell/Ui/PopupCard.qml").read_text()
    assert "Util.oalcLastScreen = " in (out / "shell/plugins/bar/OalcBridge.qml").read_text()
```

- [ ] **Step 2: Run it and watch it fail**

Run: `OALC_OMARCHY_SRC=<pinned checkout> uv run pytest tests/test_build_host.py -q`
Expected: FAIL.

- [ ] **Step 3: Write the patch**

Make the edits in a copy of the built host, then `git diff` them into `04-plasma.patch`. Each change is gated by `readonly property bool oalcPlasma: Quickshell.env("OALC_DESKTOP") === "plasma"`:
- **`Commons/Util.qml`:** add `property string oalcLastScreen: ""`.
- **`Ui/OverlayWindow.qml`:**
  - `contentReady` skips the `targetMonitor` and scale terms when `oalcPlasma`.
  - `focusedScreen()` on Plasma returns the screen named `Util.oalcLastScreen`, else `Quickshell.screens[0]`.
  - Both `Hyprland.refreshMonitors()` calls are skipped on Plasma.
- **`Ui/PopupCard.qml`:**
  - `HyprlandFocusGrab.active` adds `&& !oalcPlasma`.
  - On Plasma, add a `Variants` over `Quickshell.screens` of full-screen transparent `PanelWindow`s, with:
    - `WlrLayershell.namespace: "oalc-popup-dismiss"`
    - `WlrLayer.Top`
    - `ExclusionMode.Ignore`
    - `WlrKeyboardFocus.None`
    - shown while `root.open && root.triggerMode === "click"`
    - a `MouseArea` that calls `root.close()`
- **`plugins/bar/Bar.qml`:** `focusedScreenName()` returns `Util.oalcLastScreen` on Plasma. The ghost bar's `WlrLayershell.layer` uses S1's layer when `oalcPlasma` (no change if S1 found `Background` works).

In `host/qml/OalcBridge.qml`, import `qs.Commons`, and in `click()`, if `monitor` is set, assign `Util.oalcLastScreen = monitor`. Its effect on Hyprland is nil, because nothing reads it there.

- [ ] **Step 4: Run the tests and the patch check**

Run: `OALC_OMARCHY_SRC=<pinned checkout> uv run pytest tests/test_build_host.py -q && scripts/build-host --check`
Expected: pass, and `build-host: all patches apply to <pin>`.

- [ ] **Step 5: Check Hyprland is unchanged**

Run: `make install && oalc host restart`, then click a Waybar widget and open its panel, and open an overlay with `oalc open <id>`.
Expected: same behaviour as before, and no new warnings in `journalctl --user -u oalc-host -n 50`.

- [ ] **Step 6: Commit**

```bash
git add host/patches/04-plasma.patch host/qml/OalcBridge.qml tests/test_build_host.py
git commit -m "feat: host patch for KWin (overlays, popup dismissal, focused screen)"
```

### Task 13: The applet package, install targets and PKGBUILD

**Files:**
- Create: `plasma/package/metadata.json`, `plasma/package/contents/ui/main.qml`, `plasma/package/contents/config/main.xml`
- Modify: `plasma/CMakeLists.txt` (install the package to `share/plasma/plasmoids/oalc.widget`), `Makefile` (`install-plasma`, `uninstall-plasma`), `packaging/PKGBUILD`
- Test: `tests/test_packaging.py`

**Interfaces:**
- Consumes: `OalcBridge`, `OalcFrame` (Task 11). Config keys written by `PlasmaShell.add_applet`/`configure` (Task 7): `pluginId` (String), `route` (String, default `text`), `scale` (Int, default 1), all in group `General`.
- Produces: an applet that renders one oalc widget in a horizontal panel.

- [ ] **Step 1: Write the failing packaging tests**

```python
def test_pkgbuild_builds_plasma_parts():
    pkgbuild = (ROOT / "packaging/PKGBUILD").read_text()
    assert "make plasma PLASMA_PREFIX=/usr" in re.search(r"^build\(\) \{(.*?)^\}", pkgbuild, re.S | re.M).group(1)
    assert 'make install-plasma DESTDIR="$pkgdir"' in re.search(r"^package\(\) \{(.*?)^\}", pkgbuild, re.S | re.M).group(1)
    assert "ttf-nerd-fonts-symbols" in re.search(r"^depends=\((.*)\)$", pkgbuild, re.M).group(1)
    assert "cmake" in re.search(r"^makedepends=\((.*)\)$", pkgbuild, re.M).group(1)

def test_applet_metadata():
    meta = json.loads((ROOT / "plasma/package/metadata.json").read_text())
    assert meta["KPlugin"]["Id"] == "oalc.widget"
    assert meta["KPackageStructure"] == "Plasma/Applet"
    assert meta["X-Plasma-API-Minimum-Version"] == "6.0"

def test_make_check_does_not_need_cmake():
    assert "cmake" not in re.search(r"^check:\n((?:\t.*\n)+)", (ROOT / "Makefile").read_text(), re.M).group(1)
```

- [ ] **Step 2: Run them and watch them fail**

Run: `uv run pytest tests/test_packaging.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement**

- **`main.qml`:** a `PlasmoidItem` with `preferredRepresentation: compactRepresentation`.
  - Route `text`: a `PlasmaComponents3.Label` bound to `OalcBridge.text`.
    - `cssClass === "active"` uses `Kirigami.Theme.highlightColor`.
    - `"dimmed"` uses opacity 0.5.
    - `!connected || cssClass === "oalc-down"` shows the dim placeholder, with tooltip `"oalc host is not running"`.
  - Route `pixel`: an `OalcFrame` with `cropHeight = height - 4`, and `cropWidth` the same when `scale > 1`. When `stale`, use opacity 0.4.
  - A `MouseArea` for all buttons calls `bridge.click(name, Math.round(mapToGlobal(mouse.x, 0).x - Screen.virtualX), Screen.name)`. Use S4's finding if `mapToGlobal` was off.
  - A `WheelHandler` calls `bridge.scroll(±WheelStep)`.
  - `PlasmaCore.ToolTipArea`: text from `bridge.tooltip`. For pixel, call `fetchTooltip()` on hover.
- **`metadata.json`:** `KPlugin.Id` `oalc.widget`, Name "oalc widget", Description "An Omarchy plugin's bar widget, run by oalc", `"X-Plasma-API-Minimum-Version": "6.0"`, `"KPackageStructure": "Plasma/Applet"`.
- **CMake:** `install(DIRECTORY package/ DESTINATION ${CMAKE_INSTALL_DATADIR}/plasma/plasmoids/oalc.widget)`.
- **Makefile:**
  - `install-plasma` runs `DESTDIR=$(DESTDIR) cmake --install build/plasma`.
  - `uninstall-plasma` removes `$(DESTDIR)$(PLASMA_PREFIX)/lib/qt6/qml/oalc` and `$(DESTDIR)$(PLASMA_PREFIX)/share/plasma/plasmoids/oalc.widget`.
- **PKGBUILD:**
  - `build()` adds `make plasma PLASMA_PREFIX=/usr`.
  - `package()` adds `make install-plasma DESTDIR="$pkgdir"`.
  - `makedepends+=(cmake qt6-declarative)`, `depends+=(ttf-nerd-fonts-symbols)`.
  - `pkgdesc="Run Omarchy shell plugins on Arch with Hyprland + Waybar or KDE Plasma"`.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest -q && make check && make plasma check-plasma`
Expected: all pass.

- [ ] **Step 5: Build and install the package on the laptop** (sudo; then a heads-up, because a widget appears)

Run: `rsync … <laptop>:oalc-src/ && $LAPTOP 'cd oalc-src/packaging && makepkg -f'`, then `$LAPTOP 'sudo -S pacman -U --noconfirm oalc-src/packaging/omarchy-a-la-carte-*.pkg.tar.zst' <<<"$PW"`, then `$LAPTOP 'systemctl --user restart plasma-plasmashell'`.
Then: `$LAPTOP 'oalc catalog update && oalc install <a text bar widget id> -y'`. Pick one graded green on Plasma; `oalc search` + `oalc inspect` find one.
Expected:
- The output says it backed up `appletsrc` and placed the widget.
- A screenshot shows the widget's text just left of the tray, in Plasma's font, with icon glyphs rendered (not boxes).
- `oalc list` shows `plasma/2/<id>`.

- [ ] **Step 6: Commit**

```bash
git add plasma packaging/PKGBUILD Makefile tests/test_packaging.py
git commit -m "feat: oalc.widget Plasma applet and packaging"
```

---

## Phase D — End to end

### Task 14: Docs and the manual test

**Files:**
- Modify: `README.md` (per-desktop "Needs", a "KDE Plasma" section, `oalc host sync`), `CLAUDE.md` (Status line; Plasma facts under "Hard-won technical facts" from S1–S4), `docs/manual-test.md` (Plasma section)

- [ ] **Step 1: Write the Plasma section of `docs/manual-test.md`**

Cover each spec "Manual" item as a numbered check with its expected result:
1. A text widget and a pixel widget each sit just left of the tray.
2. Clicking one opens its panel flush above the floating panel; clicking outside closes it.
3. A PopupCard closes on an outside click.
4. An overlay opens with `oalc open <id>`.
5. Drag a widget into another spot, then `oalc remove` takes it out.
6. Reinstalling doesn't move it.
7. `systemctl --user kill oalc-host` dims both widgets, and they recover within 5 s.
8. Log out and back in: the host comes back with `OALC_DESKTOP=plasma` and the right geometry.
9. A Waybar-only flag is refused with the exact `PLACEMENT_REFUSAL` text.

- [ ] **Step 2: Run the Plasma section on the laptop** (tell the user first; she will see all of it)

Expected: every check passes. Record results with the date, as the v0.1 Results section does. Fix failures in their owning task's files and re-run.

- [ ] **Step 3: Re-run the existing Hyprland section on the maintainer's machine**

Expected: unchanged results.

- [ ] **Step 4: Update the README and CLAUDE.md**

The README's "Needs" splits into Hyprland (unchanged) and KDE Plasma: Plasma 6 Wayland, the pacman package, and the Nerd Font symbols, which the package pulls in. The usage block gains `oalc host start|stop|restart|status|enable|disable|sync`. CLAUDE.md's Status gets a dated Plasma line, and the S1–S4 facts go under "Hard-won technical facts".

- [ ] **Step 5: Run everything once more**

Run: `uv run pytest -q && make check && make plasma check-plasma`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add README.md CLAUDE.md docs/manual-test.md
git commit -m "docs: KDE Plasma support (README, manual test results, status)"
```

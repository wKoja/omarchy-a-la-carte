# oalc placement & panel tweaks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the default `oalc install` append lands the widget before the last item of its section (never at the monitor edge).

> **Task 2 (panels open under the widget) was DROPPED after it froze a real panel; only Task 1 shipped and merged. Task 3's panel check is moot.**

**Architecture:** One-function change in `oalc.waybar` (`append_to_section` inserts before the last item, keeping byte-exact removal), and a few lines in the host `OalcBridge.qml` (`retarget` clears a truthy `centerOnBar` on the panels it re-anchors). Then a live rebuild + reinstall to verify on the real bar.

**Tech Stack:** Python ≥ 3.12 (stdlib only), pytest via uv; Quickshell QML; make.

**Spec:** `docs/superpowers/specs/2026-09-21-placement-and-panel-tweaks-design.md`.

## Conventions for every task

- Work on the `placement-panel-tweaks` branch (create it from `main` at the start of Task 1: `git checkout -b placement-panel-tweaks`).
- Commit messages have **no** `Co-Authored-By` or AI-attribution trailer. Author is the repo's configured git user.
- TDD where there are unit tests. Baseline before Task 1: `uv run pytest -q` → `224 passed, 3 skipped`. The full suite must stay green after every task. The 3 skips are the host-build tests (need `OALC_OMARCHY_SRC`).
- Don't touch `~/.config/waybar`, the running Waybar, or systemd units in Tasks 1–2 (tests use tmp dirs). Task 3 is the live one and says so.

## File map

| File | Change |
|---|---|
| `src/oalc/waybar.py` | `append_to_section` inserts before the last item (docstring updated) |
| `host/qml/OalcBridge.qml` | `retarget` clears a truthy `centerOnBar` on re-anchored panels |
| `tests/test_waybar.py`, `tests/test_installer.py` | update position assertions to before-last; add a before-last test |

---

### Task 1: append before the last item

**Files:**
- Modify: `src/oalc/waybar.py` (`append_to_section`)
- Modify: `tests/test_waybar.py`, `tests/test_installer.py` (position assertions)

- [ ] **Step 1: Update `append_to_section`**

In `src/oalc/waybar.py`, replace the whole `append_to_section` function with:

```python
def append_to_section(text: str, module: str, section: str, bar: str | None = None) -> str:
    """Insert `module` before the last item of each bar's declared section (with fallback),
    so it never becomes the last/rightmost widget. Splices bars from the end so earlier
    offsets stay valid. Idempotent.
    """
    quoted = json.dumps(module)
    for span in reversed(bars(text)):
        if bar is not None and not _on_output(span, bar):
            continue
        target = _target_list(span, section)
        if target is None or module in target.value:
            continue
        items = target.items
        if len(items) >= 2:  # before the last item, left separator (byte-exact removal)
            at = items[-2].end
            text = text[:at] + f", {quoted}" + text[at:]
        elif len(items) == 1:  # before the only item, right separator
            at = items[0].start
            text = text[:at] + f"{quoted}, " + text[at:]
        else:  # empty list
            at = target.start + 1
            text = text[:at] + quoted + text[at:]
    return text
```

- [ ] **Step 2: Update the position assertions in `tests/test_waybar.py`**

Make exactly these replacements (each left side is the current line, right side the new):

- `test_append_to_section_object` — replace
  `    assert json.loads(out)["modules-right"] == ["clock", "tray", "cffi/oalc-cat"]`
  with
  `    assert json.loads(out)["modules-right"] == ["clock", "cffi/oalc-cat", "tray"]`

- `test_append_to_section_all_bars` — replace the two asserts
  `    assert bars[0]["modules-right"] == ["clock", "custom/oalc-x"]`
  `    assert bars[1]["modules-right"] == ["net", "custom/oalc-x"]`
  with
  `    assert bars[0]["modules-right"] == ["custom/oalc-x", "clock"]`
  `    assert bars[1]["modules-right"] == ["custom/oalc-x", "net"]`

- `test_append_to_section_one_bar_only` — replace
  `    assert bars[1]["modules-right"] == ["net", "custom/oalc-x"]`
  with
  `    assert bars[1]["modules-right"] == ["custom/oalc-x", "net"]`

- `test_append_to_section_falls_back_to_right` — replace
  `    assert json.loads(out)["modules-right"][-1] == "custom/oalc-x"`
  with
  `    assert json.loads(out)["modules-right"] == ["clock", "custom/oalc-x", "tray"]`

- `test_append_to_section_left` — replace
  `    assert json.loads(out)["modules-left"] == ["ws", "custom/oalc-x"]`
  with
  `    assert json.loads(out)["modules-left"] == ["custom/oalc-x", "ws"]`

- `test_add_append_places_on_all_bars` — replace the two asserts
  `    assert bars[0]["modules-left"][-1] == "cffi/oalc-cat"`
  `    assert bars[1]["modules-left"][-1] == "cffi/oalc-cat"`
  with
  `    assert bars[0]["modules-left"] == ["custom/ws1", "cffi/oalc-cat", "custom/layout"]`
  `    assert bars[1]["modules-left"] == ["cffi/oalc-cat", "custom/layout"]`

(The idempotency, empty-list, no-lists, and all byte-exact round-trip tests are unchanged — they don't assert a position.)

- [ ] **Step 3: Add a before-last regression test to `tests/test_waybar.py`**

Append after `test_remove_everywhere_duplicate_in_one_list_stays_valid_json`:

```python
def test_append_lands_before_last_not_at_edge():
    cfg = '{\n  "modules-right": ["a", "b", "clock", "tray"]\n}\n'
    out = append_to_section(cfg, "custom/oalc-x", "right")
    right = __import__("json").loads(out)["modules-right"]
    assert right == ["a", "b", "clock", "custom/oalc-x", "tray"]
    assert right[-1] != "custom/oalc-x"  # never the edge
    assert remove_everywhere(out, "custom/oalc-x") == cfg  # still byte-exact
```

- [ ] **Step 4: Update the position assertions in `tests/test_installer.py`**

- `test_install_no_flag_appends_to_declared_section` — replace
  `    right = read(p.waybar / "config")[0]["modules-right"]`
  `    assert right[-1] == "custom/oalc-weather"  # appended at the end`
  with
  `    right = read(p.waybar / "config")[0]["modules-right"]`
  `    assert right == ["custom/weather", "custom/oalc-weather", "clock"]  # before the last item`

- `test_install_left_widget_appends_to_left` — replace
  `    assert read(world.paths.waybar / "config")[0]["modules-left"][-1] == "cffi/oalc-cat"`
  with
  `    assert read(world.paths.waybar / "config")[0]["modules-left"] == ["cffi/oalc-cat", "custom/layout"]`

(`test_install_text_widget` and `test_install_pixel_widget` use explicit `--after`/`--replace`, not the default append, so they're unchanged. `test_remove_after_default_install_restores_config` asserts a byte-exact round-trip, so it's unchanged.)

- [ ] **Step 5: Run the suite**

Run: `uv run pytest -q`
Expected: `225 passed, 3 skipped` (224 baseline + 1 new before-last test; the updated position assertions pass with the new behavior).

- [ ] **Step 6: Commit**

```bash
git add src/oalc/waybar.py tests/test_waybar.py tests/test_installer.py
git commit -m "feat: default append lands before the last widget, not at the edge"
```

---

### Task 2: panels open under the widget (clear centerOnBar)

**Files:**
- Modify: `host/qml/OalcBridge.qml` (`retarget`)

- [ ] **Step 1: Clear `centerOnBar` on re-anchored panels**

In `host/qml/OalcBridge.qml`, in the `retarget` function, replace this block:

```qml
    if (obj !== proxy && ("anchorItem" in obj) && obj.anchorItem && inside(obj.anchorItem, item, proxy)) {
      try {
        obj.anchorItem = proxy
      } catch (e) {
      }
    }
```

with:

```qml
    if (obj !== proxy && ("anchorItem" in obj) && obj.anchorItem && inside(obj.anchorItem, item, proxy)) {
      try {
        obj.anchorItem = proxy
      } catch (e) {
      }
      // Panels that centre on the bar ignore the anchor; clear it so they open
      // under the clicked widget (at the cursor x) instead.
      if (("centerOnBar" in obj) && obj.centerOnBar === true) {
        try {
          obj.centerOnBar = false
        } catch (e) {
        }
      }
    }
```

- [ ] **Step 2: Lint the QML**

Run: `/usr/lib/qt6/bin/qmllint host/qml/OalcBridge.qml 2>&1 | grep -iE 'error' || echo "no errors"`
Expected: `no errors` (the pre-existing `enabled`-shadow and unqualified-access warnings are unchanged; there must be no new syntax errors).

- [ ] **Step 3: Confirm the host still builds with the new bridge**

Run: `scripts/build-host --check`
Expected: `build-host: all patches apply to 8675600e9ea0c6b6011de378b0625172b9cfdd46` (OalcBridge.qml is copied into the host, not patched, so `--check` verifying the patches still apply is the relevant gate; the copy can't fail).

Also build into a temp dir and confirm the change is present:

```bash
OALC_OMARCHY_SRC=/tmp/oalc-omarchy-pin scripts/build-host /tmp/oalc-ppt-host
grep -c 'centerOnBar = false' /tmp/oalc-ppt-host/shell/plugins/bar/OalcBridge.qml && rm -rf /tmp/oalc-ppt-host
```

Expected: `1` (the built host carries the change), then the temp dir is removed.

- [ ] **Step 4: Run the suite (unchanged; QML isn't unit-tested)**

Run: `uv run pytest -q`
Expected: `225 passed, 3 skipped` (no Python change in this task).

- [ ] **Step 5: Commit**

```bash
git add host/qml/OalcBridge.qml
git commit -m "feat: open a clicked widget's panel under it, overriding centerOnBar"
```

---

### Task 3: Live verify + reship (controller + user)

This changes the user's live desktop (reinstalls oalc to `~/.local`, restarts the host, edits the live Waybar config). The controller runs it, backing up the Waybar config first and showing diffs.

- [ ] **Step 1:** Rebuild and reinstall to `~/.local`:
  `OALC_OMARCHY_SRC=/tmp/oalc-omarchy-pin make install PREFIX=~/.local`.
- [ ] **Step 2:** The user's `custom/oalc-weather-radar` is currently at the right edge (installed by the older build). Back up `~/.config/waybar/config`, then `oalc remove eduardodallecort.weather-radar` and `oalc install eduardodallecort.weather-radar -y`; show the config diff and confirm the module now sits **before** the last item (before `tray`/`clock`), not at the edge.
- [ ] **Step 3:** Restart the host so the new `OalcBridge.qml` loads (`oalc host restart`), then click the radar icon and confirm the panel opens **under the widget**, not centred. (A screenshot confirms position.)
- [ ] **Step 4:** For any failure: `superpowers:systematic-debugging`, fix, re-review, rerun.
- [ ] **Step 5:** Merge `placement-panel-tweaks` into `main` (fast-forward) once the user confirms both behaviors look right.

---

## Done when

`uv run pytest -q` is green (225 passed, 3 skipped), `make check` passes, the built host carries the `centerOnBar` clear, and on the user's bar the newly-installed widget sits before the last item and its panel opens under it.

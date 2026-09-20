# oalc install UX Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `oalc install <plugin>` with no position flag drops the widget at a sensible, non-disruptive spot on every bar (the plugin's declared section), and `oalc install <name>` resolves a human name to a plugin (exact id installs directly; one fuzzy match installs; several offer a yay-style picker).

**Architecture:** Two additions to the existing modules. In `oalc.waybar`, a new `append` placement mode plus `append_to_section`/`remove_everywhere` splice helpers (same byte-exact text-splice style as `add_include`/`place`/`unplace`). In `oalc.installer`, computing that default placement when no flag is given. In `oalc.cli`, a `resolve()` that turns the CLI's plugin argument into a catalog `Entry` via exact-id-then-search with a numbered picker, wired into `install`/`inspect`/`prepare`, plus a `--no-place` flag.

**Tech Stack:** Python ≥ 3.12 (stdlib only at runtime), pytest via uv.

**Spec:** `docs/superpowers/specs/2026-09-20-install-ux-design.md`.

## Conventions for every task

- Work on the `install-ux` branch (create it from `main` at the start of Task 1: `git checkout -b install-ux`).
- Commit messages have **no** `Co-Authored-By` or any AI-attribution trailer. Author is `wKoja <cfwilliam.ferreira@gmail.com>` (already configured).
- TDD: write the failing test, run it to see it fail, implement, run it green, commit.
- Baseline before Task 1: `uv run pytest -q` → `190 passed, 3 skipped`. Each task adds tests; the full suite must stay green (no regressions) after every task. The 3 skips are the host-build tests (need `OALC_OMARCHY_SRC`); ignore them.
- Don't touch `~/.config/waybar`, the running Waybar, or systemd units — tests use tmp dirs and fakes.

## File map

| File | Change |
|---|---|
| `src/oalc/waybar.py` | `Placement` gains `anchor` default + `section`; add `_target_list`, `append_to_section`, `remove_everywhere`; `Waybar.add`/`remove` dispatch the `append` mode |
| `src/oalc/installer.py` | `InstallOptions` gains `bar`, `no_place`; `_add_to_waybar` computes the default append; pass the declared section through |
| `src/oalc/cli.py` | add `resolve`, `_pick`, `PICKER_LIMIT`; `cmd_install`/`cmd_inspect`/`cmd_prepare` resolve the argument; `install` gains `--no-place`; `InstallOptions` wiring |
| `tests/test_waybar.py`, `tests/test_installer.py`, `tests/test_cli.py` | new tests |

---

### Task 1: waybar.py — append/remove splice helpers

**Files:**
- Modify: `src/oalc/waybar.py`
- Test: `tests/test_waybar.py`

- [ ] **Step 1: Write the failing tests**

Append to the end of `tests/test_waybar.py` (it already imports `json`, `pytest`, and from `oalc.waybar`; add `append_to_section`, `remove_everywhere`, `Placement` to that existing `from oalc.waybar import (...)` list if not present):

```python
OBJ = '{\n  "output": "DP-2",\n  "modules-left": ["ws"],\n  "modules-right": ["clock", "tray"]\n}\n'
ARR = ('[\n  {"output": "A", "modules-right": ["clock"]},\n'
       '  {"output": "B", "modules-left": ["ws"], "modules-right": ["net"]}\n]\n')


def test_append_to_section_object():
    out = append_to_section(OBJ, "cffi/oalc-cat", "right")
    assert json.loads(out)["modules-right"] == ["clock", "tray", "cffi/oalc-cat"]


def test_append_to_section_all_bars():
    out = append_to_section(ARR, "custom/oalc-x", "right")
    bars = json.loads(out)
    assert bars[0]["modules-right"] == ["clock", "custom/oalc-x"]
    assert bars[1]["modules-right"] == ["net", "custom/oalc-x"]


def test_append_to_section_one_bar_only():
    out = append_to_section(ARR, "custom/oalc-x", "right", bar="B")
    bars = json.loads(out)
    assert "custom/oalc-x" not in bars[0]["modules-right"]
    assert bars[1]["modules-right"] == ["net", "custom/oalc-x"]


def test_append_to_section_falls_back_to_right():
    # no modules-center exists, so a center widget lands in modules-right
    out = append_to_section(OBJ, "custom/oalc-x", "center")
    assert json.loads(out)["modules-right"][-1] == "custom/oalc-x"


def test_append_to_section_left():
    out = append_to_section(OBJ, "custom/oalc-x", "left")
    assert json.loads(out)["modules-left"] == ["ws", "custom/oalc-x"]


def test_append_is_idempotent():
    out = append_to_section(OBJ, "custom/oalc-x", "right")
    assert append_to_section(out, "custom/oalc-x", "right") == out


def test_append_to_empty_list():
    cfg = '{\n  "modules-right": []\n}\n'
    out = append_to_section(cfg, "custom/oalc-x", "right")
    assert json.loads(out)["modules-right"] == ["custom/oalc-x"]


def test_bar_with_no_modules_lists_is_skipped():
    cfg = '{\n  "output": "DP-2"\n}\n'
    assert append_to_section(cfg, "custom/oalc-x", "right") == cfg


@pytest.mark.parametrize("cfg,section", [(OBJ, "right"), (OBJ, "left"), (ARR, "right")])
def test_append_then_remove_everywhere_is_byte_exact(cfg, section):
    placed = append_to_section(cfg, "custom/oalc-x", section)
    assert "custom/oalc-x" in placed
    assert remove_everywhere(placed, "custom/oalc-x") == cfg


def test_append_then_remove_multiline_byte_exact():
    cfg = '{\n  "modules-right": [\n    "clock",\n    "tray"\n  ]\n}\n'
    placed = append_to_section(cfg, "custom/oalc-x", "right")
    assert remove_everywhere(placed, "custom/oalc-x") == cfg


def test_remove_everywhere_strips_from_all_bars():
    placed = append_to_section(ARR, "custom/oalc-x", "right")
    assert "custom/oalc-x" not in remove_everywhere(placed, "custom/oalc-x")
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_waybar.py -k 'append or remove_everywhere' -q`
Expected: FAIL with `ImportError: cannot import name 'append_to_section'`

- [ ] **Step 3: Give `Placement` a default anchor and a `section` field**

In `src/oalc/waybar.py`, replace the `Placement` dataclass body:

```python
@dataclass(frozen=True)
class Placement:
    mode: str  # "after" | "before" | "replace" | "append"
    anchor: str = ""  # an existing module (for after/before/replace)
    bar: str | None = None  # output name; None: first bar that lists `anchor`, or all bars for append
    section: str | None = None  # for mode "append": the modules-<section> to append to
```

- [ ] **Step 4: Add the splice helpers**

In `src/oalc/waybar.py`, right after the `unplace` function, add:

```python
def _target_list(bar: Span, section: str) -> Span | None:
    """The bar's modules-<section> list, else modules-right/center/left, else None."""
    for key in (f"modules-{section}", "modules-right", "modules-center", "modules-left"):
        span = bar.members.get(key)
        if span is not None and isinstance(span.value, list):
            return span
    return None


def append_to_section(text: str, module: str, section: str, bar: str | None = None) -> str:
    """Append `module` to the end of each bar's declared section (with fallback).

    Splices bars from the end so earlier offsets stay valid. Idempotent.
    """
    quoted = json.dumps(module)
    for span in reversed(bars(text)):
        if bar is not None and not _on_output(span, bar):
            continue
        target = _target_list(span, section)
        if target is None or module in target.value:
            continue
        if target.items:
            text = text[: target.items[-1].end] + f", {quoted}" + text[target.items[-1].end :]
        else:
            text = text[: target.start + 1] + quoted + text[target.start + 1 :]
    return text


def remove_everywhere(text: str, module: str, bar: str | None = None) -> str:
    """Remove `module` from every modules list of every bar. Byte-exact when nothing else changed."""
    cuts: list[tuple[int, int]] = []
    for span in bars(text):
        if bar is not None and not _on_output(span, bar):
            continue
        for key in MODULE_LISTS:
            modules = span.members.get(key)
            if modules is None or not isinstance(modules.value, list):
                continue
            for index, item in enumerate(modules.items):
                if item.value != module:
                    continue
                if index > 0:
                    cuts.append((modules.items[index - 1].end, item.end))
                elif index + 1 < len(modules.items):
                    cuts.append((item.start, modules.items[index + 1].start))
                else:
                    cuts.append((item.start, item.end))
    for start, end in sorted(cuts, reverse=True):
        text = text[:start] + text[end:]
    return text
```

- [ ] **Step 5: Run the new tests**

Run: `uv run pytest tests/test_waybar.py -q`
Expected: `38 passed` (existing 25 + 13 new, counting the 3 parametrized byte-exact cases)

- [ ] **Step 6: Commit**

```bash
git add src/oalc/waybar.py tests/test_waybar.py
git commit -m "feat: append-to-section and remove-everywhere Waybar splices"
```

---

### Task 2: waybar.py — Waybar.add/remove dispatch the append mode

**Files:**
- Modify: `src/oalc/waybar.py` (`Waybar.add`, `Waybar.remove`)
- Test: `tests/test_waybar.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_waybar.py` (the `env` fixture already exists in this file and builds a `Waybar` over a fake proc dir with `CONFIG` = an array of two bars, DP-2 and HDMI-A-1):

```python
def test_add_append_places_on_all_bars(env):
    placed = env.wb.add("cffi/oalc-cat", {"id": "x"}, Placement("append", section="left"))
    assert placed is True
    bars = json.loads((env.paths.waybar / "config").read_text())
    assert bars[0]["modules-left"][-1] == "cffi/oalc-cat"
    assert bars[1]["modules-left"][-1] == "cffi/oalc-cat"


def test_remove_append_strips_from_all_bars(env):
    p = Placement("append", section="left")
    env.wb.add("cffi/oalc-cat", {"id": "x"}, p)
    env.wb.remove("cffi/oalc-cat", p)
    bars = json.loads((env.paths.waybar / "config").read_text())
    assert all("cffi/oalc-cat" not in b.get("modules-left", []) for b in bars)
```

(`CONFIG` in this file's fixtures has `modules-left` on the DP-2 bar and `modules-left` on the HDMI bar, so a `left` append lands on both.)

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_waybar.py -k 'append_places or append_strips' -q`
Expected: FAIL — the append mode isn't dispatched, so `place()` raises/`unplace()` no-ops and the assertions fail.

- [ ] **Step 3: Dispatch append in `Waybar.add`**

In `src/oalc/waybar.py`, in `Waybar.add`, replace the `if placement:` block:

```python
        placed = False
        if placement:
            try:
                if placement.mode == "append":
                    new = append_to_section(new, name, placement.section, placement.bar)
                else:
                    new = place(new, name, placement)
                placed = True
            except WaybarError as exc:
                self.say(f"{exc}; add \"{name}\" to a modules list in {config} by hand")
```

- [ ] **Step 4: Dispatch append in `Waybar.remove`**

In `src/oalc/waybar.py`, in `Waybar.remove`, replace the `try:` block that computes `new`:

```python
        try:
            if placement.mode == "append":
                new = remove_everywhere(config.read_text(), name, placement.bar)
            else:
                new = unplace(config.read_text(), name, placement)
        except JsonSpanError as exc:
            raise ManualEdit(f"oalc can't edit {config} ({exc}); remove \"{name}\" from its modules list") from exc
```

- [ ] **Step 5: Run the tests**

Run: `uv run pytest tests/test_waybar.py -q`
Expected: `40 passed`

- [ ] **Step 6: Commit**

```bash
git add src/oalc/waybar.py tests/test_waybar.py
git commit -m "feat: Waybar add/remove honor the append placement"
```

---

### Task 3: installer.py — default placement when no flag

**Files:**
- Modify: `src/oalc/installer.py` (`InstallOptions`, `_activate` call, `_add_to_waybar`)
- Test: `tests/test_installer.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_installer.py` (its `world` fixture builds an `Installer` with a real `Waybar` over `CONFIG` = an array with a DP-2 bar; `make_plugin(world.tmp, id, kinds, qml, section)` writes a plugin whose manifest `barWidget.defaultSection` is `section`; `entry(repo, sha, id=...)` builds a catalog `Entry`; `read(path)` json-loads):

```python
def test_install_no_flag_appends_to_declared_section(world):
    repo, sha = make_plugin(world.tmp, "acme.weather", section="right")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    p = world.paths
    right = read(p.waybar / "config")[0]["modules-right"]
    assert right[-1] == "custom/oalc-weather"  # appended at the end
    assert read(p.installed_file)["acme.weather"]["placement"] == {
        "mode": "append", "anchor": "", "bar": None, "section": "right"}


def test_install_left_widget_appends_to_left(world):
    repo, sha = make_plugin(world.tmp, "acme.cat", qml=PIXEL_QML, section="left")
    world.installer.install_plugin(entry(repo, sha, id="acme.cat"), InstallOptions(yes=True))
    assert read(world.paths.waybar / "config")[0]["modules-left"][-1] == "cffi/oalc-cat"


def test_no_place_defines_but_does_not_place(world):
    repo, sha = make_plugin(world.tmp, "acme.weather", section="right")
    before = (world.paths.waybar / "config").read_text()
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True, no_place=True))
    assert "custom/oalc-weather" not in (world.paths.waybar / "config").read_text()
    assert "custom/oalc-weather" in read(world.paths.waybar / "oalc.json")
    assert read(world.paths.installed_file)["acme.weather"]["placement"] is None


def test_remove_after_default_install_restores_config(world):
    repo, sha = make_plugin(world.tmp, "acme.weather", section="right")
    with_include = add_include(CONFIG, str(world.paths.waybar / "oalc.json"))
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    world.installer.remove_plugin("acme.weather")
    assert (world.paths.waybar / "config").read_text() == with_include
```

(`add_include` is already imported in this test file from `oalc.waybar`.)

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_installer.py -k 'no_flag or left_widget or no_place or default_install' -q`
Expected: FAIL — `InstallOptions` has no `no_place`, and the no-flag path currently defines-without-placing.

- [ ] **Step 3: Extend `InstallOptions`**

In `src/oalc/installer.py`, add two fields to `InstallOptions` (after `placement`):

```python
    placement: Placement | None = None
    bar: str | None = None  # --bar OUTPUT (also scopes the default append)
    no_place: bool = False  # define the module but edit no modules list
```

- [ ] **Step 4: Pass the declared section and opts into `_add_to_waybar`**

In `src/oalc/installer.py`, in `_activate`, change the call (inside the `if is_bar:` block where `section` is in scope) from:

```python
            self._add_to_waybar(manifest.id, route, scale, height, opts.placement, record)
```

to:

```python
            self._add_to_waybar(manifest.id, route, scale, height, section, opts, record)
```

- [ ] **Step 5: Compute the default append in `_add_to_waybar`**

In `src/oalc/installer.py`, change `_add_to_waybar`'s signature and the placement it uses. Replace the method header and the first lines up to the `try:` with:

```python
    def _add_to_waybar(self, plugin_id: str, route: str, scale: int, height: int,
                       section: str, opts: "InstallOptions", record: dict) -> None:
        old = record.get("module")
        prefix = "custom/" if route == "text" else "cffi/"
        if old and not old.startswith(prefix):
            self._remove_from_waybar(record)  # the route changed; the old module goes
            old = None
        name = old or module_name(plugin_id, route, set(self.waybar.modules()))
        if route == "text":
            definition = text_module(self.install.oalc_bin, plugin_id)
        else:
            definition = pixel_module(self.install.waybar_module, plugin_id, height, scale)
        placement = opts.placement
        if record.get("placement"):
            placement = None  # placed by an earlier install; keep it
        elif placement is None and not opts.no_place:
            placement = Placement("append", section=section, bar=opts.bar)  # default: the plugin's section
        try:
```

The rest of `_add_to_waybar` (the `try`/`except`, `if placed: record["placement"] = asdict(placement)`, the `elif` message, `record["module"] = name`, the stale check and reload) stays exactly as it is.

- [ ] **Step 6: Run the tests**

Run: `uv run pytest tests/test_installer.py -q`
Expected: `17 passed` (existing 13 + 4 new). The remove path already reconstructs `Placement(**placement)` and `Waybar.remove` now dispatches `append`, so removal reverses the default append with no further change.

- [ ] **Step 7: Commit**

```bash
git add src/oalc/installer.py tests/test_installer.py
git commit -m "feat: default Waybar placement into the plugin's declared section"
```

---

### Task 4: cli.py — resolve() and the picker

**Files:**
- Modify: `src/oalc/cli.py`
- Test: `tests/test_cli.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_cli.py` (it already imports `pytest` and builds an `App` via the `app` fixture whose catalog has `acme.weather`, `bob.clock`, `bob.overview`, and the built-in `omarchy.clock`):

```python
from oalc.cli import resolve
from oalc.catalog import Catalog, CatalogError


def _catalog(app):
    return Catalog.load(app.paths.catalog_file)


def test_resolve_exact_id(app):
    assert resolve(_catalog(app), "acme.weather", interactive=False).id == "acme.weather"


def test_resolve_single_fuzzy_match(app):
    # "overview" only matches bob.overview
    assert resolve(_catalog(app), "overview", interactive=False).id == "bob.overview"


def test_resolve_no_match_raises(app):
    with pytest.raises(CatalogError, match="no plugin matches"):
        resolve(_catalog(app), "zzzznope", interactive=False)


def test_resolve_many_non_interactive_raises(app):
    # "bob" matches bob.clock and bob.overview
    with pytest.raises(CatalogError, match="matches 2 plugins"):
        resolve(_catalog(app), "bob", interactive=False)


def test_resolve_many_interactive_picks(app, capsys):
    picks = iter(["2"])
    entry = resolve(_catalog(app), "bob", interactive=True, prompt=lambda _: next(picks))
    out = capsys.readouterr().out
    assert "1" in out and "bob.clock" in out  # numbered list shown
    assert entry.id in ("bob.clock", "bob.overview")


def test_resolve_picker_cancel(app):
    with pytest.raises(CatalogError, match="cancelled"):
        resolve(_catalog(app), "bob", interactive=True, prompt=lambda _: "q")


def test_resolve_picker_reprompts_on_bad_input(app):
    picks = iter(["9", "x", "1"])
    entry = resolve(_catalog(app), "bob", interactive=True, prompt=lambda _: next(picks))
    assert entry.id in ("bob.clock", "bob.overview")


def test_resolve_exact_id_wins_over_builtin(app):
    # omarchy.clock is a built-in; an exact query for it is not installable, so it
    # is not returned by resolve — it falls through to search and errors/handles.
    with pytest.raises(CatalogError):
        resolve(_catalog(app), "omarchy.clock", interactive=False)
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_cli.py -k resolve -q`
Expected: FAIL with `ImportError: cannot import name 'resolve'`

- [ ] **Step 3: Implement `resolve` and `_pick`**

In `src/oalc/cli.py`, add near the top (after the imports) a constant and, after the existing `lookup` function, the resolver:

```python
PICKER_LIMIT = 25
```

```python
def _pick(hits: list[Entry], out: TextIO, prompt) -> Entry:
    shown = hits[:PICKER_LIMIT]
    for i, e in enumerate(shown, 1):
        mark = "✓" if e.verified else " "
        print(f"  {i:2} {mark} {e.id:40} {e.kind:12} ★{e.stars:<5} {e.description[:50]}", file=out)
    if len(hits) > PICKER_LIMIT:
        print(f"  … {len(hits) - PICKER_LIMIT} more; refine your query", file=out)
    while True:
        try:
            choice = prompt("==> pick a number (q to cancel): ").strip()
        except EOFError:
            raise CatalogError("cancelled")
        if choice in ("", "q", "Q"):
            raise CatalogError("cancelled")
        if choice.isdigit() and 1 <= int(choice) <= len(shown):
            return shown[int(choice) - 1]
        print(f"  not a choice between 1 and {len(shown)}", file=out)


def resolve(catalog: Catalog, query: str, *, interactive: bool, out: TextIO = sys.stdout, prompt=input) -> Entry:
    """Turn a CLI plugin argument into a catalog Entry: exact id, else search."""
    entry = catalog.get(query)
    if entry is not None and not entry.builtin:
        return entry
    hits = catalog.search(query)
    if not hits:
        raise CatalogError(f"no plugin matches '{query}' (try 'oalc search')")
    if len(hits) == 1:
        return hits[0]
    if not interactive:
        raise CatalogError(f"'{query}' matches {len(hits)} plugins; pass an exact id or run without -y")
    return _pick(hits, out, prompt)
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/test_cli.py -k resolve -q`
Expected: `8 passed`

- [ ] **Step 5: Commit**

```bash
git add src/oalc/cli.py tests/test_cli.py
git commit -m "feat: resolve a plugin argument by exact id or search with a picker"
```

---

### Task 5: cli.py — wire resolve into install/inspect/prepare; add --no-place

**Files:**
- Modify: `src/oalc/cli.py` (`cmd_install`, `cmd_inspect`, `cmd_prepare`, `build_parser`)
- Test: `tests/test_cli.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_cli.py` (the `fake` fixture replaces `app.installer` with a `FakeInstaller` recording `install_plugin(entry, opts)` calls; `main` runs the CLI):

```python
def test_install_by_exact_id(app, fake):
    assert main(["install", "acme.weather", "-y"], app=app) == 0
    assert fake.calls[0][1] == "acme.weather"


def test_install_by_name_single_match(app, fake):
    assert main(["install", "overview", "-y"], app=app) == 0
    assert fake.calls[0][1] == "bob.overview"


def test_install_ambiguous_name_with_yes_errors(app, fake, capsys):
    assert main(["install", "bob", "-y"], app=app) == 1
    assert "matches 2 plugins" in capsys.readouterr().err
    assert fake.calls == []


def test_install_no_place_flag(app, fake):
    assert main(["install", "acme.weather", "-y", "--no-place"], app=app) == 0
    _, plugin_id, opts = fake.calls[0]
    assert opts.no_place is True


def test_install_bar_flag_without_anchor(app, fake):
    assert main(["install", "acme.weather", "-y", "--bar", "DP-2"], app=app) == 0
    _, plugin_id, opts = fake.calls[0]
    assert opts.bar == "DP-2" and opts.placement is None


def test_install_unknown_name_clean_error(app, fake, capsys):
    assert main(["install", "zzzznope", "-y"], app=app) == 1
    assert "no plugin matches" in capsys.readouterr().err
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `uv run pytest tests/test_cli.py -k 'install_by or ambiguous or no_place or bar_flag or unknown_name' -q`
Expected: FAIL — `--no-place` is an unknown argument, and `install` still uses exact-id `lookup`.

- [ ] **Step 3: Add a resolver helper for commands**

In `src/oalc/cli.py`, add after `lookup`:

```python
def resolve_arg(app: App, args) -> Entry:
    """Resolve the command's plugin argument; a picker is offered only on a TTY."""
    interactive = sys.stdin.isatty() and not getattr(args, "yes", False)
    return resolve(Catalog.load(app.paths.catalog_file), args.id, interactive=interactive, out=app.out)
```

- [ ] **Step 4: Use it in install/inspect/prepare**

In `src/oalc/cli.py`, replace `lookup(app.paths, args.id)` with `resolve_arg(app, args)` in `cmd_install`, `cmd_inspect`, and `cmd_prepare` (three call sites). Also add `bar` and `no_place` to the `InstallOptions` built in `cmd_install`:

```python
def cmd_install(args, app: App) -> int:
    opts = InstallOptions(
        newer=args.newer, commit=args.commit, force=args.force, yes=args.yes,
        render=args.render, scale=args.scale, placement=placement_from(args),
        bar=args.bar, no_place=args.no_place,
    )
    app.installer.install_plugin(resolve_arg(app, args), opts)
    return 0
```

(`cmd_info` keeps the exact-id `lookup` — resolving `info` by name is out of scope.)

- [ ] **Step 5: Add the `--no-place` flag**

In `src/oalc/cli.py`, in `build_parser`, in the `install` parser, add after the `where` mutually-exclusive group's `--bar` line:

```python
    ins.add_argument("--no-place", action="store_true",
                     help="define the Waybar module but don't add it to a modules list")
```

- [ ] **Step 6: Run the tests**

Run: `uv run pytest tests/test_cli.py -q`
Expected: `26 passed` (existing 12 + 8 resolver + 6 new)

- [ ] **Step 7: Run the whole suite**

Run: `uv run pytest -q`
Expected: `223 passed, 3 skipped` (190 baseline + 33 new)

- [ ] **Step 8: Commit**

```bash
git add src/oalc/cli.py tests/test_cli.py
git commit -m "feat: install/inspect/prepare resolve a plugin by name; --no-place"
```

---

### Task 6: Live smoke test

Verify the two behaviors end to end against a throwaway install (no live-desktop edits). No code changes expected; if a step fails, debug with `superpowers:systematic-debugging`, add a regression test, fix, commit, and rerun.

- [ ] **Step 1: Install into a throwaway prefix and set up isolation**

```bash
rm -rf /tmp/oalc-ux && mkdir -p /tmp/oalc-ux
OALC_OMARCHY_SRC=/tmp/oalc-omarchy-pin make install PREFIX=/tmp/oalc-ux/prefix
cat >/tmp/oalc-ux/env <<'EOF'
T=/tmp/oalc-ux
export XDG_CONFIG_HOME=$T/config XDG_STATE_HOME=$T/state XDG_CACHE_HOME=$T/cache XDG_DATA_HOME=$T/data
export OALC_RUNTIME_DIR=/run/user/$UID/oalc-ux
O=$T/prefix/bin/oalc
EOF
source /tmp/oalc-ux/env
$O catalog update
# a minimal Waybar config for the test
mkdir -p $XDG_CONFIG_HOME/waybar
printf '{\n  "modules-left": ["clock"],\n  "modules-right": ["tray"]\n}\n' >$XDG_CONFIG_HOME/waybar/config
printf '* {}\n' >$XDG_CONFIG_HOME/waybar/style.css
```

- [ ] **Step 2: Resolve by name (exact id, single match, ambiguous)**

```bash
source /tmp/oalc-ux/env
$O install nope-zzz -y; echo "no-match exit=$?"          # expect: "no plugin matches", exit 1
$O install weather-radar -y --no-place                    # single fuzzy match → installs; defines only
echo "single exit=$?"
$O install radar -y; echo "ambiguous -y exit=$?"          # expect: "matches N plugins", exit 1
```

Expected: the no-match and ambiguous cases print the clean errors and exit 1; `weather-radar` resolves to `eduardodallecort.weather-radar` and installs.

- [ ] **Step 3: Default placement appended to the declared section**

```bash
source /tmp/oalc-ux/env
python3 -c "import json;print('radar in a modules list:', any('oalc' in str(v) for k,v in json.load(open('$XDG_CONFIG_HOME/waybar/config')).items() if k.startswith('modules-')))"
# --no-place from step 2 means it should be defined but NOT in a modules list yet:
python3 -c "import json;print('oalc.json:', list(json.load(open('$XDG_CONFIG_HOME/waybar/oalc.json')).keys()))"
# now install it for real (no --no-place) and confirm it lands at the end of modules-right (its declared section)
$O remove eduardodallecort.weather-radar
$O install eduardodallecort.weather-radar -y
python3 -c "import json;print('modules-right:', json.load(open('$XDG_CONFIG_HOME/waybar/config'))['modules-right'])"
```

Expected: after `--no-place`, `oalc.json` defines `custom/oalc-weather-radar` but no modules list contains it. After the plain install, `modules-right` ends with `custom/oalc-weather-radar` (declared section `right`, appended), `tray` still before it.

- [ ] **Step 4: Remove restores the config**

```bash
source /tmp/oalc-ux/env
cp $XDG_CONFIG_HOME/waybar/config /tmp/oalc-ux/after-install
$O remove eduardodallecort.weather-radar
python3 -c "import json;print('modules-right after remove:', json.load(open('$XDG_CONFIG_HOME/waybar/config'))['modules-right'])"
```

Expected: `modules-right` is back to `["tray"]` (the appended module removed).

- [ ] **Step 5: Clean up**

```bash
source /tmp/oalc-ux/env
$O host stop 2>/dev/null || true
pkill -f "^qs -p /tmp/oalc-ux/prefix/share/oalc/host/shell" 2>/dev/null || true
rm -rf /tmp/oalc-ux /run/user/$UID/oalc-ux
```

Expected: no leftovers; the user's real Waybar and any other host are untouched (the smoke test used its own `OALC_RUNTIME_DIR` and XDG dirs).

---

## Done when

`uv run pytest -q` is green (about 223 passed, 3 skipped), `make check` passes, and the Task 6 smoke test shows: name resolution (exact/single/ambiguous/no-match), default append into the declared section, `--no-place`, and byte-exact removal.

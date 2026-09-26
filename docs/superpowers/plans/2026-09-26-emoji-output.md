# oalc emoji output Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add emoji to `oalc`'s decision-critical CLI signals (grade, command support, verified, warnings, install/remove results, host state, errors), printed only on an interactive TTY with `NO_COLOR` unset; plain-mode output stays byte-for-byte identical to today.

**Architecture:** One new module `src/oalc/style.py` owns both the gate (`Style.of(stream)` → `isatty() and not NO_COLOR`) and every glyph's two forms (emoji / today's plain text). `installer.report_lines` and the installer's messages take/derive a `Style`; the four bare-`print` CLI commands route through `app.out` and gain glyphs. Because `StringIO`/pipes report `isatty() == False`, existing tests see today's exact bytes and stay green untouched.

**Tech Stack:** Python ≥ 3.12 (stdlib only), pytest via `uv run pytest`.

**Spec:** `docs/superpowers/specs/2026-09-25-emoji-output-design.md`.

## Conventions for every task

- Work on the `emoji-output` branch (create it from `main` at the start of Task 1: `git checkout -b emoji-output`).
- Commit messages have **no** `Co-Authored-By` or AI-attribution trailer. Author is the repo's configured git user (`wKoja`).
- TDD. Baseline before Task 1: `uv run pytest -q` → `225 passed, 3 skipped`. The full suite must stay green after every task. The 3 skips are the host-build tests (need `OALC_OMARCHY_SRC`).
- No live desktop changes here (no `~/.config/waybar`, no systemd, no `make install`) — this is pure Python + tests. A live reinstall to `~/.local` is offered at the end, separately.

## File map

| File | Change |
|---|---|
| `src/oalc/style.py` (new) | `Style` dataclass + `Style.of(stream)` gate + all glyph helpers (single source of truth). |
| `tests/test_style.py` (new) | Gating tests + a formatting test per helper. |
| `src/oalc/installer.py` | `GRADE_TEXT` becomes description-only; `report_lines(r, style)`; `_summary`, `install_plugin`, `remove_plugin` emit via the installer's `Style`; add a `style` property + import. |
| `tests/test_installer.py` | Add emoji-on-a-TTY install/remove tests (a `TtyStringIO` helper). |
| `src/oalc/cli.py` | `App.style`; `report_lines` callers pass a `Style`; `print_entry`/`cmd_search`/`cmd_list`/`cmd_host`/`cmd_info` route through `app.out` and add glyphs; `main()` error path uses a stderr `Style`. |
| `tests/test_cli.py` | Add emoji-on-a-TTY `list`/`host` test; existing plain tests unchanged. |

---

### Task 1: the `Style` helper (gate + vocabulary)

**Files:**
- Create: `src/oalc/style.py`
- Create: `tests/test_style.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_style.py`:

```python
from io import StringIO
from types import SimpleNamespace

from oalc.style import Style


class Tty(StringIO):
    def isatty(self):
        return True


# --- gating ---------------------------------------------------------------

def test_of_plain_for_non_tty():
    assert Style.of(StringIO()).emoji is False


def test_of_emoji_for_tty_without_no_color(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert Style.of(Tty()).emoji is True


def test_of_plain_for_tty_with_no_color(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert Style.of(Tty()).emoji is False


def test_of_plain_when_isatty_raises():
    class Broken:
        def isatty(self):
            raise ValueError("no fd")
    assert Style.of(Broken()).emoji is False


# --- vocabulary (emoji vs plain) ------------------------------------------

def test_grade_line():
    assert Style(emoji=True).grade_line("green", "should work") == "🟢 compatibility: should work"
    assert Style(emoji=True).grade_line("yellow", "manual") == "🟡 compatibility: manual"
    assert Style(emoji=True).grade_line("red", "nope") == "🔴 compatibility: nope"
    assert Style(emoji=False).grade_line("green", "should work") == "compatibility: green: should work"


def test_command():
    assert Style(emoji=True).command("omarchy-x", True) == "  command:  omarchy-x  ✔ shimmed"
    assert Style(emoji=True).command("omarchy-x", False) == "  command:  omarchy-x  ✖ UNSUPPORTED"
    assert Style(emoji=False).command("omarchy-x", True) == "  command:  omarchy-x (shimmed)"
    assert Style(emoji=False).command("omarchy-x", False) == "  command:  omarchy-x (UNSUPPORTED)"


def test_verified():
    assert Style(emoji=True).verified(True) == "✅ verified"
    assert Style(emoji=True).verified(False) == "unverified"
    assert Style(emoji=False).verified(True) == "verified"
    assert Style(emoji=False).verified(False) == "unverified"


def test_warn_and_caution():
    assert Style(emoji=True).warn("x") == "⚠️  x"
    assert Style(emoji=False).warn("x") == "x"
    assert Style(emoji=True).caution("x") == "⚠️  x"
    assert Style(emoji=False).caution("x") == "warning: x"


def test_pkg_installed_removed():
    assert Style(emoji=True).pkg("W 1.0") == "📦 W 1.0"
    assert Style(emoji=False).pkg("W 1.0") == "W 1.0"
    assert Style(emoji=True).installed("a.b") == "✅ installed a.b"
    assert Style(emoji=False).installed("a.b") == "installed a.b"
    assert Style(emoji=True).removed("a.b") == "🗑️  removed a.b"
    assert Style(emoji=False).removed("a.b") == "removed a.b"


def test_host_state():
    assert Style(emoji=True).host_state(True) == "🟢 running"
    assert Style(emoji=True).host_state(False) == "⚫ stopped"
    assert Style(emoji=False).host_state(True) == "running"
    assert Style(emoji=False).host_state(False) == "stopped"


def test_grade_dot():
    assert Style(emoji=True).grade_dot("green") == "🟢 "
    assert Style(emoji=True).grade_dot("weird") == "⚪ "
    assert Style(emoji=False).grade_dot("green") == ""


def test_fail():
    assert Style(emoji=True).fail("oalc: boom") == "❌ oalc: boom"
    assert Style(emoji=False).fail("oalc: boom") == "oalc: boom"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/test_style.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'oalc.style'`.

- [ ] **Step 3: Implement `src/oalc/style.py`**

Create `src/oalc/style.py`:

```python
import os
from dataclasses import dataclass

_GRADE_DOT = {"green": "🟢", "yellow": "🟡", "red": "🔴"}


@dataclass(frozen=True)
class Style:
    """Decides whether to emit emoji, and renders each signal in emoji or plain form.

    Plain form is byte-for-byte today's output, so non-TTY/NO_COLOR runs are unchanged.
    """

    emoji: bool

    @classmethod
    def of(cls, stream) -> "Style":
        try:
            tty = bool(stream.isatty())
        except Exception:
            tty = False
        return cls(emoji=tty and not os.environ.get("NO_COLOR"))

    def grade_line(self, grade: str, description: str) -> str:
        if self.emoji:
            return f"{_GRADE_DOT.get(grade, '⚪')} compatibility: {description}"
        return f"compatibility: {grade}: {description}"

    def command(self, name: str, ok: bool) -> str:
        if self.emoji:
            return f"  command:  {name}  {'✔ shimmed' if ok else '✖ UNSUPPORTED'}"
        return f"  command:  {name} ({'shimmed' if ok else 'UNSUPPORTED'})"

    def verified(self, is_verified: bool) -> str:
        if not is_verified:
            return "unverified"
        return "✅ verified" if self.emoji else "verified"

    def warn(self, text: str) -> str:
        return f"⚠️  {text}" if self.emoji else text

    def caution(self, text: str) -> str:
        return f"⚠️  {text}" if self.emoji else f"warning: {text}"

    def pkg(self, text: str) -> str:
        return f"📦 {text}" if self.emoji else text

    def installed(self, plugin_id: str) -> str:
        return f"✅ installed {plugin_id}" if self.emoji else f"installed {plugin_id}"

    def removed(self, plugin_id: str) -> str:
        return f"🗑️  removed {plugin_id}" if self.emoji else f"removed {plugin_id}"

    def host_state(self, running: bool) -> str:
        if self.emoji:
            return "🟢 running" if running else "⚫ stopped"
        return "running" if running else "stopped"

    def grade_dot(self, grade: str) -> str:
        return f"{_GRADE_DOT.get(grade, '⚪')} " if self.emoji else ""

    def fail(self, text: str) -> str:
        return f"❌ {text}" if self.emoji else text
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest tests/test_style.py -q`
Expected: PASS (all of the above).

- [ ] **Step 5: Commit**

```bash
git add src/oalc/style.py tests/test_style.py
git commit -m "feat: Style helper — TTY/NO_COLOR-gated emoji vocabulary for CLI output"
```

---

### Task 2: emoji in the installer surfaces

**Files:**
- Modify: `src/oalc/installer.py` (`GRADE_TEXT`, `report_lines`, `Installer.style`, `_summary`, `install_plugin`, `remove_plugin`)
- Modify: `tests/test_installer.py` (add emoji-on-TTY tests)

- [ ] **Step 1: Write the failing tests**

In `tests/test_installer.py`, add a TTY helper near the top (after the imports, before `ROOT`):

```python
class TtyStringIO(io.StringIO):
    def isatty(self):
        return True
```

Then append these two tests at the end of the file:

```python
def test_install_summary_uses_emoji_on_a_tty(world, monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    world.installer.out = TtyStringIO()
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    out = world.installer.out.getvalue()
    assert "🟢 compatibility: should work under the oalc host" in out
    assert "📦 acme.weather 1.0.0 @" in out
    assert "marketplace: ✅ verified" in out
    assert "⚠️" in out  # the unsandboxed-code warning
    assert "✅ installed acme.weather" in out


def test_remove_uses_emoji_on_a_tty(world, monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    repo, sha = make_plugin(world.tmp, "acme.weather")
    world.installer.install_plugin(entry(repo, sha), InstallOptions(yes=True))
    world.installer.out = TtyStringIO()
    world.installer.remove_plugin("acme.weather")
    assert "🗑️  removed acme.weather" in world.installer.out.getvalue()
```

(`make_plugin`'s manifest sets `name` to the plugin id, so the header reads `acme.weather 1.0.0 @ …`.)

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/test_installer.py -q -k "emoji"`
Expected: FAIL — the plain strings (`installed acme.weather`, `compatibility: green: …`) are emitted, so the emoji assertions fail.

- [ ] **Step 3: Split `GRADE_TEXT` to description-only and import `Style`**

In `src/oalc/installer.py`, add to the imports (with the other `from oalc...` lines):

```python
from oalc.style import Style
```

Replace the `GRADE_TEXT` dict:

```python
GRADE_TEXT = {
    "green": "green: should work under the oalc host",
    "yellow": "yellow: has native code or install scripts; manual setup likely",
    "red": "red: calls Omarchy commands oalc can't provide",
}
```

with (description only — the grade word now comes from `Style`):

```python
GRADE_TEXT = {
    "green": "should work under the oalc host",
    "yellow": "has native code or install scripts; manual setup likely",
    "red": "calls Omarchy commands oalc can't provide",
}
```

- [ ] **Step 4: Give `report_lines` a `Style`**

Replace the whole `report_lines` function:

```python
def report_lines(r: Report) -> list[str]:
    lines = [
        f"compatibility: {GRADE_TEXT[r.grade]}",
        f"  kinds:    {', '.join(r.kinds)}",
        f"  hyprland: {'yes' if r.uses_hyprland else 'no'}",
    ]
    if r.route:
        lines.append(f"  waybar:   {r.route} route" + (f" at {r.scale}x" if r.route == "pixel" else ""))
    for cmd, ok in sorted(r.commands.items()):
        lines.append(f"  command:  {cmd} ({'shimmed' if ok else 'UNSUPPORTED'})")
    for p in sorted(r.omarchy_paths):
        lines.append(f"  path:     {p}")
    for f in r.native_files[:10]:
        lines.append(f"  native:   {f}")
    if len(r.native_files) > 10:
        lines.append(f"  native:   ... {len(r.native_files) - 10} more")
    for f in r.install_scripts:
        lines.append(f"  script:   {f} (not run by oalc; see the plugin README)")
    return lines
```

with (adds a `style` parameter; only the grade and command lines change form):

```python
def report_lines(r: Report, style: Style) -> list[str]:
    lines = [
        style.grade_line(r.grade, GRADE_TEXT[r.grade]),
        f"  kinds:    {', '.join(r.kinds)}",
        f"  hyprland: {'yes' if r.uses_hyprland else 'no'}",
    ]
    if r.route:
        lines.append(f"  waybar:   {r.route} route" + (f" at {r.scale}x" if r.route == "pixel" else ""))
    for cmd, ok in sorted(r.commands.items()):
        lines.append(style.command(cmd, ok))
    for p in sorted(r.omarchy_paths):
        lines.append(f"  path:     {p}")
    for f in r.native_files[:10]:
        lines.append(f"  native:   {f}")
    if len(r.native_files) > 10:
        lines.append(f"  native:   ... {len(r.native_files) - 10} more")
    for f in r.install_scripts:
        lines.append(f"  script:   {f} (not run by oalc; see the plugin README)")
    return lines
```

- [ ] **Step 5: Add a `style` property to `Installer` and use it**

In `src/oalc/installer.py`, in the `Installer` class, add a `style` property right after the `say` method:

```python
    @property
    def style(self) -> Style:
        return Style.of(self.out)
```

In `install_plugin`, replace the newer-commit notice:

```python
            self.say(
                f"{entry.id} was listed at {(entry.listing_commit or 'HEAD')[:12]}; the marketplace has since "
                f"checked {entry.newer_commit[:12]} (status: {entry.upstream_check})."
            )
```

with (wrap it in the caution glyph; plain form is unchanged):

```python
            self.say(self.style.warn(
                f"{entry.id} was listed at {(entry.listing_commit or 'HEAD')[:12]}; the marketplace has since "
                f"checked {entry.newer_commit[:12]} (status: {entry.upstream_check})."
            ))
```

Replace the manual-commit warning:

```python
        if choice.source == "manual":
            self.say(f"warning: {choice.sha} was not checked by the marketplace")
```

with (`caution` supplies the `warning:` prefix in plain mode, `⚠️` in emoji mode):

```python
        if choice.source == "manual":
            self.say(self.style.caution(f"{choice.sha} was not checked by the marketplace"))
```

- [ ] **Step 6: Emoji in `_summary`**

Replace the body of `_summary`:

```python
    def _summary(self, insp: Inspection) -> None:
        verified = "verified" if insp.entry.verified else "unverified"
        self.say(
            f"{insp.manifest.name} {insp.manifest.version} @ {insp.commit[:12]} "
            f"({insp.choice.source} commit; marketplace: {verified})"
        )
        for line in report_lines(insp.report):
            self.say(line)
        self.say(WARNING)
```

with:

```python
    def _summary(self, insp: Inspection) -> None:
        self.say(self.style.pkg(
            f"{insp.manifest.name} {insp.manifest.version} @ {insp.commit[:12]} "
            f"({insp.choice.source} commit; marketplace: {self.style.verified(insp.entry.verified)})"
        ))
        for line in report_lines(insp.report, self.style):
            self.say(line)
        self.say(self.style.warn(WARNING))
```

- [ ] **Step 7: Emoji on the install/remove result lines**

In `_activate`, replace the final line:

```python
        self.say(f"installed {manifest.id}")
```

with:

```python
        self.say(self.style.installed(manifest.id))
```

In `remove_plugin`, replace the final line:

```python
        self.say(f"removed {plugin_id}")
```

with:

```python
        self.say(self.style.removed(plugin_id))
```

- [ ] **Step 8: Run the installer tests**

Run: `uv run pytest tests/test_installer.py -q`
Expected: PASS — the two new emoji tests pass; every existing installer test still passes (their `out=StringIO()` is non-TTY → plain form, byte-identical to before).

- [ ] **Step 9: Commit**

```bash
git add src/oalc/installer.py tests/test_installer.py
git commit -m "feat: emoji in install/remove output (grade, verified, warning, results)"
```

---

### Task 3: emoji in the CLI surfaces

**Files:**
- Modify: `src/oalc/cli.py` (`App.style`, `print_entry`, `cmd_search`, `cmd_inspect`, `cmd_prepare`, `cmd_list`, `cmd_host`, `cmd_info`, `main`)
- Modify: `tests/test_cli.py` (add emoji-on-TTY test)

- [ ] **Step 1: Write the failing test**

In `tests/test_cli.py`, add `import io` to the top of the file (next to the existing imports; `Install`, `Paths`, `App`, `main`, `SimpleNamespace`, and `FakeInstaller` are already imported/defined there), then add this TTY helper after the imports (before the `app` fixture):

```python
class TtyStringIO(io.StringIO):
    def isatty(self):
        return True
```

Then append this test at the end of the file:

```python
def test_list_and_host_use_emoji_on_a_tty(tmp_path, catalog_file, monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    paths = Paths.from_env({"HOME": str(tmp_path / "home"), "OALC_RUNTIME_DIR": str(tmp_path / "rt")})
    paths.cache.mkdir(parents=True)
    paths.catalog_file.write_text(catalog_file.read_text())
    out = TtyStringIO()
    app = App(paths, Install(tmp_path / "prefix"), out=out)
    app.installer = FakeInstaller()
    app.installer.rows = [{"id": "acme.weather", "commit": "a" * 40, "commitSource": "listing",
                           "grade": "green", "route": "text", "module": "custom/oalc-weather"}]
    app.host = SimpleNamespace(active=lambda: False)
    assert main(["list"], app=app) == 0
    v = out.getvalue()
    assert "🟢 acme.weather" in v
    assert "host: ⚫ stopped" in v
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_cli.py -q -k "emoji"`
Expected: FAIL — `cmd_list` currently prints to `sys.stdout` (not `app.out`) with no grade dot, so `out.getvalue()` is empty / lacks the glyphs.

- [ ] **Step 3: Add `Style` import and `App.style`**

In `src/oalc/cli.py`, add to the imports (with the other `from oalc...` lines):

```python
from oalc.style import Style
```

In the `App` dataclass, add a cached property after `installer`:

```python
    @cached_property
    def style(self) -> Style:
        return Style.of(self.out)
```

- [ ] **Step 4: Route `print_entry` through a stream and add the verified glyph**

Replace the whole `print_entry` function:

```python
def print_entry(e: Entry) -> None:
    print(f"{e.name} ({e.id})")
    print(f"  kind:     {e.kind}")
    print(f"  status:   {e.status}")
    print(f"  repo:     {e.repo}")
    print(f"  version:  {e.version or 'unknown'}")
    print(f"  commit:   {e.listing_commit or 'unknown'} ({'verified' if e.verified else 'unverified'})")
    if e.newer_commit:
        print(f"  newer:    {e.newer_commit} (marketplace check: {e.upstream_check}; use --newer)")
    print(f"  tags:     {', '.join(e.tags)}")
    print(f"  stars:    {e.stars}")
    if e.install_note:
        print(f"  note:     {e.install_note}")
    print(f"  {e.description}")
```

with (takes a `Style` and an output stream; only the commit line's verified word changes form):

```python
def print_entry(e: Entry, style: Style, out: TextIO) -> None:
    print(f"{e.name} ({e.id})", file=out)
    print(f"  kind:     {e.kind}", file=out)
    print(f"  status:   {e.status}", file=out)
    print(f"  repo:     {e.repo}", file=out)
    print(f"  version:  {e.version or 'unknown'}", file=out)
    print(f"  commit:   {e.listing_commit or 'unknown'} ({style.verified(e.verified)})", file=out)
    if e.newer_commit:
        print(f"  newer:    {e.newer_commit} (marketplace check: {e.upstream_check}; use --newer)", file=out)
    print(f"  tags:     {', '.join(e.tags)}", file=out)
    print(f"  stars:    {e.stars}", file=out)
    if e.install_note:
        print(f"  note:     {e.install_note}", file=out)
    print(f"  {e.description}", file=out)
```

- [ ] **Step 5: Route `cmd_search` through `app.out` (no glyph change)**

Replace `cmd_search`:

```python
def cmd_search(args, app: App) -> int:
    hits = Catalog.load(app.paths.catalog_file).search(args.query, kind=args.kind)
    for e in hits[: args.limit]:
        mark = "✓" if e.verified else " "
        print(f"{mark} {e.id:45} {e.kind:12} ★{e.stars:<5} {e.description[:60]}")
    if len(hits) > args.limit:
        print(f"... {len(hits) - args.limit} more (use --limit)")
    return 0 if hits else 1
```

with (only the output stream changes; the `✓`/`★` marks and column widths stay exactly as-is):

```python
def cmd_search(args, app: App) -> int:
    hits = Catalog.load(app.paths.catalog_file).search(args.query, kind=args.kind)
    for e in hits[: args.limit]:
        mark = "✓" if e.verified else " "
        print(f"{mark} {e.id:45} {e.kind:12} ★{e.stars:<5} {e.description[:60]}", file=app.out)
    if len(hits) > args.limit:
        print(f"... {len(hits) - args.limit} more (use --limit)", file=app.out)
    return 0 if hits else 1
```

- [ ] **Step 6: Pass a `Style` to `report_lines` in `cmd_inspect` and `cmd_prepare`, and fix `cmd_info`**

Replace, in `cmd_inspect`:

```python
    print("\n".join(report_lines(insp.report)))
```

with:

```python
    print("\n".join(report_lines(insp.report, app.style)))
```

Replace, in `cmd_prepare`:

```python
    print("\n".join(report_lines(insp.report)))
```

with:

```python
    print("\n".join(report_lines(insp.report, app.style)))
```

Replace `cmd_info`:

```python
def cmd_info(args, app: App) -> int:
    print_entry(lookup(app.paths, args.id))
    return 0
```

with:

```python
def cmd_info(args, app: App) -> int:
    print_entry(lookup(app.paths, args.id), app.style, app.out)
    return 0
```

- [ ] **Step 7: Grade dot + host state in `cmd_list`**

Replace `cmd_list`:

```python
def cmd_list(args, app: App) -> int:
    rows = app.installer.installed()
    for row in rows:
        print(
            f"{row['id']:45} {row['commit'][:12]} {row.get('commitSource', '?'):8} "
            f"{row.get('grade', '?'):6} {row.get('route') or '-':5} {row.get('module') or '-'}"
        )
    if not rows:
        print("no plugins installed")
    print(f"host: {'running' if app.host.active() else 'stopped'}")
    return 0
```

with (grade dot prefixes each row in emoji mode — empty string in plain mode, so rows stay byte-identical; the host line uses `host_state`):

```python
def cmd_list(args, app: App) -> int:
    rows = app.installer.installed()
    for row in rows:
        print(
            f"{app.style.grade_dot(row.get('grade', '?'))}"
            f"{row['id']:45} {row['commit'][:12]} {row.get('commitSource', '?'):8} "
            f"{row.get('grade', '?'):6} {row.get('route') or '-':5} {row.get('module') or '-'}",
            file=app.out,
        )
    if not rows:
        print("no plugins installed", file=app.out)
    print(f"host: {app.style.host_state(app.host.active())}", file=app.out)
    return 0
```

- [ ] **Step 8: Host state in `cmd_host` status**

Replace the `else` (status) branch of `cmd_host`:

```python
    else:
        if not app.host.active():
            print("oalc host: stopped")
            return 1
        print("oalc host: running")
        for plugin_id, enabled in sorted(app.host.plugins().items()):
            if enabled and not plugin_id.startswith("omarchy."):
                print(f"  {plugin_id}")
    return 0
```

with:

```python
    else:
        if not app.host.active():
            print(f"oalc host: {app.style.host_state(False)}", file=app.out)
            return 1
        print(f"oalc host: {app.style.host_state(True)}", file=app.out)
        for plugin_id, enabled in sorted(app.host.plugins().items()):
            if enabled and not plugin_id.startswith("omarchy."):
                print(f"  {plugin_id}", file=app.out)
    return 0
```

- [ ] **Step 9: `❌` on the `main()` error line**

Replace, in `main`:

```python
    except ERRORS as exc:
        print(f"oalc: {exc}", file=sys.stderr)
        return 1
```

with (gated on stderr, so a redirected/piped stderr stays plain):

```python
    except ERRORS as exc:
        print(Style.of(sys.stderr).fail(f"oalc: {exc}"), file=sys.stderr)
        return 1
```

- [ ] **Step 10: Run the CLI tests**

Run: `uv run pytest tests/test_cli.py -q`
Expected: PASS — the new emoji test passes; existing tests still pass. (`test_list_prints_rows`/`test_search_prints_hits`/`test_info` capture `sys.stdout` via `capsys`; `app.out` defaults to `sys.stdout`, which under `capsys` is a non-TTY buffer → plain form and the same stream, so their assertions hold.)

- [ ] **Step 11: Commit**

```bash
git add src/oalc/cli.py tests/test_cli.py
git commit -m "feat: emoji in list/host/info output and the error line; route CLI output through app.out"
```

---

### Task 4: full suite + docs status

**Files:**
- Modify: `CLAUDE.md` (Status note)

- [ ] **Step 1: Run the whole suite**

Run: `uv run pytest -q`
Expected: `240 passed, 3 skipped` — 225 baseline plus 15 new test functions (12 in `test_style.py`, 2 in `test_installer.py`, 1 in `test_cli.py`). Investigate any shortfall before proceeding.

- [ ] **Step 2: Run the project check**

Run: `make check`
Expected: passes (lint + tests), no new warnings.

- [ ] **Step 3: Note it in `CLAUDE.md`**

In `CLAUDE.md`, under the Status section, add a bullet recording that CLI output now has TTY-gated emoji (spec `docs/superpowers/specs/2026-09-25-emoji-output-design.md`, plan `docs/superpowers/plans/2026-09-26-emoji-output.md`). Keep it to one or two lines in the existing style.

- [ ] **Step 4: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: note TTY-gated emoji in CLI output"
```

- [ ] **Step 5: Merge to `main`**

Once the user confirms, fast-forward `main` to `emoji-output` and delete the branch. (Ask first — do not merge unprompted.)

---

## Done when

`uv run pytest -q` is green (`240 passed, 3 skipped`), `make check` passes, and on a real terminal `oalc install`/`list`/`host status`/`info` show the emoji signals while `oalc list | cat` and `NO_COLOR=1 oalc list` print exactly today's plain text.

## Post-merge (offered separately, not part of the plan)

A live reinstall to `~/.local` (`make install PREFIX=~/.local`) so the user sees the emoji on their own bar's CLI. This touches the real install; offer it after merge, don't do it as a plan task.
```

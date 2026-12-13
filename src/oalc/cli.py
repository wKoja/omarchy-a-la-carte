import argparse
import os
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import TextIO

from oalc import bridge, layout
from oalc import catalog as catalog_mod
from oalc.bridge import BridgeError, OutputClosed
from oalc.catalog import Catalog, CatalogError, Entry
from oalc.desktop import Desktop, DesktopError, LazyDesktop, detect, remember, remembered
from oalc.fetch import FetchError
from oalc.host import Host, HostError
from oalc.hyprland import HyprlandDesktop
from oalc.installer import Installed, InstallError, Installer, InstallOptions, report_lines, search_installed
from oalc.layout import LayoutError
from oalc.manifest import ManifestError
from oalc.paths import Install, Paths
from oalc.pipeline import PipelineError, choose_commit, inspect, prepare
from oalc.plasma import PlasmaDesktop
from oalc.plasmashell import PlasmaError
from oalc.settings import Settings, SettingsError
from oalc.style import Style
from oalc.waybar import Placement, Waybar, WaybarError

ERRORS = (
    BridgeError, CatalogError, DesktopError, FetchError, HostError, InstallError, LayoutError, ManifestError,
    PipelineError, PlasmaError, SettingsError, WaybarError,
)

PICKER_LIMIT = 25


@dataclass
class App:
    """What commands need, built on first use so `oalc bridge` stays cheap."""

    paths: Paths
    install: Install
    out: TextIO = field(default_factory=lambda: sys.stdout)
    env: Mapping[str, str] = field(default_factory=lambda: os.environ)

    @cached_property
    def settings(self) -> Settings:
        return Settings.load(self.paths.settings_file)

    @cached_property
    def host(self) -> Host:
        return Host(self.paths, self.install, self.settings, desktop=lambda: self.desktop)

    @cached_property
    def desktop(self) -> Desktop:
        """The session's desktop. A session that can't tell (e.g. the host unit
        under systemd, or SSH) uses the one the last detection found."""
        try:
            name = detect(self.env)
            remember(self.paths, name)
        except DesktopError:
            name = remembered(self.paths)
            if name is None:
                raise
        if name == "plasma":
            return PlasmaDesktop(self.paths, self.out)
        return HyprlandDesktop(self.paths, self.install, self.settings, self.waybar, self.out)

    @cached_property
    def waybar(self) -> Waybar:
        return Waybar(self.paths, self.out)

    @cached_property
    def installer(self) -> Installer:
        return Installer(self.paths, self.install, self.settings, self.host, LazyDesktop(lambda: self.desktop), self.out)

    @cached_property
    def style(self) -> Style:
        return Style.of(self.out)

    def sync_host(self, live: bool) -> None:
        """Write host.env and the hidden bar's geometry for this session's desktop.
        live: ask the running bar first (falling back to the last known size)."""
        if self.paths.shell_json.exists():
            try:
                geometry = self.desktop.geometry(live)
            except (PlasmaError, InstallError) as exc:
                if not live:
                    raise
                print(f"{exc}; using the last known panel size", file=self.out)
                geometry = self.desktop.geometry(False)
            if geometry is not None:
                layout.apply_geometry(self.paths.shell_json, self.install.defaults_file, self.paths.shell_toml, geometry)
        self.host.write_env()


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


def lookup(paths: Paths, plugin_id: str) -> Entry:
    entry = Catalog.load(paths.catalog_file).get(plugin_id)
    if entry is None:
        raise CatalogError(f"unknown plugin id '{plugin_id}' (try 'oalc search')")
    return entry


def _entry_line(e: Entry) -> str:
    mark = "✓" if e.verified else " "
    return f"{mark} {e.id:40} {e.kind:12} ★{e.stars:<5} {e.description[:50]}"


def _installed_line(p: Installed) -> str:
    return f"{p.id:40} {(p.description or p.name)[:60]}"


def _pick[T](hits: list[T], line: Callable[[T], str], out: TextIO, prompt) -> T:
    shown = hits[:PICKER_LIMIT]
    for i, hit in enumerate(shown, 1):
        print(f"  {i:2} {line(hit)}", file=out)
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


def resolve(catalog: Catalog, query: str, *, interactive: bool, out: TextIO | None = None, prompt=input) -> Entry:
    """Turn a CLI plugin argument into a catalog Entry: exact id, else search."""
    if out is None:
        out = sys.stdout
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
    return _pick(hits, _entry_line, out, prompt)


def resolve_arg(app: App, args) -> Entry:
    """Resolve the command's plugin argument; a picker is offered only on a TTY."""
    interactive = sys.stdin.isatty() and not getattr(args, "yes", False)
    return resolve(Catalog.load(app.paths.catalog_file), args.id, interactive=interactive, out=app.out)


def resolve_installed(plugins: list[Installed], query: str, *, interactive: bool, yes: bool, out: TextIO,
                      prompt=input) -> str:
    """Turn `oalc remove`'s argument into an installed plugin's id: exact id, else
    search. A search hit is confirmed (several are picked from) unless -y."""
    if any(p.id == query for p in plugins):
        return query
    hits = search_installed(plugins, query)
    if not hits:
        raise CatalogError(f"no installed plugin matches '{query}' (see 'oalc list')")
    if len(hits) > 1:
        if yes or not interactive:
            hint = "pass an exact id" + (" or run without -y" if interactive else "")
            raise CatalogError(f"'{query}' matches {len(hits)} installed plugins: {', '.join(p.id for p in hits)}; {hint}")
        return _pick(hits, _installed_line, out, prompt).id
    hit = hits[0]
    if yes:
        return hit.id
    if not interactive:
        raise CatalogError(f"'{query}' matches {hit.id}; pass its exact id, or -y to remove it")
    print(f"  {_installed_line(hit)}", file=out)
    try:
        reply = prompt(f"==> remove {hit.id}? [y/N] ")
    except EOFError:
        reply = ""
    if reply.strip().lower() not in ("y", "yes"):
        raise CatalogError("cancelled")
    return hit.id


def placement_from(args) -> Placement | None:
    for mode in ("after", "before", "replace"):
        if anchor := getattr(args, mode):
            return Placement(mode, anchor, args.bar)
    return None


def cmd_catalog_update(args, app: App) -> int:
    cat = catalog_mod.download(app.paths.catalog_file)
    print(f"catalog updated: {len(cat)} entries -> {app.paths.catalog_file}")
    return 0


def cmd_search(args, app: App) -> int:
    hits = Catalog.load(app.paths.catalog_file).search(args.query, kind=args.kind)
    for e in hits[: args.limit]:
        mark = "✓" if e.verified else " "
        print(f"{mark} {e.id:45} {e.kind:12} ★{e.stars:<5} {e.description[:60]}", file=app.out)
    if len(hits) > args.limit:
        print(f"... {len(hits) - args.limit} more (use --limit)", file=app.out)
    return 0 if hits else 1


def cmd_info(args, app: App) -> int:
    print_entry(lookup(app.paths, args.id), app.style, app.out)
    return 0


def cmd_inspect(args, app: App) -> int:
    entry = resolve_arg(app, args)
    insp = inspect(entry, app.paths, choose_commit(entry, args.newer, args.commit), app.install.shims,
                   desktop=app.desktop.name)
    print(f"{insp.manifest.name} {insp.manifest.version} @ {insp.commit[:12]} ({insp.choice.source})  ({insp.source})")
    print("\n".join(report_lines(insp.report, app.style)))
    return 0


def cmd_prepare(args, app: App) -> int:
    entry = resolve_arg(app, args)
    insp, staged, result = prepare(entry, app.paths, choose_commit(entry, args.newer, args.commit), app.install.shims,
                                   desktop=app.desktop.name)
    print(f"{insp.manifest.name} {insp.manifest.version} @ {insp.commit[:12]} staged at {staged}")
    print("\n".join(report_lines(insp.report, app.style)))
    for rel, n in sorted(result.rewrites.items()):
        print(f"  stripped: {rel} ({n} path{'s' if n > 1 else ''})")
    for key in result.removed_manifest_keys:
        print(f"  stripped: manifest key '{key}'")
    return 0


def cmd_install(args, app: App) -> int:
    opts = InstallOptions(
        newer=args.newer, commit=args.commit, force=args.force, yes=args.yes,
        render=args.render, scale=args.scale, placement=placement_from(args),
        bar=args.bar, no_place=args.no_place,
    )
    app.installer.install_plugin(resolve_arg(app, args), opts)
    return 0


def cmd_remove(args, app: App) -> int:
    plugin_id = resolve_installed(app.installer.removable(), args.id, interactive=sys.stdin.isatty(), yes=args.yes,
                                  out=app.out)
    app.installer.remove_plugin(plugin_id)
    return 0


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


def cmd_update(args, app: App) -> int:
    catalog = catalog_mod.download(app.paths.catalog_file)
    app.installer.update(catalog, args.ids, yes=args.yes)
    return 0


def cmd_open(args, app: App) -> int:
    app.host.ipc("shell", "summon", args.id, "{}")
    return 0


def cmd_host(args, app: App) -> int:
    if args.action == "sync":
        app.sync_host(live=False)
    elif args.action == "start":
        app.sync_host(live=True)
        app.host.start()
    elif args.action == "stop":
        app.host.stop()
    elif args.action == "restart":
        app.sync_host(live=True)
        app.host.restart()
    elif args.action == "enable":
        app.host.enable()
    elif args.action == "disable":
        app.host.disable()
    else:
        if not app.host.active():
            print(f"oalc host: {app.style.host_state(False)}", file=app.out)
            return 1
        print(f"oalc host: {app.style.host_state(True)}", file=app.out)
        for plugin_id, enabled in sorted(app.host.plugins().items()):
            if enabled and not plugin_id.startswith("omarchy."):
                print(f"  {plugin_id}", file=app.out)
    return 0


def cmd_bridge(args, app: App) -> int:
    sock = app.paths.socket
    if args.action == "watch":
        bridge.watch(sock, args.id)
        return 0
    if args.action == "tooltip":
        print(bridge.tooltip(sock, args.id))
        return 0
    if args.action == "click":
        reply = bridge.click(sock, args.id, args.arg)
    else:
        reply = bridge.scroll(sock, args.id, args.arg)
    if not reply.get("ok"):
        print(f"oalc: {args.action} {args.id}: {reply.get('error', 'failed')}", file=sys.stderr)
        return 1
    return 0


def add_commit_options(p: argparse.ArgumentParser) -> None:
    which = p.add_mutually_exclusive_group()
    which.add_argument("--newer", action="store_true", help="use the newer upstream commit the marketplace checked")
    which.add_argument("--commit", help="use this exact commit (not checked by the marketplace)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="oalc", description="Omarchy shell plugins, a la carte, in Waybar.")
    sub = parser.add_subparsers(dest="command", required=True)

    cat = sub.add_parser("catalog", help="manage the local marketplace catalog")
    cat_sub = cat.add_subparsers(dest="catalog_command", required=True)
    cat_sub.add_parser("update", help="download the latest catalog").set_defaults(func=cmd_catalog_update)

    search = sub.add_parser("search", help="search the catalog")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--kind", help="e.g. 'Bar widget', 'Overlay', 'Service', 'Panel'")
    search.add_argument("--limit", type=int, default=25)
    search.set_defaults(func=cmd_search)

    info = sub.add_parser("info", help="show catalog details for a plugin")
    info.add_argument("id")
    info.set_defaults(func=cmd_info)

    for name, func, help_text in [
        ("inspect", cmd_inspect, "fetch a checked commit and report compatibility"),
        ("prepare", cmd_prepare, "fetch, strip Omarchy specifics, and stage without installing"),
    ]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("id")
        add_commit_options(p)
        p.set_defaults(func=func)

    ins = sub.add_parser("install", help="install a plugin into the oalc host and Waybar")
    ins.add_argument("id")
    add_commit_options(ins)
    ins.add_argument("--force", action="store_true", help="install even if it calls Omarchy commands oalc lacks")
    ins.add_argument("-y", "--yes", action="store_true", help="don't ask for confirmation")
    ins.add_argument("--render", choices=["text", "pixel"], help="override the Waybar route")
    ins.add_argument("--scale", type=int, choices=[1, 2, 3], help="pixel route: capture scale")
    where = ins.add_mutually_exclusive_group()
    where.add_argument("--after", metavar="MODULE", help="place the Waybar module after MODULE")
    where.add_argument("--before", metavar="MODULE", help="place it before MODULE")
    where.add_argument("--replace", metavar="MODULE", help="put it where MODULE is (restored on remove)")
    ins.add_argument("--bar", metavar="OUTPUT", help="which bar to edit (output name); default: the first listing MODULE")
    ins.add_argument("--no-place", action="store_true",
                     help="define the Waybar module but don't add it to a modules list")
    ins.set_defaults(func=cmd_install)

    rm = sub.add_parser("remove", help="uninstall a plugin and undo its Waybar edits")
    rm.add_argument("id", help="a plugin id, or words to search installed plugins for")
    rm.add_argument("-y", "--yes", action="store_true", help="don't ask before removing a plugin found by search")
    rm.set_defaults(func=cmd_remove)

    sub.add_parser("list", help="installed plugins").set_defaults(func=cmd_list)

    upd = sub.add_parser("update", help="refresh the catalog and update installed plugins")
    upd.add_argument("ids", nargs="*")
    upd.add_argument("-y", "--yes", action="store_true")
    upd.set_defaults(func=cmd_update)

    op = sub.add_parser("open", help="summon a plugin's panel or overlay (for keybinds)")
    op.add_argument("id")
    op.set_defaults(func=cmd_open)

    host = sub.add_parser("host", help="control oalc-host.service")
    host.add_argument("action", choices=["start", "stop", "restart", "status", "enable", "disable", "sync"])
    host.set_defaults(func=cmd_host)

    br = sub.add_parser("bridge", help="talk to a widget in the host (used by Waybar)")
    br_sub = br.add_subparsers(dest="action", required=True)
    for name in ("watch", "tooltip"):
        br_sub.add_parser(name).add_argument("id")
    click = br_sub.add_parser("click")
    click.add_argument("id")
    click.add_argument("arg", metavar="button", nargs="?", default="left", choices=["left", "middle", "right"])
    scroll = br_sub.add_parser("scroll")
    scroll.add_argument("id")
    scroll.add_argument("arg", metavar="direction", choices=["up", "down"])
    br.set_defaults(func=cmd_bridge)
    return parser


def main(argv: list[str] | None = None, app: App | None = None) -> int:
    args = build_parser().parse_args(argv)
    app = app or App(Paths.from_env(), Install.locate())
    try:
        return args.func(args, app)
    except OutputClosed:
        return 0
    except KeyboardInterrupt:
        return 130
    except ERRORS as exc:
        print(Style.of(sys.stderr).fail(f"oalc: {exc}"), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

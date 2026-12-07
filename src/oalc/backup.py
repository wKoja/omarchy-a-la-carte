from datetime import datetime
from pathlib import Path


def write(path: Path, when: datetime) -> Path:
    """Copy `path` to a new `<name>.oalc-<stamp>` file next to it (`-2`, `-3`… if taken) and return it.

    Each name is created exclusively (O_CREAT|O_EXCL), which never follows a symlink: a link
    planted at a backup name is skipped like any other taken name instead of being written through.
    """
    stamp = f"{path.name}.oalc-{when:%Y%m%d-%H%M%S}"
    data = path.read_bytes()
    target, n = path.with_name(stamp), 2
    while True:
        try:
            with open(target, "xb") as f:
                f.write(data)
            return target
        except FileExistsError:
            target, n = path.with_name(f"{stamp}-{n}"), n + 1

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_shim_behaviour():
    proc = subprocess.run(["bash", ROOT / "tests/shims/run-tests.sh"], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="shellcheck not installed")
def test_shellcheck():
    scripts = sorted(p for p in (ROOT / "host/shims").iterdir() if p.name != "omarchy-shell")
    scripts += [ROOT / "scripts/link-fallbacks", ROOT / "tests/shims/run-tests.sh"]
    proc = subprocess.run(["shellcheck", "-x", "-P", "SCRIPTDIR", "-s", "bash", *scripts], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout


def test_link_fallbacks(tmp_path):
    shims = tmp_path / "shims"
    shutil.copytree(ROOT / "host/shims", shims)
    commands = tmp_path / "commands.txt"
    commands.write_text("# header\nomarchy-menu\nomarchy-shell\n")
    subprocess.run([ROOT / "scripts/link-fallbacks", shims, commands], check=True)
    assert (shims / "omarchy-menu").is_symlink()
    assert (shims / "omarchy-menu").readlink() == Path("_fallback")
    assert not (shims / "omarchy-shell").is_symlink()

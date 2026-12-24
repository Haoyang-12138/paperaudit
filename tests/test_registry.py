"""Every module that registers a detector is imported by the package, so real runs use the same
detectors as the tests (a module once registered only when a test imported it)."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "paperaudit"


def test_registered_detectors_do_not_depend_on_test_imports() -> None:
    declared = set()
    for p in SRC.rglob("*.py"):
        text = p.read_text("utf-8")
        if "@register" in text:
            declared |= set(re.findall(r'^\s+id = "([^"]+)"', text, re.MULTILINE))
    code = ("import paperaudit.pipeline\nfrom paperaudit.detectors import all_detectors\n"
            "print('\\n'.join(sorted(all_detectors())))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.split()
    assert declared and declared <= set(out), sorted(declared - set(out))

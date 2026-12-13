"""Offline checks for plain-text lyrics, time validation and enhanced LRC."""

import sys
from pathlib import Path
import gi

gi.require_version("Gtk", "4.0")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/lyrics-app"))
from timing import Draft, stamp

assert stamp(6000099) == "100:00.099"
for invalid in (" ", "[00:00.21]test", "abc<", "a" * 8192):
    try:
        Draft(invalid, True)
        raise AssertionError(invalid)
    except ValueError:
        pass
d = Draft("  Ocean   blue\n\n星の光", True)
for t in [102, 601, 1500, 2000, 3500]:
    d.tap(t)
assert (
    d.lrc()
    == "[00:00.102]<00:00.102>Ocean   <00:00.601>blue<00:01.500>\n[00:02.000]<00:02.000>星の光<00:03.500>\n"
)
d = Draft("One line\nAnother", False)
d.tap(0)
for invalid in (-1, 0):
    try:
        d.tap(invalid)
        raise AssertionError(invalid)
    except ValueError:
        pass
d.tap(60001)
assert d.lrc() == "[00:00.000]One line\n[01:00.001]Another\n"
print("PASS word and line serialization, Unicode, whitespace and invalid taps")

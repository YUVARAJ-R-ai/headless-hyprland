"""Starts a real hidden desktop (needs the programs named in hidden_desktop.py; skipped without them)."""
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "hidden_desktop.py"
NEEDS = ("Hyprland", "hyprctl", "cage", "dbus-run-session", "grim", "wtype")


@unittest.skipUnless(all(map(shutil.which, NEEDS)), "needs " + ", ".join(NEEDS))
class HiddenDesktop(unittest.TestCase):
    def test_a_run(self):
        with tempfile.TemporaryDirectory() as d:
            shot = pathlib.Path(d) / "a.png"
            r = subprocess.run([sys.executable, str(TOOL), "--size", "1280x800", "--start", "echo WARN $HOME; systemctl poweroff; sleep 30",
                                f"shot:{shot}", "log", "blocked"], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(struct.unpack(">II", shot.read_bytes()[16:24]), (1280, 800))
            self.assertIn("systemctl poweroff", r.stdout)                      # a stand-in noted it
            home = next(l for l in r.stdout.splitlines() if l.startswith("WARN")).split()[1]
            self.assertFalse(pathlib.Path(home).exists())                      # an own home, and gone afterwards


if __name__ == "__main__":
    unittest.main()

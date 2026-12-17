#!/usr/bin/env python3
"""Checks the finished app before it is published:

  1. it passes its own check (everything it needs is inside it);
  2. none of the program's own files travel inside it as Python (they must be in it compiled only);
  3. it runs the program: a copy of the program it carries starts, builds the Radar and a report (smoke.py --app).

    python check_app.py <source folder> <mac|windows> <baseline file>
Prints only yes/no and counts.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
src, plat, baseline = os.path.abspath(sys.argv[1]), sys.argv[2], os.path.abspath(sys.argv[3])
if plat == "mac":
    exe = os.path.abspath(os.path.join("dist", "Research Desk.app", "Contents", "MacOS", "Research Desk"))
    inside = os.path.abspath(os.path.join("dist", "Research Desk.app", "Contents", "Frameworks", "program"))
else:
    exe = os.path.abspath(os.path.join("dist", "Research Desk", "Research Desk.exe" if plat == "windows" else "Research Desk"))
    inside = os.path.abspath(os.path.join("dist", "Research Desk", "_internal", "program"))
tmp = tempfile.mkdtemp()
quiet = open(os.devnull, "w")
kw = {"creationflags": 0x08000000} if plat == "windows" else {}
ok = True

note = os.path.join(tmp, "selftest.txt")
env = dict(os.environ, RD_SELFTEST_OUT=note, RD_NO_INSTALL="1")
code = subprocess.run([exe, "--selftest"], env=env, stdout=quiet, stderr=quiet, timeout=600, **kw).returncode
lines = open(note).read().splitlines() if os.path.exists(note) else []
print("own check: %s (%s)" % ("passed" if code == 0 else "FAILED", "; ".join(l for l in lines if l.startswith(("built in", "program")))))
ok = ok and code == 0

ours = set(os.path.basename(f)[:-3] for f in glob.glob(os.path.join(src, "*.py")))
listing = subprocess.run([sys.executable, "-m", "PyInstaller.utils.cliutils.archive_viewer", "--list", "--recursive", exe],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode("utf-8", "replace")
names = set()
for line in listing.splitlines():
    for part in line.replace(",", " ").split():
        part = part.strip("'\"()[]")
        if part and "." not in part and "/" not in part and "\\" not in part:
            names.add(part)                            # a top-level module name, as a program file would appear
leaked = sorted(n for n in ours if n in names and n != "desk_frozen")
print("program files inside the app as Python: %d (archive entries read: %d)" % (len(leaked), len(listing.splitlines())))
ok = ok and not leaked and len(listing.splitlines()) > 50

prog = os.path.join(tmp, "program")
shutil.copytree(inside, prog, symlinks=False)
readable = [os.path.relpath(os.path.join(d, f), prog) for d, _, fs in os.walk(prog) for f in fs
            if f.endswith((".py", ".pyc", ".pyx", ".c")) and os.path.relpath(os.path.join(d, f), prog) != "run_server.py"]
print("readable program files in the app: %d" % len(readable))
ok = ok and not readable
code = subprocess.run([sys.executable, os.path.join(HERE, "smoke.py"), prog, "--app", exe, "--compare", baseline]).returncode
ok = ok and code == 0
print("app check: %s" % ("passed" if ok else "FAILED"))
sys.exit(0 if ok else 1)

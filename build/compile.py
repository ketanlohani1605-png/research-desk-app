#!/usr/bin/env python3
"""Turns the program's Python files into compiled modules, so the app carries no readable source.

    python compile.py <source folder> <output folder>

Nothing from the source is printed: only counts, so a public build log shows nothing of the program.
"""
import glob
import os
import shutil
import subprocess
import sys

KEEP_AS_TEXT = ("desk_frozen.py",)                      # the app's entry point: the builder needs it as text
LEAVE_OUT = ("test_", "build_", "conftest", "desk_release", "desk_gate")
DOCS = ("README.md", "README_ANALYST.md", "README_MULTIBAGGER.md", "REFRESH_RUNBOOK.md")
KEEP_FOLDERS = ("desk_ui", "market_lists")            # everything else in a folder is for developers or the owner
DROP_ENDINGS = (".command", ".bat", ".vbs", ".sh", ".pyx")
DROP_FILES = ("requirements.txt", "sample_research_note.html")


def main(src, out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    shutil.copytree(src, out, ignore=shutil.ignore_patterns(".git", ".github", "__pycache__", "test_*", "ui_src", "*.pyc"))
    os.chdir(out)
    mods = [f for f in sorted(glob.glob("*.py")) if f not in KEEP_AS_TEXT and not f.startswith(LEAVE_OUT)]
    for f in glob.glob("*.py"):
        if f.startswith(LEAVE_OUT):
            os.remove(f)
    setup = ("from setuptools import setup, Extension\nfrom Cython.Build import cythonize\nimport sys\n"
             "mods = %r\n"
             "ext = cythonize([Extension(m[:-3], [m]) for m in mods], quiet=True, nthreads=0,\n"
             "    compiler_directives={'language_level': '3', 'binding': True, 'annotation_typing': False})\n"
             "setup(name='rd', ext_modules=ext, script_args=['-q', 'build_ext', '--inplace', '-j', '%d'])\n" % (mods, os.cpu_count() or 2))
    with open("_rd_setup.py", "w", encoding="utf-8") as fh:
        fh.write(setup)
    env = dict(os.environ)
    if sys.platform == "darwin":
        env.setdefault("CFLAGS", "-O1 -w")
    elif not sys.platform.startswith("win"):
        env.setdefault("CFLAGS", "-O1 -w")
    with open(os.devnull, "w") as quiet:                 # compiler output can quote the source: never show it
        code = subprocess.run([sys.executable, "_rd_setup.py"], stdout=quiet, stderr=quiet, env=env).returncode
    built = 0
    for m in mods:
        base = m[:-3]
        done = glob.glob(base + ".*.so") + glob.glob(base + ".*.pyd") + glob.glob(base + ".so") + glob.glob(base + ".pyd")
        if done:
            built += 1
            os.remove(m)
        for junk in (base + ".c",):
            if os.path.exists(junk):
                os.remove(junk)
    shutil.rmtree("build", ignore_errors=True)
    os.remove("_rd_setup.py")
    with open("run_server.py", "w", encoding="utf-8") as fh:
        fh.write("import os\nimport sys\n"
                 "if sys.stdout is None:\n    sys.stdout = open(os.devnull, 'w')\n"
                 "if sys.stderr is None:\n    sys.stderr = open(os.devnull, 'w')\n"
                 "import uvicorn\nimport research_server as rs\n"
                 "uvicorn.run(rs.app, host='127.0.0.1', port=int(os.environ.get('RP_PORT', '8765')), log_level='warning')\n")
    for f in KEEP_AS_TEXT + DOCS:                      # the launcher travels in the app itself; notes stay home
        if os.path.exists(f):
            os.remove(f)
    # Only what the program needs at run time travels: its own folders on a short list, and no scripts or notes.
    for d in os.listdir("."):
        if os.path.isdir(d) and d not in KEEP_FOLDERS:
            shutil.rmtree(d)
        elif os.path.isfile(d) and (d.startswith(".") or d.endswith(DROP_ENDINGS) or d in DROP_FILES):
            os.remove(d)
    stray = [os.path.join(dp, f) for dp, _, fs in os.walk(".") for f in fs
             if f.endswith((".py", ".pyc", ".pyx", ".c")) and os.path.join(dp, f) != os.path.join(".", "run_server.py")]
    if stray:
        print("readable program files left: %d" % len(stray))
        return 1
    left = len([f for f in glob.glob("*.py") if f != "run_server.py"])
    print("modules: %d   compiled: %d   left as text: %d   builder exit: %d" % (len(mods), built, left, code))
    return 0 if built == len(mods) else 1


if __name__ == "__main__":
    sys.exit(main(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])))

#!/usr/bin/env python3
"""Packs the compiled program and its window into the app people download.

    python pack.py <source folder> <compiled folder> <version> <mac|windows>

Writes dist/Research-Desk-<platform>.zip and its .sha256 next to it. Prints only counts, never anything of the program.
"""
import ast
import glob
import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP = ("test_", "build_", "conftest", "desk_release", "desk_gate")


def program_names(src):
    return set(os.path.basename(f)[:-3] for f in glob.glob(os.path.join(src, "*.py")))


def imports_file(src, gen):
    """Every module the program imports, written as plain import lines so the builder packs them. The program itself
    is compiled and travels as data, so the builder cannot read its imports."""
    ours = program_names(src) | {"desk_launcher", "_rd_imports"}
    found = set()
    for f in sorted(glob.glob(os.path.join(src, "*.py"))):
        if os.path.basename(f).startswith(SKIP):
            continue
        try:
            tree = ast.parse(open(f, encoding="utf-8").read())
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module)
                found.update(node.module + "." + a.name for a in node.names if a.name != "*")
    keep = sorted(m for m in found if m.split(".")[0] not in ours and m.split(".")[0] != "__future__")
    os.makedirs(gen, exist_ok=True)
    with open(os.path.join(gen, "_rd_imports.py"), "w", encoding="utf-8") as fh:
        fh.write("# Generated at build time: modules the compiled program imports.\n")
        for m in keep:
            fh.write("try:\n    import %s  # noqa\nexcept Exception:\n    pass\n" % m)
    return len(keep)


def runtime_id(gen, plat):
    """Which runtime the app carries. The compiled program depends only on the Python minor version; the rest decides
    whether a newer program may be fetched alone or the whole app has to come again."""
    import importlib.metadata as md
    h = hashlib.sha256()
    h.update(("%d.%d %s\n" % (sys.version_info[0], sys.version_info[1], plat)).encode())
    for dist in ("numpy", "pandas", "scipy", "statsmodels", "pyarrow", "pydantic", "pywebview"):
        try:
            h.update(("%s %s\n" % (dist, ".".join(md.version(dist).split(".")[:2]))).encode())
        except Exception:
            h.update(("%s none\n" % dist).encode())
    for f in (os.path.join(gen, "desk_frozen.py"), os.path.join(gen, "_rd_imports.py"), os.path.abspath(__file__)):
        with open(f, "rb") as fh:
            h.update(hashlib.sha256(fh.read()).digest())
    return h.hexdigest()[:16]


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    with open(path + ".sha256", "w") as fh:
        fh.write(h.hexdigest() + "\n")


def run(cmd, **kw):
    with open(os.devnull, "w") as quiet:
        return subprocess.run(cmd, stdout=quiet, stderr=quiet, **kw).returncode


def main(src, out, version, plat):
    src, out = os.path.abspath(src), os.path.abspath(out)
    gen = os.path.join(HERE, "gen")
    shutil.rmtree(gen, ignore_errors=True)
    n = imports_file(src, gen)
    shutil.copyfile(os.path.join(src, "desk_frozen.py"), os.path.join(gen, "desk_frozen.py"))   # entry, away from the program
    with open(os.path.join(out, "app_version.txt"), "w", encoding="utf-8") as fh:
        fh.write(version + "\n")
    rid = runtime_id(gen, plat)
    with open(os.path.join(gen, "runtime.txt"), "w", encoding="utf-8") as fh:
        fh.write(rid + "\n")
    sep = os.pathsep
    args = ["--noconfirm", "--clean", "--windowed", "--name", "Research Desk",
            "--distpath", "dist", "--workpath", "pyi_work", "--specpath", "pyi_work",
            "--paths", gen, "--hidden-import", "_rd_imports",
            "--collect-all", "webview", "--collect-submodules", "uvicorn", "--collect-data", "certifi",
            "--add-data", out + sep + "program", "--add-data", os.path.join(gen, "runtime.txt") + sep + "."]
    for mod in ("pkg_resources", "Cython", "pytest", "IPython", "tkinter", "matplotlib", "PyInstaller", "polars"):
        args += ["--exclude-module", mod]            # developer tools, never used by the app
    for mod in ("pdfminer", "pdfplumber", "pypdfium2"):
        try:
            __import__(mod)
            args += ["--collect-data", mod]
        except Exception:
            pass
    if plat == "mac":
        args += ["--icon", os.path.join(src, "mac", "app_bundle", "Contents", "Resources", "icon.icns"),
                 "--osx-bundle-identifier", "com.shrinidhiquants.researchdesk"]
        for h in ("AppKit", "Foundation", "WebKit", "Quartz", "Security", "UniformTypeIdentifiers", "PyObjCTools.AppHelper"):
            args += ["--hidden-import", h]
    elif plat == "windows":
        args += ["--icon", os.path.join(src, "windows", "icon.ico"),
                 "--collect-all", "clr_loader", "--collect-all", "pythonnet", "--hidden-import", "clr"]
    args.append(os.path.join(gen, "desk_frozen.py"))
    code = run([sys.executable, "-m", "PyInstaller"] + args)
    print("imports listed: %d   builder exit: %d" % (n, code))
    if code:
        return 1
    os.makedirs("release", exist_ok=True)
    if plat == "mac":
        app = os.path.join("dist", "Research Desk.app")
        info = os.path.join(app, "Contents", "Info.plist")
        with open(info, "rb") as fh:
            pl = plistlib.load(fh)
        pl.update({"CFBundleShortVersionString": version, "CFBundleVersion": version, "CFBundleDisplayName": "Research Desk",
                   "CFBundleName": "Research Desk", "LSApplicationCategoryType": "public.app-category.finance",
                   "LSMinimumSystemVersion": "11.0", "NSHumanReadableCopyright": "Shrinidhi Quant",
                   "NSHighResolutionCapable": True})
        with open(info, "wb") as fh:
            plistlib.dump(pl, fh)
        signed = run(["codesign", "--force", "--deep", "--sign", "-", app]) == 0 and \
            run(["codesign", "--verify", "--deep", "--strict", app]) == 0
        print("sealed: %s" % signed)
        if not signed:
            return 1
        z = os.path.join("release", "Research-Desk-mac.zip")
        if run(["/usr/bin/ditto", "-c", "-k", "--keepParent", app, z]):
            return 1
    else:
        folder = os.path.join("dist", "Research Desk")
        z = os.path.join("release", "Research-Desk-%s.zip" % plat)
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for d, _, names in os.walk(folder):
                for name in names:
                    p = os.path.join(d, name)
                    zf.write(p, os.path.relpath(p, "dist"))
    sha_file(z)
    pz = os.path.join("release", "program-%s.zip" % plat)              # the program alone, for updates
    with zipfile.ZipFile(pz, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for d, _, names in os.walk(out):
            for name in names:
                p = os.path.join(d, name)
                zf.write(p, os.path.relpath(p, out))
    sha_file(pz)
    with open(os.path.join("release", "runtime-%s.txt" % plat), "w") as fh:
        fh.write(rid + "\n")
    print("packed: %s %.0f MB, %s %.0f MB, runtime %s" % (os.path.basename(z), os.path.getsize(z) / 1048576.0,
                                                         os.path.basename(pz), os.path.getsize(pz) / 1048576.0, rid))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))

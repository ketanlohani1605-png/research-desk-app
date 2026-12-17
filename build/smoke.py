#!/usr/bin/env python3
"""Starts the compiled program, builds the Radar and one report for a made-up company, and checks that nothing broke.

    python smoke.py <program folder> [--app <app binary>] [--save <file>] [--compare <file>]

--app runs the program with the finished app instead of this Python (the app stands in for Python).
--save writes which report stages failed (a baseline); --compare fails when the app fails a stage the baseline passed.
Prints only yes/no, counts and timings, never anything of the program, so a public build log shows nothing.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

import shutil

args = sys.argv[1:]
tmp = tempfile.mkdtemp()
prog = os.path.join(tmp, "program")                    # a copy, so nothing the run writes ends up in the app
shutil.copytree(os.path.abspath(args[0]), prog, symlinks=False)
opt = dict(zip(args[1::2], args[2::2]))
runner = [opt["--app"]] if "--app" in opt else [sys.executable]
port = "9791" if "--app" not in opt else "9792"
base = "http://127.0.0.1:" + port
env = dict(os.environ, RP_PORT=port, RP_DATA_DIR=os.path.join(tmp, "data"), RP_NO_PRICE_REFRESH="1", PYTHONUNBUFFERED="1")
if "--app" in opt:
    env["RD_BUNDLED"] = "1"
os.makedirs(env["RP_DATA_DIR"])
quiet = open(os.path.join(tmp, "server.log"), "w")
kw = {"creationflags": 0x08000000} if sys.platform.startswith("win") else {}


def get(path, timeout=600):
    return urllib.request.urlopen(base + path, timeout=timeout).read()


def post(path, body, timeout=600):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


ok = False
p = subprocess.Popen(runner + ["run_server.py"], cwd=prog, env=env, stdout=quiet, stderr=quiet, **kw)
try:
    t0 = time.time()
    while time.time() - t0 < 300 and p.poll() is None:
        try:
            if urllib.request.urlopen(base + "/radar", timeout=5).status == 200:
                ok = True
                break
        except Exception:
            time.sleep(2)
    print("server answered: %s after %.0fs" % (ok, time.time() - t0))
    if ok:
        t1 = time.time()
        ok = len(get("/api/radar")) > 1000
        print("radar built: %s in %.0fs" % (ok, time.time() - t1))
    if ok:
        made = os.path.join(tmp, "demo.json")
        code = ("import json, analyst_demo\n"
                "open(%r, 'w').write(json.dumps(analyst_demo.demo_payload()))\n" % made)
        subprocess.run(runner + ["-c", code], cwd=prog, env=env, stdout=quiet, stderr=quiet, timeout=300, **kw)
        body = json.load(open(made))
        body["fetch_ar"] = False
        t2 = time.time()
        rid = post("/api/analyze", body).get("id")
        rep = {}
        while time.time() - t2 < 600:
            rep = json.loads(get("/api/report/" + rid))
            if not rep.get("pending") and (rep.get("enriched_at") or time.time() - t2 > 120):
                break
            time.sleep(3)
        failed = sorted(set("%s / %s" % (e.get("stage", "?"), str(e.get("error", "")).split(":")[0])
                            for e in rep.get("stage_errors") or []))

        def paths(o, pre="", depth=0):
            out = set()
            if isinstance(o, dict) and depth < 5:
                for k, v in o.items():
                    out.add(pre + "/" + str(k))
                    out |= paths(v, pre + "/" + str(k), depth + 1)
            return out
        shape = sorted(paths(rep))
        print("report built: %s in %.0fs, sections: %d, stages that failed: %d" % (
            bool(rep.get("name")), time.time() - t2, len(rep), len(failed)))
        ok = bool(rep.get("name")) and len(rep) > 20
        if "--save" in opt:
            json.dump({"failed": failed, "shape": shape}, open(opt["--save"], "w"))
        if "--compare" in opt:
            before = json.load(open(opt["--compare"]))
            new = [f for f in failed if f not in set(before.get("failed") or [])]
            gone = [x for x in before.get("shape") or [] if x not in set(shape)]
            print("stages that fail only in the app: %d   report parts missing in the app: %d of %d" % (
                len(new), len(gone), len(before.get("shape") or [])))
            ok = ok and not new and not gone
finally:
    p.terminate()
    try:
        p.wait(timeout=20)
    except Exception:
        p.kill()
print("smoke: %s" % ("passed" if ok else "FAILED"))
sys.exit(0 if ok else 1)

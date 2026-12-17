#!/usr/bin/env python3
"""Starts the compiled program and checks that it answers. Prints only yes/no and timings."""
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

out = os.path.abspath(sys.argv[1])
env = dict(os.environ, RP_PORT="9791", RP_DATA_DIR=tempfile.mkdtemp(), RP_NO_PRICE_REFRESH="1")
with open(os.devnull, "w") as quiet:
    p = subprocess.Popen([sys.executable, "run_server.py"], cwd=out, env=env, stdout=quiet, stderr=quiet)
ok, t0 = False, time.time()
try:
    while time.time() - t0 < 240 and p.poll() is None:
        try:
            if urllib.request.urlopen("http://127.0.0.1:9791/radar", timeout=5).status == 200:
                ok = True
                break
        except Exception:
            time.sleep(2)
    print("server answered: %s after %.0fs" % (ok, time.time() - t0))
    if ok:
        t1 = time.time()
        n = len(urllib.request.urlopen("http://127.0.0.1:9791/api/radar", timeout=600).read())
        print("radar built: %s in %.0fs" % (n > 1000, time.time() - t1))
        ok = n > 1000
finally:
    p.terminate()
sys.exit(0 if ok else 1)

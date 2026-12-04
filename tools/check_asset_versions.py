#!/usr/bin/env python3
"""check_asset_versions.py - ?v= in index.html must equal the manifest version.

Why this is a gate and not a habit: the parameter is what evicts app.js and
style.css from the browser cache. If it stays behind, an upgrade ships new code
that no returning browser ever loads, and the symptom is not an error - it is
"the new feature is missing". That was a real release here.
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "src", "fn-pvepanel", "manifest")
INDEX = os.path.join(ROOT, "src", "fn-pvepanel", "app", "web", "index.html")

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print("  ok   " + name)
    else:
        print("  FAIL " + name + (" - " + detail if detail else ""))
        FAILS.append(name)


ver = None
for line in io.open(MANIFEST, encoding="utf-8"):
    if line.strip().startswith("version") and "=" in line:
        ver = line.split("=", 1)[1].strip()
        break
check("manifest declares a version", bool(ver), repr(ver))

html = io.open(INDEX, encoding="utf-8").read()
found = re.findall(r"\?v=([0-9][^\"']*)", html)
check("index.html carries cache parameters", bool(found), str(len(found)))

bad = sorted({v for v in found if v != ver})
check("every ?v= equals the manifest version", not bad,
      "manifest=%s, index.html has %s" % (ver, bad))

# A handful of assets, but each one matters: a stale api.js silently keeps an
# old endpoint table, a stale style.css keeps old layout.
for asset in ("style.css", "js/app.js", "js/api.js", "js/i18n.js"):
    tagged = re.search(re.escape("./" + asset) + r"\?v=" + re.escape(ver or "-"), html)
    check("  %s tagged with %s" % (asset, ver), bool(tagged))

print("")
if FAILS:
    print("FAILED: " + ", ".join(FAILS))
    sys.exit(1)
print("RESULT: PASS - asset cache versions")

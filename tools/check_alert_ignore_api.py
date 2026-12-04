#!/usr/bin/env python3
"""check_alert_ignore_api.py - exercise /api/alerts/ignore over real HTTP.

The unit test proves the rules; this proves the route is wired to them. Two
things only show up here:

  * the masked-secret incident must not come back - ignoring one alert must
    leave the stored channel key intact, even though the page holds "__SET__";
  * an unknown server / a forbidden key must be refused, not silently stored,
    otherwise the config accumulates ignore entries that mute nothing.
"""
import json
import os
import sys
import threading
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(HERE)
SERVER_DIR = os.path.join(PROJECT_DIR, "src", "fn-pvepanel", "app", "server")
sys.path.insert(0, SERVER_DIR)

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print("  ok   " + name)
    else:
        print("  FAIL " + name + (" - " + detail if detail else ""))
        FAILS.append(name)


def temp_dir(name):
    d = os.path.join(PROJECT_DIR, "tmp", "_unit", name)
    os.makedirs(d, exist_ok=True)
    return d


vardir = temp_dir("alert-ignore-api")
for fn in ("config.json", "servers.json"):
    p = os.path.join(vardir, fn)
    if os.path.exists(p):
        os.remove(p)

# Pre-seed a channel with a secret, to prove the ignore write cannot clobber it.
with open(os.path.join(vardir, "config.json"), "w", encoding="utf-8") as f:
    json.dump({
        "notify_channels": [{
            "id": "ch1", "name": "bark", "type": "bark", "enabled": True,
            "config": {"server": "http://example.invalid", "key": "REALKEY123"},
        }],
        "lang": "zh",
    }, f)
with open(os.path.join(vardir, "servers.json"), "w", encoding="utf-8") as f:
    json.dump({"servers": [
        {"id": "srv-chin", "name": "Chin", "host": "127.0.0.1", "port": 8006,
         "token": "root@pam!t=0000", "enabled": True},
    ]}, f)

os.environ["TRIM_PKGVAR"] = vardir
os.environ["PVEPANEL_PORT"] = "39321"
os.environ["PVEPANEL_LISTEN"] = "127.0.0.1"
os.environ["PVEPANEL_VERSION"] = "0.0.0-test"

import pvepanel  # noqa: E402

BASE = "http://127.0.0.1:39321"


def start():
    import http.server
    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 39321), pvepanel.Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


def post(path, body):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except Exception:
            return {"ok": False, "error": "HTTP %d" % e.code}


httpd = start()
try:
    print("[API] ignore / restore")

    r = post("/api/alerts/ignore",
             {"server": "srv-chin", "key": "backup_missing", "ignore": True})
    check("ignore accepted", r.get("ok") is True, json.dumps(r, ensure_ascii=False)[:200])
    check("state stored",
          (r.get("ignored_alerts") or {}).get("srv-chin") == ["backup_missing"],
          str(r.get("ignored_alerts")))

    # The incident that must never repeat: the channel secret survives.
    cfg = json.load(open(os.path.join(vardir, "config.json"), encoding="utf-8"))
    key = ((cfg.get("notify_channels") or [{}])[0] or {}).get("config", {}).get("key")
    check("channel secret untouched", key == "REALKEY123", repr(key))

    r = post("/api/alerts/ignore",
             {"server": "srv-chin", "key": "backup_missing", "ignore": False})
    check("restore accepted", r.get("ok") is True)
    check("state cleared", not (r.get("ignored_alerts") or {}).get("srv-chin"),
          str(r.get("ignored_alerts")))

    print("[API] refusals")

    r = post("/api/alerts/ignore",
             {"server": "nope", "key": "backup_missing", "ignore": True})
    check("unknown server refused", r.get("ok") is False, json.dumps(r, ensure_ascii=False)[:150])

    r = post("/api/alerts/ignore",
             {"server": "srv-chin", "key": "no_quorum", "ignore": True})
    check("no_quorum cannot be muted", r.get("ok") is False)
    cfg = json.load(open(os.path.join(vardir, "config.json"), encoding="utf-8"))
    check("refused key was not persisted",
          not (cfg.get("ignored_alerts") or {}).get("srv-chin"),
          str(cfg.get("ignored_alerts")))

    r = post("/api/alerts/ignore", {"key": "backup_missing", "ignore": True})
    check("missing server refused", r.get("ok") is False)

    r = post("/api/alerts/ignore", {"server": "srv-chin", "ignore": True})
    check("missing key refused", r.get("ok") is False)

    print("[API] idempotence")

    for _ in range(2):
        r = post("/api/alerts/ignore",
                 {"server": "srv-chin", "key": "disk_temp", "ignore": True})
    check("double ignore does not duplicate",
          (r.get("ignored_alerts") or {}).get("srv-chin") == ["disk_temp"],
          str(r.get("ignored_alerts")))

    for _ in range(2):
        r = post("/api/alerts/ignore",
                 {"server": "srv-chin", "key": "disk_temp", "ignore": False})
    check("double restore is harmless", not (r.get("ignored_alerts") or {}).get("srv-chin"),
          str(r.get("ignored_alerts")))
finally:
    httpd.shutdown()

print("")
if FAILS:
    print("FAILED: " + ", ".join(FAILS))
    sys.exit(1)
print("RESULT: PASS - alert ignore endpoint")

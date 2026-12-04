#!/usr/bin/env python3
"""test_alert_ignore.py - the "stop warning me about this" contract.

Three rules, each of which has an obvious wrong implementation:

1. **服务端过滤，不是前端隐藏.** The notifier consumes the same `snap["alerts"]`
   the page renders, so filtering has to happen in the collector. If the page
   hid the row and the snapshot still carried it, the phone would keep buzzing.
2. **忽略不等于修好.** The count of muted alerts has to travel with the
   snapshot; otherwise the card says "暂无异常" while nine guests still have no
   backup, and the user never learns the condition is still there.
3. **不能整份设置回传.** Ignoring one row must not echo the masked channel
   secrets back as if they were new values. That failure already happened once
   in this project, so the endpoint takes (server, key, ignore) and nothing else.

Run with the bundled interpreter:

  C:\\Users\\PVE\\.dsh\\dsh-runtimes\\...\\python.exe tools\\test_alert_ignore.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(HERE)
SERVER_DIR = os.path.join(PROJECT_DIR, "src", "fn-pvepanel", "app", "server")
sys.path.insert(0, SERVER_DIR)

import store as store_mod  # noqa: E402
from collector import Collector  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print("  ok   " + name)
    else:
        print("  FAIL " + name + (" - " + detail if detail else ""))
        FAILS.append(name)


# --------------------------------------------------------------- normalisation
print("[UNIT] ignored_alerts_map")
check("empty stays empty", store_mod.ignored_alerts_map(None) == {})
check("non-dict rejected", store_mod.ignored_alerts_map(["a"]) == {})
check("list of keys kept",
      store_mod.ignored_alerts_map({"s1": ["backup_missing"]}) ==
      {"s1": ["backup_missing"]})
check("duplicates collapsed",
      store_mod.ignored_alerts_map({"s1": ["a", "a", "b"]}) == {"s1": ["a", "b"]})
check("blank keys dropped",
      store_mod.ignored_alerts_map({"s1": ["", "  ", "a"]}) == {"s1": ["a"]})
check("server with no keys dropped",
      store_mod.ignored_alerts_map({"s1": [], "s2": ["a"]}) == {"s2": ["a"]})
check("blank server id dropped",
      store_mod.ignored_alerts_map({"": ["a"]}) == {})

# ---------------------------------------------------------------- the filter
print("[UNIT] Collector._visible_alerts")


class _Stub:
    """Only _visible_alerts is exercised; nothing here touches PVE."""

    _visible_alerts = Collector._visible_alerts


stub = _Stub()
alerts = [
    {"level": "warn", "key": "backup_missing", "detail": "9 台未被覆盖"},
    {"level": "err", "key": "storage_high", "detail": "local 92%"},
    {"level": "warn", "key": "backup_missing", "detail": "second row"},
]

kept, hidden = stub._visible_alerts(alerts, [])
check("nothing ignored -> everything kept", len(kept) == 3, str(len(kept)))
check("nothing ignored -> no hidden map", hidden == {}, str(hidden))

kept, hidden = stub._visible_alerts(alerts, ["backup_missing"])
check("ignored key removed", all(a["key"] != "backup_missing" for a in kept))
check("other keys survive", [a["key"] for a in kept] == ["storage_high"])
check("hidden count is per key, not per row", hidden == {"backup_missing": 2}, str(hidden))

kept, hidden = stub._visible_alerts(alerts, ["storage_high", "backup_missing"])
check("ignoring everything leaves nothing", kept == [])
check("hidden counts both", hidden.get("backup_missing") == 2
      and hidden.get("storage_high") == 1, str(hidden))

kept, hidden = stub._visible_alerts(alerts, ["not_a_real_key"])
check("unknown ignore key is harmless", len(kept) == 3, str(len(kept)))

# ------------------------------------------------ per-server isolation + write
print("[UNIT] Store: per-server ignore state")


class _Log:
    def __call__(self, msg):
        pass


def temp_var_dir(name):
    """A directory inside the workspace: Windows sandboxes refuse mkdtemp paths."""
    d = os.path.join(PROJECT_DIR, "tmp", "_unit", name)
    os.makedirs(d, exist_ok=True)
    return d


vardir = temp_var_dir("alert-ignore")
for fn in ("config.json", "servers.json"):
    p = os.path.join(vardir, fn)
    if os.path.exists(p):
        os.remove(p)

st = store_mod.Store(vardir, _Log())
check("ignores default to empty", st.settings().get("ignored_alerts") == {})

st.update({"ignored_alerts": {"chin": ["backup_missing"]}})
check("write persists",
      st.settings()["ignored_alerts"] == {"chin": ["backup_missing"]},
      str(st.settings().get("ignored_alerts")))

st.update({"ignored_alerts": {"chin": ["backup_missing"], "tiger": ["disk_temp"]}})
check("second server kept separate",
      st.settings()["ignored_alerts"] ==
      {"chin": ["backup_missing"], "tiger": ["disk_temp"]})

st.update({"ignored_alerts": {"chin": []}})
check("removing the last key drops the server entry",
      st.settings()["ignored_alerts"] == {},
      str(st.settings().get("ignored_alerts")))

# 整份替换，不是逐键合并：否则「恢复」永远删不掉条目。
st.update({"ignored_alerts": {"chin": ["disk_temp"]}})
check("replace, not merge",
      st.settings()["ignored_alerts"] == {"chin": ["disk_temp"]},
      str(st.settings().get("ignored_alerts")))

# 落盘后重新读一遍，确认不是只改了内存。
st2 = store_mod.Store(vardir, _Log())
check("survives a restart",
      st2.settings()["ignored_alerts"] == {"chin": ["disk_temp"]},
      str(st2.settings().get("ignored_alerts")))

# 坏文件当空，不能让整页报错。
with open(os.path.join(vardir, "config.json"), "w", encoding="utf-8") as f:
    json.dump({"ignored_alerts": "not-a-dict"}, f)
st3 = store_mod.Store(vardir, _Log())
check("corrupt value degrades to empty",
      st3.settings()["ignored_alerts"] == {},
      str(st3.settings().get("ignored_alerts")))

# ------------------------------------------------------------ endpoint contract
print("[UNIT] endpoint whitelist and reachability")

with open(os.path.join(SERVER_DIR, "pvepanel.py"), encoding="utf-8") as f:
    src = f.read()

check("route registered", '"/api/alerts/ignore"' in src)
check("whitelist contains backup_missing",
      '"backup_missing"' in src.split("IGNORABLE_ALERTS = (")[1].split(")")[0])
check("perm is not ignorable",
      '"perm"' not in src.split("IGNORABLE_ALERTS = (")[1].split(")")[0])
check("no_quorum is not ignorable",
      '"no_quorum"' not in src.split("IGNORABLE_ALERTS = (")[1].split(")")[0])

# 前端白名单必须与服务端一致，否则会出现「有按钮但点了被拒」。
with open(os.path.join(PROJECT_DIR, "src", "fn-pvepanel", "app", "web", "js",
                       "app.js"), encoding="utf-8") as f:
    js = f.read()
js_block = js.split("const IGNORABLE_ALERTS = [")[1].split("];")[0]
py_block = src.split("IGNORABLE_ALERTS = (")[1].split(")")[0]
py_keys = [k.strip().strip('"') for k in py_block.split(",") if k.strip()]
js_keys = [k.strip().strip('"') for k in js_block.split(",") if k.strip()]
check("front-end list matches back-end", sorted(js_keys) == sorted(py_keys),
      "js=%s py=%s" % (sorted(js_keys), sorted(py_keys)))

# 忽略必须走窄接口，不能整份回传 settings。
check("front-end uses the narrow endpoint",
      "ignoreAlert(this.activeId, key, ignore)" in js)
check("front-end does not save whole settings for an ignore",
      "saveSettings({ ignored_alerts" not in js)

# notifier 的输入必须就是过滤后的列表，否则推送会绕过忽略。
with open(os.path.join(SERVER_DIR, "collector.py"), encoding="utf-8") as f:
    col = f.read()
check("collector filters before exposing alerts",
      "snap[\"alerts\"], snap[\"alerts_ignored\"] = self._visible_alerts(" in col)
check("snapshot declares the ignored map",
      '"alerts": [], "alerts_ignored": {}' in col)

print("")
if FAILS:
    print("FAILED: " + ", ".join(FAILS))
    sys.exit(1)
print("RESULT: PASS")

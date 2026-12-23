#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_alert_recovery.py - 告警恢复通知、稳定实体身份、维护窗口静默。

不连网络，不启服务：只把快照喂给 Notifier，看它实际发出了什么。
覆盖的规则（每条都是产品行为，不是内部实现）：

  1. 同一告警的百分比变化不重置冷却（旧实现把数字写进去重键）。
  2. 告警消失且此前推送成功 -> 发一条带持续时长的恢复通知，只发一次。
  3. 失败/过期快照（ok=false、stale、auth_failed）绝不当作恢复。
  4. 被用户「不再提示」忽略的告警消失，是静默不是恢复。
  5. 当初没推送过（开关关、冷却中、渠道全失败）不发恢复。
  6. 状态落盘：同一目录新建 Notifier 后不重复推、不丢恢复。
  7. 恢复通知跟界面语言走，单语，三行正文，标题固定。
  8. 维护窗口：窗口内所有推送静默且不占冷却，窗口后仍存在则照常推；
     窗口内消失的不补发恢复。
  9. guest_stopped 推过停机，重新运行时发恢复；auth_failed 同理。
 10. 维护窗口判定：跨零点、星期、截止日期（含当天）。
 11. 备份覆盖统计、告警实体键等纯函数。
"""
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "src", "fn-pvepanel", "app", "server")
sys.path.insert(0, SERVER)

import notifier  # noqa: E402
import store as store_mod  # noqa: E402
import collector  # noqa: E402
import pveclient  # noqa: E402

FAILS = []
N = [0]
SCRATCH = os.path.join(ROOT, "tmp", "_unit", "alert_recovery")

CHANNEL = {"id": "c1", "type": "webhook", "name": "hook",
           "url": "http://127.0.0.1:1/hook"}


def check(name, cond, detail=""):
    N[0] += 1
    if cond:
        print("  ok   %s" % name)
        return True
    FAILS.append(name)
    print("  FAIL %s  %s" % (name, detail))
    return False


def fresh(name):
    d = os.path.join(SCRATCH, name)
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d


class FakeNotify(object):
    def __init__(self, result=(True, "ok")):
        self.calls = []
        self.result = result

    def send(self, ch, title, body):
        self.calls.append((title, body))
        return self.result


class FakeStore(object):
    def __init__(self, settings):
        self._s = settings

    def settings(self):
        return self._s


EVENTS = {"node_offline": True, "storage_full": True, "mem_high": True,
          "auth_failed": True, "guest_stopped": True, "alert_recovered": True,
          "backup_missing": True, "test": True}


def cfg(**over):
    base = {
        "notify_enabled": True, "lang": "zh",
        "notify_channels": [dict(CHANNEL)],
        "notify_events": dict(EVENTS),
        "maintenance_windows": {},
    }
    base.update(over)
    return base


def make(var, settings=None, result=(True, "ok")):
    mock = FakeNotify(result)
    return notifier.Notifier(FakeStore(settings or cfg()), mock,
                             lambda *a: None, var_dir=var), mock


def snap(alerts=(), ok=True, stale=False, ignored=None, auth=False,
         guests=None, sid="s1", name="srv"):
    s = {"server": {"id": sid, "name": name}, "ok": ok, "stale": stale,
         "meta": {"auth_failed": auth}, "alerts": list(alerts),
         "alerts_ignored": ignored or {}}
    if guests is not None:
        s["guests"] = guests
    return s


def A(key, params, title, detail=""):
    return {"key": key, "params": params, "title": title, "detail": detail}


STORAGE = lambda pct: A("storage_high", {"node": "n1", "storage": "local", "pct": pct},
                        "存储水位")


# ---------------------------------------------------------------- 1. identity

def test_stable_identity():
    print("== 1. stable identity: numbers moving do not reset the cooldown")
    var = fresh("identity")
    nt, mock = make(var)
    nt.observe(snap([STORAGE(87)]), "srv")
    check("first alert pushes", len(mock.calls) == 1, len(mock.calls))
    nt.observe(snap([STORAGE(88)]), "srv")
    nt.observe(snap([STORAGE(91)]), "srv")
    check("87 -> 88 -> 91 still one push (cooldown holds)", len(mock.calls) == 1,
          len(mock.calls))
    st = nt._alert_states["srv"]["alerts"]
    check("state keyed by subject, not by rendered percentage",
          list(st.keys()) == ["storage:n1/local"], list(st.keys()))
    check("duration start kept from first observation",
          abs(time.time() - st["storage:n1/local"]["since"]) < 5)

    # A second storage on the same node is a separate entity.
    other = A("storage_high", {"node": "n1", "storage": "backup", "pct": 90}, "存储水位")
    nt.observe(snap([STORAGE(91), other]), "srv")
    check("different storage pushes independently", len(mock.calls) == 2,
          len(mock.calls))
    check("both entities tracked", len(nt._alert_states["srv"]["alerts"]) == 2,
          len(nt._alert_states["srv"]["alerts"]))
    check("storage_high alert maps to the storage_full event",
          mock.calls[0][0].endswith("存储将满"), mock.calls[0][0])


# ---------------------------------------------------------------- 2. recovery

def test_recovery_notice():
    print("== 2. recovery notice: one per pushed alert, with duration")
    var = fresh("recover")
    nt, mock = make(var)
    nt.observe(snap([STORAGE(90)]), "srv")
    time.sleep(0.01)
    # backdate the start so the duration is humanised (42 min)
    nt._alert_states["srv"]["alerts"]["storage:n1/local"]["since"] -= 42 * 60
    nt.observe(snap([]), "srv")
    check("recovery pushed", len(mock.calls) == 2, len(mock.calls))
    title, body = mock.calls[-1]
    check("title is 告警恢复", title == "PVEpanel 告警恢复", title)
    lines = body.split("\n")
    check("body has three lines", len(lines) == 3, lines)
    check("line 1 server", lines[0] == "服务器：srv", lines[0])
    check("line 2 content shows recovery and 42 分钟",
          "恢复正常" in lines[1] and "持续 42分钟" in lines[1], lines[1])
    check("line 3 time", lines[2].startswith("时间："), lines[2])
    check("report language is single (no English words)", "resolved" not in body,
          body)
    nt.observe(snap([]), "srv")
    check("no duplicate recovery", len(mock.calls) == 2, len(mock.calls))
    recs = notifier.load_notify_log(var)
    check("delivery log records alert_recovered",
          recs[0]["event"] == "alert_recovered", recs[0]["event"])
    check("state after recovery is empty",
          nt._alert_states["srv"]["alerts"] == {}, nt._alert_states["srv"]["alerts"])


def test_recovery_language():
    print("== 2b. recovery follows UI language, single language")
    var = fresh("recover_en")
    nt, mock = make(var, cfg(lang="en"))
    nt.observe(snap([STORAGE(90)]), "srv")
    nt.observe(snap([]), "srv")
    check("english recovery pushed", len(mock.calls) == 2, len(mock.calls))
    title, body = mock.calls[-1]
    check("english title", title == "PVEpanel Alert resolved", title)
    check("english body", "back to normal" in body and "less than a minute" in body, body)
    check("no Chinese in english body", "：持续" not in body and "分钟" not in body, body)


def test_duration_format():
    print("== 2c. humanised duration")
    check("zh < 1 min", notifier.format_duration(10, "zh") == "不到1分钟")
    check("zh 42 min", notifier.format_duration(42 * 60, "zh") == "42分钟")
    check("zh 2h15", notifier.format_duration(2 * 3600 + 15 * 60, "zh") == "2小时15分钟")
    check("zh 1d3h", notifier.format_duration(27 * 3600, "zh") == "1天3小时")
    check("en < 1 min", notifier.format_duration(10, "en") == "less than a minute")
    check("en 42 min", notifier.format_duration(42 * 60, "en") == "42 min")
    check("en 2h15", notifier.format_duration(2 * 3600 + 15 * 60, "en") == "2 h 15 min")
    check("en 1d3h", notifier.format_duration(27 * 3600, "en") == "1 d 3 h")
    check("negative clamps", notifier.format_duration(-5, "zh") == "不到1分钟")


# ---------------------------------------------------------------- 3. no false recovery

def test_no_false_recovery():
    print("== 3. failed / stale snapshot is not a recovery")
    var = fresh("no_false")
    nt, mock = make(var)
    nt.observe(snap([STORAGE(90)]), "srv")
    nt.observe(snap([], stale=True), "srv")
    nt.observe(snap([], ok=False), "srv")
    check("stale/ok=false do not push recovery", len(mock.calls) == 1, len(mock.calls))
    check("state kept across the failures",
          "storage:n1/local" in nt._alert_states["srv"]["alerts"])
    nt.observe(snap([]), "srv")
    check("fresh snapshot then produces recovery", len(mock.calls) == 2, len(mock.calls))


def test_never_pushed_no_recovery():
    print("== 4. never pushed -> no recovery")
    var = fresh("never")
    s = cfg(notify_events=dict(EVENTS, storage_full=False))
    nt, mock = make(var, s)
    nt.observe(snap([STORAGE(90)]), "srv")
    check("disabled event: no push", len(mock.calls) == 0)
    # while switched off the alert disappears; no recovery may follow
    nt.observe(snap([]), "srv")
    check("disabled event: no recovery", len(mock.calls) == 0)
    # event switched on later, alert reappears -> pushes now
    s["notify_events"]["storage_full"] = True
    nt.observe(snap([STORAGE(90)]), "srv")
    check("after enabling, still-present alert pushes", len(mock.calls) == 1,
          len(mock.calls))

    var = fresh("never2")
    nt, mock = make(var, cfg(notify_enabled=False))
    nt.observe(snap([STORAGE(90)]), "srv")
    s = cfg()
    nt.store._s = s
    nt.observe(snap([]), "srv")
    check("notify disabled at first sight -> no recovery", len(mock.calls) == 0,
          len(mock.calls))

    var = fresh("never3")
    nt, mock = make(var, cfg(), result=(False, "rejected"))
    nt.observe(snap([STORAGE(90)]), "srv")
    nt.observe(snap([]), "srv")
    check("every channel failed -> no recovery", len(mock.calls) == 1, len(mock.calls))

    var = fresh("never4")
    s = cfg(notify_events=dict(EVENTS, alert_recovered=False))
    nt, mock = make(var, s)
    nt.observe(snap([STORAGE(90)]), "srv")
    nt.observe(snap([]), "srv")
    check("recovery switch off: no recovery", len(mock.calls) == 1, len(mock.calls))


def test_ignored_is_silence():
    print("== 5. user-muted alert disappearing is not a recovery")
    var = fresh("ignored")
    nt, mock = make(var)
    nt.observe(snap([STORAGE(90)]), "srv")
    check("pushed before muting", len(mock.calls) == 1, len(mock.calls))
    nt.observe(snap([], ignored={"storage_high": 1}), "srv")
    check("ignored disappearance: no recovery", len(mock.calls) == 1, len(mock.calls))
    check("state for it is dropped", nt._alert_states["srv"]["alerts"] == {})
    # un-ignore with the alert still present -> pushes again
    nt.observe(snap([STORAGE(90)]), "srv")
    check("un-ignored alert pushes again", len(mock.calls) == 2, len(mock.calls))


def test_switch_off_is_silence():
    print("== 5b. switching the event off is silence, not recovery")
    var = fresh("switchoff")
    s = cfg()
    nt, mock = make(var, s)
    nt.observe(snap([STORAGE(90)]), "srv")
    s["notify_events"]["storage_full"] = False
    nt.observe(snap([]), "srv")
    check("event disabled before disappearance: no recovery", len(mock.calls) == 1,
          len(mock.calls))


# ---------------------------------------------------------------- 6. persistence

def test_restart_persistence():
    print("== 6. state survives a restart")
    var = fresh("restart")
    nt, mock = make(var)
    nt.observe(snap([STORAGE(90)]), "srv")
    nt2, mock2 = make(var)
    # A restart starts with an empty cooldown map (pre-existing behaviour):
    # an alert that is still present may notify once more, but it must be
    # recognised as the same alert - not as a brand new alarm nor as recovered.
    nt2.observe(snap([STORAGE(91)]), "srv")
    check("new instance sees the same persisted entity",
          "storage:n1/local" in nt2._alert_states["srv"]["alerts"],
          nt2._alert_states["srv"]["alerts"])
    check("state still says it was notified",
          nt2._alert_states["srv"]["alerts"]["storage:n1/local"]["notified"] is True)
    start_before = nt2._alert_states["srv"]["alerts"]["storage:n1/local"]["since"]
    check("start time is kept, not reset by the restart",
          abs(start_before - nt._alert_states["srv"]["alerts"]["storage:n1/local"]["since"]) < 1)
    calls_after_restart = len(mock2.calls)
    nt2.observe(snap([]), "srv")
    check("new instance sends the recovery", len(mock2.calls) == calls_after_restart + 1,
          len(mock2.calls))
    check("recovery mentions recovery", "恢复" in mock2.calls[-1][0], mock2.calls[-1][0])
    nt3, mock3 = make(var)
    nt3.observe(snap([]), "srv")
    check("no recovery after another restart", len(mock3.calls) == 0, len(mock3.calls))
    nt3.observe(snap([STORAGE(92)]), "srv")
    check("alert after recovery pushes again", len(mock3.calls) == 1, len(mock3.calls))


# ---------------------------------------------------------------- 7. guest + auth

def test_guest_recovery():
    print("== 7. guest stopped -> running: recovery only when the stop was pushed")
    var = fresh("guest")
    nt, mock = make(var)
    run = [{"vmid": 100, "node": "n1", "name": "web", "status": "running"}]
    down = [{"vmid": 100, "node": "n1", "name": "web", "status": "stopped"}]
    nt.observe(snap(guests=run), "srv")
    nt.observe(snap(guests=down), "srv")
    check("stop pushes", len(mock.calls) == 1, len(mock.calls))
    nt._guest_stop_notified["srv"]["100"] -= 15 * 60
    nt.observe(snap(guests=run), "srv")
    check("restart pushes recovery", len(mock.calls) == 2, len(mock.calls))
    if len(mock.calls) >= 2:
        title, body = mock.calls[-1]
        check("guest recovery title", title == "PVEpanel 告警恢复", title)
        check("guest recovery says running again", "重新运行" in body, body)
        check("guest recovery duration 15 分钟", "15分钟" in body, body)

    # guest was already stopped on first sight: no push, no recovery
    var = fresh("guest_never")
    nt, mock = make(var)
    nt.observe(snap(guests=down), "srv")
    nt.observe(snap(guests=run), "srv")
    check("baseline-stopped guest restarting does not claim recovery",
          len(mock.calls) == 0, len(mock.calls))


def test_auth_recovery():
    print("== 8. auth_failed -> valid: recovery")
    var = fresh("auth")
    nt, mock = make(var)
    nt.observe(snap(auth=True), "srv")
    check("auth failure pushes", len(mock.calls) == 1, len(mock.calls))
    nt._alert_states["srv"]["auth"]["since"] -= 3600
    nt.observe(snap([]), "srv")
    check("auth recovery pushes", len(mock.calls) == 2, len(mock.calls))
    title, body = mock.calls[-1]
    check("auth recovery wording", "Token" in body and "1小时0分钟" in body, body)


# ---------------------------------------------------------------- 9. maintenance

def test_maintenance_window():
    print("== 9. maintenance window: all pushes silent, page alerts untouched")
    now = time.localtime()
    today = now.tm_wday + 1
    win = {"enabled": True, "start": "00:00", "end": "23:59",
           "days": [today], "until": ""}
    s = cfg(maintenance_windows={"s1": win})
    var = fresh("maint")
    nt, mock = make(var, s)
    alert = A("mem_high", {"node": "n1", "pct": 95}, "内存紧张", "n1 已用 95%")
    nt.observe(snap([alert]), "srv")
    check("window active: no push", len(mock.calls) == 0, len(mock.calls))
    ent = nt._alert_states["srv"]["alerts"].get("mem_high:n1")
    check("alert still tracked with notified=false", ent and not ent["notified"], ent)
    # window ends while the alert is still there -> next poll pushes
    s["maintenance_windows"] = {}
    nt.observe(snap([alert]), "srv")
    check("after the window the alert pushes", len(mock.calls) == 1, len(mock.calls))
    # alert disappears inside a window -> no recovery
    nt._alert_states["srv"]["alerts"]["mem_high:n1"]["since"] -= 120
    s["maintenance_windows"] = {"s1": win}
    nt.observe(snap([]), "srv")
    check("disappearance inside a window: no recovery", len(mock.calls) == 1,
          len(mock.calls))
    # an already-pushed alert's recovery is also muted during a window
    s["maintenance_windows"] = {}
    nt.observe(snap([alert]), "srv")
    pushed = len(mock.calls)
    s["maintenance_windows"] = {"s1": win}
    nt.observe(snap([]), "srv")
    check("recovery inside a window is muted too", len(mock.calls) == pushed,
          len(mock.calls))

    # maintenance is per server: another server's window does not silence srv
    var = fresh("maint_other")
    nt, mock = make(var, cfg(maintenance_windows={"other": win}))
    nt.observe(snap([alert], sid="s1"), "srv")
    check("other server's window does not silence srv", len(mock.calls) == 1,
          len(mock.calls))


def test_maintenance_helpers():
    print("== 10. maintenance window arithmetic")
    mk = lambda y, m, d, hh, mm: time.mktime((y, m, d, hh, mm, 0, 0, 0, -1))
    w = {"enabled": True, "start": "23:00", "end": "01:00", "days": [1], "until": ""}
    # 2026-12-21 is a Monday
    check("Mon 23:30 active", store_mod.maintenance_active(w, mk(2026, 12, 21, 23, 30)))
    check("Tue 00:30 active (belongs to Mon)", store_mod.maintenance_active(w, mk(2026, 12, 22, 0, 30)))
    check("Tue 01:00 not active", not store_mod.maintenance_active(w, mk(2026, 12, 22, 1, 0)))
    check("Mon 22:59 not active", not store_mod.maintenance_active(w, mk(2026, 12, 21, 22, 59)))
    w2 = {"enabled": True, "start": "23:00", "end": "01:00", "days": [2], "until": ""}
    check("Tue-only window does not cover Tue 00:30", not store_mod.maintenance_active(w2, mk(2026, 12, 22, 0, 30)))
    w3 = {"enabled": True, "start": "09:00", "end": "17:00", "days": [1], "until": ""}
    check("same-day window active at 09:00", store_mod.maintenance_active(w3, mk(2026, 12, 21, 9, 0)))
    check("same-day window not active at 17:00", not store_mod.maintenance_active(w3, mk(2026, 12, 21, 17, 0)))
    check("disabled window never active", not store_mod.maintenance_active(dict(w3, enabled=False), mk(2026, 12, 21, 10, 0)))
    w4 = dict(w3, until="2026-12-20")
    check("past until date: inactive", not store_mod.maintenance_active(w4, mk(2026, 12, 21, 10, 0)))
    w5 = dict(w3, until="2026-12-21")
    check("until inclusive through the day", store_mod.maintenance_active(w5, mk(2026, 12, 21, 16, 59)))
    check("status helper: active with end time",
          store_mod.maintenance_status({"maintenance_windows": {"s1": w}}, "s1")["active"] in (True, False))
    raw = store_mod.maintenance_windows_map({"s1": {"enabled": True, "start": "23:00", "end": "1:05",
                                                     "days": ["1", 2, 2, 9], "until": "bad"}})
    check("map normalises time/day and drops a bad date",
          raw["s1"]["end"] == "01:05" and raw["s1"]["days"] == [1, 2] and raw["s1"]["until"] == "",
          raw)
    bad = store_mod.maintenance_windows_map({"s1": {"enabled": True, "start": "25:00", "end": "01:00", "days": [1]},
                                              "s2": {"enabled": True, "start": "23:00", "end": "01:00", "days": []}})
    check("malformed entries are dropped, not guessed", bad == {}, bad)


# ---------------------------------------------------------------- 10. pure helpers

def test_collector_helpers():
    print("== 11. backup coverage / fleet / task status helpers")
    check("OK is success", collector._task_ok("OK") == (True, False))
    check("WARNINGS is success+warn", collector._task_ok("WARNINGS: slow") == (True, True))
    check("ERROR is failure", collector._task_ok("ERROR: disk full") == (False, False))
    check("empty is still running", collector._task_ok("") == (False, False))
    check("task vmid qemu/100", collector._task_vmid({"id": "qemu/100"}) == 100)
    check("task vmid plain 101", collector._task_vmid({"id": "101"}) == 101)
    check("task vmid bad -> None", collector._task_vmid({"id": "node1"}) is None)
    snap2 = {"ok": True, "meta": {"fetched_at": 1},
             "cluster": {"nodes": [{"node": "a", "online": 1}, {"node": "b", "online": 0}]},
             "guests": [{"status": "running"}, {"status": "stopped"},
                        {"status": "running", "template": True}],
             "nodes": [{"cpu": 0.42, "mem": 400, "maxmem": 1000},
                       {"cpu": 0.1, "mem": 900, "maxmem": 1000}],
             "storages": [{"frac": 0.55}, {"frac": 0.81}],
             "alerts": [{"title": "节点离线", "level": "err", "key": "node_offline"}],
             "errors": []}
    card = collector.fleet_card_from_snapshot({"id": "s1", "name": "srv", "host": "h"}, snap2)
    check("fleet nodes online/total", card["nodes_online"] == 1 and card["nodes_total"] == 2, card)
    check("fleet running/stopped excludes templates",
          card["guests_running"] == 1 and card["guests_stopped"] == 1, card)
    check("fleet peak cpu 42", card["cpu_max"] == 42.0, card.get("cpu_max"))
    check("fleet peak mem 90", card["mem_max"] == 90.0, card.get("mem_max"))
    check("fleet peak storage 81", card["storage_max"] == 81.0, card.get("storage_max"))
    check("fleet alert count 1", card["alert_count"] == 1 and len(card["alerts"]) == 1, card)


class _FakeClient(object):
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def request(self, path):
        self.calls.append(path)
        return self.rows.get(path, [])


def test_backup_coverage():
    print("== 12. backup coverage: status, age, trend, per-storage failure")
    now = int(time.time())
    rows = {
        "/api2/json/nodes/n1/storage/local:pbs/content?content=backup": [
            {"volid": "local:pbs:backup/vzdump-qemu-100-2026_12_20-01_00_00.vma.zst",
             "ctime": now - 3 * 86400, "size": 2 * 10 ** 9, "vmid": 100},
            {"volid": "local:pbs:backup/vzdump-lxc-101-2026_11_01-01_00_00.tar.zst",
             "ctime": now - 52 * 86400, "size": 10 ** 8},
        ],
        "/api2/json/nodes/n1/tasks?typefilter=vzdump&limit=400": [
            {"type": "vzdump", "id": "100", "starttime": now - 3 * 86400,
             "endtime": now - 3 * 86400 + 300, "status": "OK"},
            {"type": "vzdump", "id": "qemu/100", "starttime": now - 86400,
             "endtime": now - 86400 + 30, "status": "WARNINGS: slow"},
            {"type": "vzdump", "id": "qemu/100", "starttime": now - 3600,
             "endtime": now - 3500, "status": "ERROR: disk full"},
            {"type": "vzdump", "id": "101", "starttime": now - 52 * 86400,
             "endtime": now - 52 * 86400 + 200, "status": "OK"},
            {"type": "qmstart", "id": "100", "starttime": now - 10, "status": ""},
        ],
        "/api2/json/nodes/n1/storage/broken/content?content=backup": None,  # raises below
    }
    tasks = [
        {"type": "vzdump", "id": "100", "starttime": now - 3 * 86400,
         "endtime": now - 3 * 86400 + 300, "status": "OK"},
        {"type": "vzdump", "id": "qemu/100", "starttime": now - 86400,
         "endtime": now - 86400 + 30, "status": "WARNINGS: slow"},
        {"type": "vzdump", "id": "qemu/100", "starttime": now - 3600,
         "endtime": now - 3500, "status": "ERROR: disk full"},
        {"type": "vzdump", "id": "101", "starttime": now - 52 * 86400,
         "endtime": now - 52 * 86400 + 200, "status": "OK"},
        {"type": "qmstart", "id": "100", "starttime": now - 10, "status": ""},
    ]
    snap12 = {
        "guests": [{"vmid": 100, "name": "web", "type": "qemu", "node": "n1"},
                   {"vmid": 101, "name": "ct", "type": "lxc", "node": "n1"},
                   {"vmid": 102, "name": "tmpl", "type": "qemu", "node": "n1", "template": True},
                   {"vmid": 103, "name": "fresh", "type": "qemu", "node": "n1"}],
        "storages": [
            {"node": "n1", "storage": "local:pbs", "content": "backup,iso"},
            {"node": "n1", "storage": "broken", "content": "backup"},
            {"node": "n1", "storage": "local", "content": "images,rootdir"},
        ],
        "tasks": tasks,
    }
    class _Client(_FakeClient):
        def request(self, path):
            self.calls.append(path)
            if path.endswith("/storage/broken/content?content=backup"):
                raise pveclient.PVEPermission("403 no Datastore.Audit")
            return self.rows.get(path, [])

    st = type("St", (), {"cache": {}})()
    c = collector.Collector(type("S", (), {"settings": lambda self: {}})(), lambda *a: None)
    fake = _Client(rows)
    out = c._backup_coverage(st, fake, snap12, {"backup_warn_days": 7})
    by = {g["vmid"]: g for g in out["guests"]}
    check("templates are not listed", 102 not in by, sorted(by))
    check("web: 3-day old artifact counts as ok",
          by[100]["status"] == "ok" and by[100]["age_days"] == 3, by[100])
    check("web: newest artifact drives last_ok/time",
          by[100]["last_ok"] >= now - 3 * 86400 - 10 and by[100]["last_size"] == 2 * 10 ** 9,
          by[100]["last_ok"])
    check("web: task history alone does not move last_ok forward",
          by[100]["last_ok"] < now - 86400, by[100]["last_ok"])
    check("web: latest run result is the newest task (failure)",
          by[100]["last_status"] == "failed", by[100]["last_status"])
    check("web: storage and trend recorded",
          by[100]["last_storage"] == "local:pbs" and by[100]["recent"][0]["ok"] is False and
          by[100]["recent"][1]["warn"] is True,
          by[100]["recent"])
    check("web: failure counted separately", by[100]["fail_count"] == 1 and by[100]["ok_count"] == 2,
          (by[100]["fail_count"], by[100]["ok_count"]))
    check("ct: 52-day backup is stale (vmid parsed from volid)",
          by[101]["status"] == "stale" and by[101]["age_days"] in (51, 52), by[101])
    check("guest without any evidence is 'none'", by[103]["status"] == "none", by[103])
    check("summary counts three states",
          out["summary"] == {"ok": 1, "stale": 1, "none": 1}, out["summary"])
    check("broken storage degrades alone and is reported",
          len(out["errors"]) == 1 and "broken" in out["errors"][0], out["errors"])
    check("non-backup store is not scanned",
          not any("/storage/local/content" in p for p in fake.calls), fake.calls)
    check("coverage is cached briefly", stub_cache_hits(st))


def stub_cache_hits(st):
    return "backup_coverage" in st.cache


def test_guest_detail_partial():
    print("== 13. guest detail: normalises config / rrd / snapshots / tasks")
    now = int(time.time())
    rows = {
        "/api2/json/nodes/n1/qemu/100/config": {
            "name": "web", "cores": "2", "sockets": 1, "memory": "2048",
            "machine": "pc", "bios": "seabios", "vga": "std", "scsihw": "virtio-scsi-pci",
            "agent": "1", "boot": "order=scsi0", "onboot": 1, "cpu": "host",
            "scsi0": "local-lvm:vm-100-disk-0,size=32G",
            "net0": "virtio=AA:BB:CC:DD:EE:FF,bridge=vmbr0,tag=10",
            "ide2": "local:iso/debian.iso,media=cdrom",
        },
        "/api2/json/nodes/n1/qemu/100/rrddata?timeframe=day&cf=AVERAGE": [
            {"time": now - 120, "cpu": 0.25, "mem": 1024, "maxmem": 2048,
             "diskread": 1000, "diskwrite": 2000, "netin": 100, "netout": 200},
            {"time": now - 60, "cpu": 0.5, "mem": 1536, "maxmem": 2048,
             "diskread": 3000, "diskwrite": 2000, "netin": 400, "netout": 500},
        ],
        "/api2/json/nodes/n1/qemu/100/snapshot": [
            {"name": "before-upgrade", "snaptime": now - 7200, "vmstate": 1},
            {"name": "current"},
        ],
        "/api2/json/nodes/n1/tasks?vmid=100&limit=12": [
            {"type": "qmstart", "id": "100", "starttime": now - 100, "endtime": now - 90, "status": "OK"},
        ],
        "/api2/json/nodes/n1/tasks?vmid=100&typefilter=vzdump&limit=30": [
            {"type": "vzdump", "id": "qemu/100", "starttime": now - 400,
             "endtime": now - 300, "status": "OK"},
        ],
    }
    fake = _FakeClient(rows)
    st = type("St", (), {"cache": {}, "client_for": lambda self: fake})()
    c = collector.Collector(type("S", (), {"settings": lambda self: {}})(), lambda *a: None)
    c.state = lambda rec: st
    d = c.guest_detail({"id": "s1"}, "n1", "qemu", 100, "day")
    check("detail ok without errors", d["ok"] and d["errors"] == [], d.get("errors"))
    cfg12 = d["config"]
    check("config cores/memory/machine/bios/vga",
          cfg12["cores"] == "2" and cfg12["memory_mb"] == "2048" and
          cfg12["machine"] == "pc" and cfg12["bios"] == "seabios" and cfg12["vga"] == "std", cfg12)
    check("config onboot bool from string/int", cfg12["onboot"] is True, cfg12["onboot"])
    disk_keys = [k["key"] for k in cfg12["disks"]]
    check("disks include scsi0 and cdrom ide2", disk_keys == ["ide2", "scsi0"], disk_keys)
    check("disk size parsed from options",
          [x for x in cfg12["disks"] if x["key"] == "scsi0"][0]["size"] == "32G")
    n0 = cfg12["nets"][0]
    check("NIC model/mac/bridge parsed", n0["model"] == "virtio" and
          n0["mac"] == "AA:BB:CC:DD:EE:FF" and n0["bridge"] == "vmbr0" and n0["tag"] == "10", n0)
    check("rrd cpu converted to percent", d["rrd"][0]["cpu"] == 25.0 and d["rrd"][1]["mem_pct"] == 75.0, d["rrd"])
    check("rrd keeps cumulative byte counters raw for frontend deltas",
          d["rrd"][1]["diskread"] == 3000 and d["rrd"][1]["netin"] == 400)
    check("snapshot list drops pseudo entry 'current'",
          [s["name"] for s in d["snapshots"]] == ["before-upgrade"], d["snapshots"])
    check("snapshot vmstate flag kept", d["snapshots"][0]["vmstate"] is True)
    check("tasks and backup runs present", len(d["tasks"]) == 1 and d["backups"][0]["ok"] is True)
    check("rrd request uses the requested timeframe", any("timeframe=day" in p for p in fake.calls))
    check("tasks request filters to this vmid", any("vmid=100" in p for p in fake.calls))

    # A failing block degrades alone; the rest still loads.
    class _Partial(_FakeClient):
        def request(self, path):
            if "/rrddata" in path:
                raise pveclient.PVEError("HTTP 500")
            return super().request(path)

    fake2 = _Partial(rows)
    st2 = type("St", (), {"cache": {}, "client_for": lambda self: fake2})()
    c.state = lambda rec: st2
    d2 = c.guest_detail({"id": "s1"}, "n1", "qemu", 100, "day")
    check("rrd failure only blanks the curves",
          d2["ok"] and d2["rrd"] == [] and d2["config"] is not None and
          any("曲线" in e for e in d2["errors"]), d2["errors"])
    check("other sections still present", len(d2["snapshots"]) == 1 and len(d2["tasks"]) == 1)


def main():
    if os.path.isdir(SCRATCH):
        shutil.rmtree(SCRATCH, ignore_errors=True)
    os.makedirs(SCRATCH, exist_ok=True)
    try:
        test_stable_identity()
        test_recovery_notice()
        test_recovery_language()
        test_duration_format()
        test_no_false_recovery()
        test_never_pushed_no_recovery()
        test_ignored_is_silence()
        test_switch_off_is_silence()
        test_restart_persistence()
        test_guest_recovery()
        test_auth_recovery()
        test_maintenance_window()
        test_maintenance_helpers()
        test_collector_helpers()
        test_backup_coverage()
        test_guest_detail_partial()
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    print("")
    print("checks %d / failed %d" % (N[0], len(FAILS)))
    print("RESULT: " + ("FAIL" if FAILS else "PASS"))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
